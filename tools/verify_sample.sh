#!/usr/bin/env bash
# Run from any working directory in a fresh virtual environment.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$root/outputs/qa"
mkdir -p "$out"
cd "$root"
python -m pip install --no-deps --report "$out/install-report.json" -r requirements.txt -r requirements-qa.txt
python -m pip check
python -m ruff check --config ruff.toml quality_hub tests tools/check_evidence.py
config="$out/coveragerc"
cat > "$config" <<EOF
[run]
branch = True
parallel = True
source = quality_hub
data_file = $out/.coverage
EOF
rm -f "$out/.coverage" "$out"/.coverage.*
(
  export COVERAGE_PROCESS_START="$config"
  export PYTHONPATH="$root/tools/coverage_bootstrap${PYTHONPATH:+:$PYTHONPATH}"
  python -m unittest discover -s tests -v
)
python -m coverage combine --rcfile="$config"
python -m coverage report --rcfile="$config" --show-missing --fail-under=90
python -m coverage json --rcfile="$config" -o "$out/coverage.json"
python -m coverage xml --rcfile="$config" -o "$out/coverage.xml"
python -m pip freeze > "$out/installed.txt"
