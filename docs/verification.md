# Verification protocol

All input data and users are fictional. The browser and service tests use isolated temporary SQLite files and test-only account passwords, not persistent application credentials.

## Automated checks

- Contract: parse malformed, duplicate-key, oversized and nonfinite JSON; validate review status, region accounting, geometry and input limits.
- Service: idempotent import, authorization, valid and forbidden transitions, conflict on stale versions, atomic rollback if audit insert fails, database constraints, literal search, CSV safety, deterministic accounting.
- ML: deterministic prediction, known/unknown vocabulary handling, repeated tokens, class/abstention matrix reconciliation.
- HTTP: login, CSRF, session renewal, role enforcement, upload handling, XSS escaping, content headers, JSON and filtered exports.
- CLI: actual initialization, generated local credentials, no overwrite, actual routing evaluation.
- Chromium: authenticated dashboard, file upload, manual create, advisory suggestion, assignment, full state progression, audit, filtered CSV download, inspection detail, desktop/mobile layout. Captures actual screenshots, not mockups.

The routing data are fixed and separate by exact text. Training and thresholds are declared before the first basic run; the 20-note challenge suite was subsequently added to probe vocabulary shift without changing the model or thresholds. Neither is an external benchmark. The recorded basic reference is compared in CI down to individual predictions. Report coverage among labeled notes and accuracy among suggested labeled notes, plus expected-abstention cases that incorrectly receive suggestions. Do not equate selective accuracy with accuracy across all cases.

CI executes Python 3.12 and 3.13, and the browser job uses a real headless Chromium instance. No factory connection or production deployment is tested. The [original portfolio run](https://github.com/mahdi-gholampour/mahdi-gholampour/actions/runs/47211941008) recorded 63 passing tests on each Python version, both routing suites, an exact basic-reference comparison, and seven successful Chromium workflow checks. Permanent [evidence](../evidence/README.md) includes actual browser screenshots, full basic and challenge predictions, and the resolved dependency list. The initial runs exposed error handling and select-label issues; fixes are preserved in the original portfolio history, not removed from the test suite.

## Standalone verification

The new workflow runs the inherited tests on Python 3.12 and 3.13, compares both routing suites against the recorded JSON, exercises the recovery command, measures combined line/branch coverage with a 90% floor, drives Chromium, checks local Markdown paths and historical image/fixture digests, scans reachable Git history for selected credential patterns, and audits runtime dependency advisories. The standalone import commit has now been independently verified: [run 47329215560](https://github.com/mahdi-gholampour/Quality-Operations-Hub/actions/runs/47329215560) and [structured baseline](../evidence/standalone-verification.json). Original run links above remain historical. Browser dependencies are resolved by pip with an installation report, not claimed to be a fully hash-locked environment. The full image-generation-to-incident test remains in the [original portfolio](https://github.com/mahdi-gholampour/mahdi-gholampour/blob/238effb3b9df82210648e4bb39f7e52bd52afd45/tools/check_integration.py) and is not rerun by this repository alone.
