import json
import unittest
from pathlib import Path

from quality_hub.routing import default_router,evaluate,tokens,TEAMS


class RoutingTests(unittest.TestCase):
    def test_expected_maintenance_advice(self):
        r=default_router().predict("motor bearing vibration pump maintenance")
        self.assertEqual(r["team"],"maintenance")
        self.assertEqual(r["reason"],"suggested")

    def test_expected_data_advice(self):
        self.assertEqual(default_router().predict("database batch identifier timestamp missing")["team"],"data")

    def test_unknown_and_non_english_abstain(self):
        for note in ("", "سلام این مورد را بررسی کنید","astronomy galaxy telescope"):
            with self.subTest(note=note):
                r=default_router().predict(note)
                self.assertIsNone(r["team"])
                self.assertEqual(r["reason"],"insufficient_known_terms")

    def test_duplicate_words_do_not_inflate_score(self):
        r=default_router()
        self.assertEqual(r.predict("motor pump bearing"),r.predict("motor pump bearing motor motor pump"))

    def test_tokenization_and_determinism(self):
        self.assertEqual(tokens("The Motor, motor and PUMP."),["motor","pump"])
        a=evaluate()
        b=evaluate()
        self.assertEqual(a,b)
        json.dumps(a,allow_nan=False)

    def test_evaluation_accounting(self):
        report=evaluate()
        self.assertEqual((report["training_examples"],report["evaluation_examples"],report["labeled"],report["expected_abstention"]),(48,32,24,8))
        self.assertEqual(report["labeled_suggested"]+report["labeled_abstained"],24)
        self.assertLessEqual(report["correct_suggestions"],report["labeled_suggested"])
        self.assertEqual(sum(sum(row.values()) for row in report["confusion"].values()),32)
        self.assertEqual(set(report["confusion"]),set(TEAMS)|{"abstain"})

    def test_challenge_suite_is_separate_and_reconciles(self):
        path=Path(__file__).resolve().parents[1]/"data"
        sets=[{r["text"] for r in json.loads((path/name).read_text(encoding="utf-8"))}
              for name in ("routing-train.json","routing-eval.json","routing-challenge.json")]
        self.assertTrue(all(not sets[i]&sets[j] for i in range(3) for j in range(i+1,3)))
        report=evaluate("challenge")
        self.assertEqual((report["evaluation_examples"],report["labeled"],report["expected_abstention"]),(20,16,4))
        self.assertEqual(report["labeled_suggested"]+report["labeled_abstained"],16)
        self.assertEqual(sum(sum(row.values()) for row in report["confusion"].values()),20)
        self.assertEqual(report,evaluate("challenge"))

    def test_invalid_evaluation_suite(self):
        with self.assertRaises(ValueError):
            evaluate("unknown")
