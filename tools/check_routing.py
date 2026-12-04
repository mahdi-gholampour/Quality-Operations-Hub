"""Compare the fixed basic evaluation to observed results; no score target is invented."""
import json
from pathlib import Path
import sys


def main(actual,reference):
    result=json.loads(Path(actual).read_text(encoding="utf-8"))
    expected=json.loads(Path(reference).read_text(encoding="utf-8"))
    if result!=expected:
        raise SystemExit("Routing reference changed; investigate and version the experiment.")
    print("Recorded basic routing regression PASS (including every prediction).")


if __name__=="__main__":
    main(sys.argv[1],sys.argv[2])
