"""A small, transparent binary-feature multinomial Naive Bayes advisory model."""
from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re

from .contracts import TEAMS

DATA = Path(__file__).resolve().parents[1] / "data"
MODEL_VERSION = "synthetic-nb-v1"
STOP = set("a an and are as at be been by for from has have in is it of on or our the to was were with".split())
MIN_KNOWN = 2
MIN_COVERAGE = .35
MIN_POSTERIOR = .65
MIN_MARGIN = .15


def tokens(value):
    return sorted(set(re.findall(r"[a-z][a-z0-9]{1,39}", value.lower())) - STOP)


class Router:
    def __init__(self, examples):
        self.docs = Counter()
        self.counts = {team: Counter() for team in TEAMS}
        for row in examples:
            team = row["team"]
            if team not in TEAMS:
                raise ValueError("Unexpected training label")
            self.docs[team] += 1
            self.counts[team].update(tokens(row["text"]))
        if any(not self.docs[t] for t in TEAMS):
            raise ValueError("Every team requires training examples")
        self.vocab = set().union(*(set(c) for c in self.counts.values()))
        self.total = {t: sum(c.values()) for t,c in self.counts.items()}

    def predict(self, value):
        ts = tokens(value)
        known = [t for t in ts if t in self.vocab]
        coverage = len(known) / len(ts) if ts else 0
        result = {"model_version": MODEL_VERSION, "team": None, "score": None,
                  "coverage": round(coverage, 6), "known_terms": known[:20],
                  "reason": "insufficient_known_terms"}
        if len(known) < MIN_KNOWN or coverage < MIN_COVERAGE:
            return result
        scores = {}
        for team in TEAMS:
            score = math.log(self.docs[team] / sum(self.docs.values()))
            denom = self.total[team] + len(self.vocab)
            for term in known:
                score += math.log((self.counts[team][term] + 1) / denom)
            scores[team] = score
        maximum = max(scores.values())
        weights = {t: math.exp(s - maximum) for t,s in scores.items()}
        probs = {t: v/sum(weights.values()) for t,v in weights.items()}
        ranked = sorted(TEAMS, key=lambda t: (-probs[t], t))
        first, second = ranked[:2]
        result["score"] = round(probs[first], 6)
        result["reason"] = "ambiguous"
        if probs[first] >= MIN_POSTERIOR and probs[first]-probs[second] >= MIN_MARGIN:
            result["team"] = first
            result["reason"] = "suggested"
        return result


@lru_cache(maxsize=1)
def default_router():
    return Router(json.loads((DATA / "routing-train.json").read_text(encoding="utf-8")))


def evaluate(suite="basic"):
    fixtures = {"basic": "routing-eval.json", "challenge": "routing-challenge.json"}
    if suite not in fixtures:
        raise ValueError("Unknown evaluation suite")
    train = json.loads((DATA / "routing-train.json").read_text(encoding="utf-8"))
    test = json.loads((DATA / fixtures[suite]).read_text(encoding="utf-8"))
    if set(x["text"] for x in train) & set(x["text"] for x in test):
        raise ValueError("Identical train/evaluation text")
    router = Router(train)
    labels = (*TEAMS, "abstain")
    matrix = {t: {p: 0 for p in labels} for t in labels}
    rows = []
    for row in test:
        expected = row["team"] or "abstain"
        prediction = router.predict(row["text"])
        matrix[expected][prediction["team"] or "abstain"] += 1
        rows.append({"expected": expected, "text": row["text"], **prediction})
    labeled = [r for r in rows if r["expected"] != "abstain"]
    accepted = [r for r in labeled if r["team"] is not None]
    unknown = [r for r in rows if r["expected"] == "abstain"]
    correct = sum(r["team"] == r["expected"] for r in accepted)
    return {"model_version": MODEL_VERSION, "training_examples": len(train),
            "evaluation_examples": len(test), "labeled": len(labeled),
            "labeled_suggested": len(accepted), "correct_suggestions": correct,
            "labeled_abstained": len(labeled)-len(accepted),
            "selective_accuracy": correct/len(accepted) if accepted else None,
            "coverage": len(accepted)/len(labeled) if labeled else None,
            "expected_abstention": len(unknown),
            "unexpected_suggestion": sum(r["team"] is not None for r in unknown),
            "confusion": matrix, "rows": rows,
            "scope": "Hand-authored English synthetic notes only; uncalibrated advisory scores."}
