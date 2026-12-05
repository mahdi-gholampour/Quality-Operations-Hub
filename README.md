# Quality Operations Hub

Turn an inspection observation into an assigned quality incident and a traceable decision. The operator imports the observation. The quality engineer reviews the evidence, takes ownership and closes the incident. Authorized operators and engineers can inspect queue changes and audit history.

[Replay the 19-second decision](docs/reviewer-demo.md) · [Audit still](evidence/reviewer-replay/reviewer-audit.jpg) · [Architecture and ERD](docs/design.md) · [Verification](evidence/README.md)

**One observation stays one incident.** Replaying the fictional CAM-03 report returns the existing `QI-0010`. After assignment and closure, the unassigned share goes from **2 of 7** active incidents to **1 of 6**. The incident keeps five audit events through closure.

![Recorded operations dashboard with fictional incidents, lifecycle distribution and the active register](evidence/dashboard.jpg)

*Actual recorded portfolio UI. [Mobile process insights](evidence/process-mobile.jpg) · [Recorded process insights](evidence/process-insights.jpg).*

## Follow an incident to closure

1. **Inspect the input.** [The validated JSON](examples/inspection.json) links the observation to 166 flagged pixels in the generated steel-lab result.
2. **Keep one record.** Reimport returns the existing incident. A conflicting context is rejected. Suggestions can aid review, but assignment belongs to an authorized engineer.
3. **Decide and verify.** The engineer assigns Quality, investigates, resolves and closes. [Replay, source and audit history](docs/reviewer-demo.md) show the same incident and decision trail. [Structured replay evidence](evidence/reviewer-replay/reviewer-replay.json).

This AI-assisted portfolio engineering sample uses fictional records and roles. Work/Codex checked the original media and replay provenance for this presentation. It demonstrates validated intake, human decisions, auditable transitions and a local recovery rehearsal. See [the case study](docs/case-study.md) and [recovery rehearsal](docs/recovery-rehearsal.md).

## What the system demonstrates

| Capability | Inspectable evidence |
| --- | --- |
| Inspection to action | [Validated input](examples/inspection.json), [incident detail](evidence/incident.jpg), [idempotent import](quality_hub/service.py) |
| Information systems | [SQLite schema](quality_hub/schema.sql), [roles and lifecycle](docs/design.md#lifecycle-and-access) |
| Operational decisions | [Process insights](evidence/process-insights.jpg), [mobile view](evidence/process-mobile.jpg), [filtered CSV](tests/test_web.py) |
| Applied AI | [Advisory routing with abstention](evidence/README.md#advisory-routing-evaluation); human assignment only |
| Service resilience | [Point-in-time recovery rehearsal](docs/recovery-rehearsal.md) |

## Quick start

Python 3.12 or 3.13. From this directory:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
mkdir -p outputs
python -m quality_hub init --db outputs/demo.sqlite3
python -m quality_hub serve --db outputs/demo.sqlite3
```

Open **http://127.0.0.1:8000** in a browser. Initialization prints two new random local account passwords. Do not share them. Use the operator account to record an incident or import a file, and the engineer account to assign and move incidents through the lifecycle. Initialization refuses to overwrite an existing database; choose a fresh path for a clean run. Windows users can activate the environment using its Scripts directory.

The development server binds only to loopback. No paid API, cloud model, GPU, external database or network service is needed after dependency installation. Do not expose this demo over the network or enter real operational data.

### Try the integration

The seed database already contains the incident imported from [examples/inspection.json](examples/inspection.json), copied unchanged from the public steel-lab evidence. Import it again with area **inspection**, asset **CAM-03**, batch **DEMO-2609**: the existing record is returned. Different context for the same normalized source is rejected. New valid review reports can be imported for fictional contexts; no-anomaly frames are not registered as incidents.

[Replay the two-role workflow through closure and compare the backlog](docs/reviewer-demo.md#reproduce-the-workflow).

## Architecture

```mermaid
flowchart LR
    A[Operator / engineer] --> W[Flask UI]
    B[Public inspection JSON] --> V[Strict contract]
    W --> V
    V --> S[Domain service]
    M[Synthetic text training] --> N[Advisory text classifier]
    N --> S
    S --> T[SQLite transaction]
    T --> I[Incident record]
    T --> E[Audit event]
    I --> D[Dashboard / JSON / CSV]
    E --> D
```

The AI model never assigns teams, changes statuses, authorizes product release or controls equipment. Only engineers may assign or transition. Operators can create, import and read. All authorized local users can read the entire fictional workspace.

## Standalone verification — recorded baseline

**73 tests on each of Python 3.12 and 3.13 · 90.80% combined line/branch coverage · 9 Chromium scenarios.** [Successful run](https://github.com/mahdi-gholampour/Quality-Operations-Hub/actions/runs/47329215560) · [Structured verification record](evidence/standalone-verification.json).

The first independent run also reproduced the two routing evaluations and the point-in-time recovery exercise (10 incidents, 30 retained events, authenticated read and a new authorized transition). Seven pinned runtime packages were audited with no known advisories reported in that run. These figures describe commit `48d8767`, not a claim about all future versions or production reliability.

## Recorded validation

| Routing suite | Labeled notes | Correct suggestions | Labeled abstained | Expected-abstention notes | Unexpected suggestions |
|---|---:|---:|---:|---:|---:|
| Basic | 24 | 24 | 0 | 8 | 0 |
| Challenge | 16 | 8 | 8 | 4 | 1 |

The challenge suite was introduced after the basic run to expose vocabulary shift; the training and thresholds remained unchanged. Among labeled notes, coverage fell to 50%. All eight suggestions for labeled challenge notes matched their labels, but one ambiguous challenge note also received an unwanted suggestion. This is a toy, hand-authored English experiment, not evidence of factory-language accuracy. [Full evaluation and failure analysis](evidence/README.md).

## Verification

From this repository root with Python 3.12 or 3.13 and runtime dependencies installed:

```bash
python -m unittest discover -s tests -v
mkdir -p outputs
python -m quality_hub evaluate-routing --output outputs/routing.json
python tools/check_routing.py outputs/routing.json evidence/routing-reference.json
python -m quality_hub evaluate-routing --suite challenge --output outputs/routing-challenge.json
python tools/check_routing.py outputs/routing-challenge.json evidence/routing-challenge-results.json
python -m quality_hub rehearse-recovery --output outputs/recovery.json
python tools/check_evidence.py
```

For browser verification, use a fresh output path:

```bash
python -m pip install -r requirements-browser.txt
python -m pip check
python -m playwright install chromium
PYTHONPATH=. python tools/browser_check.py outputs/browser
```

The browser test starts an isolated local server and temporary fictional database; no separate server is needed. On Linux, Playwright may require additional OS dependencies. The standalone workflow runs tests, coverage, browser checks, evidence verification and runtime dependency auditing. New workflow results are separate from the historical portfolio results.

## Provenance and scope

Imported from [the public portfolio source snapshot](https://github.com/mahdi-gholampour/mahdi-gholampour/tree/238effb3b9df82210648e4bb39f7e52bd52afd45/public-projects/quality-operations-hub) (commit `238effb3b9df82210648e4bb39f7e52bd52afd45`). Original application code, tests, fixtures and recorded images are preserved; repository-specific documentation and CI were adapted for standalone use. Historical test and browser results are linked to their original runs in [evidence](evidence/README.md). The full [connected inspection experiment](https://github.com/mahdi-gholampour/mahdi-gholampour/blob/main/docs/inspection-to-incident.md) is reproduced in the parent portfolio, including a CI job that checks and runs pinned independent repositories. The steel lab produces the advisory JSON; the hub validates it and manages fictional human review. They do not connect to factory equipment. No original private code, weights, data or customer information are distributed.

[Design](docs/design.md) · [Verification protocol](docs/verification.md) · [Security scope](SECURITY.md) · [Source snapshot manifest](evidence/source-snapshot.json) · [Engineering portfolio](https://github.com/mahdi-gholampour) · [Connected steel inspection lab](https://github.com/mahdi-gholampour/Steel-Surface-Inspection-Lab)
