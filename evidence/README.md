# Recorded application and routing verification

[Project overview](../README.md) · [Design and ERD](../docs/design.md) · [Original portfolio workflow](https://github.com/mahdi-gholampour/mahdi-gholampour/actions/runs/47211941008)

## Actual interface

The screenshots were captured by real Chromium against a temporary local Flask server and SQLite database in the final CI run. They are not design mockups. All users, assets and batches are fictional.

![Desktop overview, with 10 seed records](dashboard.jpg)

*Initial desktop dashboard: 7 active, 4 high-priority active, 1 awaiting closure and 2 closed. Counts are database-derived.*

![Imported inspection incident, responsibility suggestion and audit history](incident.jpg)

*The imported public steel-lab record contains 166 flagged pixels and one region. The source record is copied unchanged from the public sample. The UI shows its image digest, validated record digest and three audited events (created, assigned, investigating). The score is a normalized, uncalibrated model score and not a guarantee of correct assignment.*

[Mobile dashboard after browser updates (390px viewport)](mobile.jpg). The mobile screenshot has 11 records because the test created and closed another incident; the counts reflect actual state changes.

## Process insights (separate verified snapshot)

![Actual Process Insights desktop capture](process-insights.jpg)

[Actual 390px mobile capture](process-mobile.jpg). Both images were captured during [run 47311256534](https://github.com/mahdi-gholampour/mahdi-gholampour/actions/runs/47311256534) on commit `6fb0cee0c89d5c4a4fccf75e97f7b2b55d699fa3`. The browser exercised unassigned-queue, area and history drilldowns and matching CSV. All nine browser scenarios passed; the application had 68 successful tests on Python 3.12 and 3.13. These captures are from the fictional test database after scripted state changes, not live industrial measurements. [Hashes and original run provenance](process-provenance.json).

## Historical software verification (original portfolio snapshot)

| Verification | Result |
|---|---|
| Python 3.12.16 | 63/63 tests passed |
| Python 3.13.18 | 63/63 tests passed |
| Compile and dependency consistency | Passed in both environments |
| Basic routing reference (all predictions) | Exact match in both environments |
| Basic and challenge evaluation across Python versions | Identical JSON results |
| Browser | 7 workflow checks passed |
| Screenshot and report artifacts | Uploaded successfully |

The unit/HTTP/CLI checks cover malformed records, invalid geometry, idempotent and concurrent imports, rejected transitions, authorization, stale versions, rollback when event insertion fails, append-only audit triggers, SQL search handling, CSV formula guards, cookie/CSRF handling and safe invalid-host/missing-database behavior. A failure during event insertion must leave both the incident version and responsible team unchanged.

### Real browser scenarios

1. desktop dashboard and seeded records.
2. operator file import idempotence and read-only lifecycle.
3. manual create and advisory routing without automatic assignment.
4. engineer assignment, full lifecycle and five-event audit trail.
5. filtered register and actual CSV download.
6. imported inspection traceability and investigation.
7. 390px mobile dashboard and detail without page overflow.

The browser completes a manual incident through open, assigned, investigating, resolved and closed; five corresponding audit events are checked through the authenticated JSON endpoint. It also uploads the actual public inspection JSON and verifies duplicate import does not create another record. Tests exercise browser functionality; they are not comprehensive accessibility, load or security audits.

Initial CI exposed two error-handling defects and an inaccessible select label. The code and label fixes were committed, and the same checks were rerun successfully. The final run includes the additional concurrency and challenge-evaluation checks.

## Advisory routing evaluation

The model is trained on 48 manually authored English notes (12 per team). The basic evaluation consists of 32 distinct notes; the subsequent challenge suite has 20 distinct notes with unfamiliar industrial terms and mixed-team cues. The model and decision thresholds were **not** changed in response to the challenge results. Both datasets are synthetic and small, with overlapping terminology; there is no real factory or Persian-language benchmark.

| Metric | Basic | Challenge |
|---|---:|---:|
| Labeled notes | 24 | 16 |
| Correct suggestions | 24 | 8 |
| Suggestions on labeled notes | 24 | 8 |
| Labeled abstentions | 0 | 8 |
| Coverage on labeled notes | 100% | 50% |
| Correct among suggested labeled notes | 24/24 | 8/8 |
| Expected-abstention notes | 8 | 4 |
| Unexpected suggestions on expected-abstention notes | 0 | 1 |

### Challenge confusion (counts)

| Expected / suggested | Quality | Maintenance | Data | Operations | Abstain |
|---|---:|---:|---:|---:|---:|
| quality | 2 | 0 | 0 | 0 | 2 |
| maintenance | 0 | 2 | 0 | 0 | 2 |
| data | 0 | 0 | 2 | 0 | 2 |
| operations | 0 | 0 | 0 | 2 | 2 |
| abstain | 0 | 0 | 0 | 1 | 3 |

The model abstained on vocabulary such as "actuator chatter" and "telemetry clock offset." One mixed-team note ("line defect and coil scratch schedule") incorrectly received an operations suggestion. The apparent perfect selective accuracy among labeled suggestions is not overall accuracy, and the unwanted suggestion is a separate failure. No suggested team is automatically assigned; an engineer records a human decision with a reason. No product acceptance, rejection or equipment action is automated.

[Full basic reference](routing-reference.json) · [Full challenge results](routing-challenge-results.json) · [Training notes](../data/routing-train.json) · [Basic evaluation data](../data/routing-eval.json) · [Challenge data](../data/routing-challenge.json)

## Later verified source snapshot

The imported application corresponds to [portfolio commit 238effb](https://github.com/mahdi-gholampour/mahdi-gholampour/commit/238effb3b9df82210648e4bb39f7e52bd52afd45). The prior portfolio runs [quality application](https://github.com/mahdi-gholampour/mahdi-gholampour/actions/runs/47311961396) and [portfolio engineering quality](https://github.com/mahdi-gholampour/mahdi-gholampour/actions/runs/47311961270) reported 73 tests per Python environment, nine Chromium scenarios, and 90.80% combined line/branch coverage for the quality application. The recovery rehearsal was also exercised. These are historical reports, not results of the new standalone workflow. See [source snapshot](source-snapshot.json).

## Independent repository baseline

[Standalone run #1](https://github.com/mahdi-gholampour/Quality-Operations-Hub/actions/runs/47329215560) completed all five jobs on commit `48d8767`. The two downloaded Python artifacts each contain 73 passing tests as reported in the job logs and coverage of 90.7988%; the browser artifact records nine checks and five new images. All five downloaded JPEG digests match the standalone run's logs. Desktop and mobile images were visually reviewed. The recovery reports preserve 30 events at the snapshot, omit the later source update and record 31 events after an authenticated continuation on the recovered copy. The dependency artifact records seven distributions and no known advisory at execution time. The limited evidence check verified 56 paths, five historical image digests and the inspection fixture; 57 UTF-8 history blobs matched none of the selected credential patterns (five binary blobs excluded).

[Structured baseline and run-specific screenshot digests](standalone-verification.json). The JPEGs shown above retain their earlier provenance; the new artifacts are distinct captures even when their content is similar. Artifacts may expire, while the structured baseline remains versioned here. This is not a security certification or permission to disclose other research.

## Reproduction and provenance

The [verification record](verification.json) identifies the source commit, CI job IDs, resolved runtime dependencies and screenshot SHA-256 values. The JPEGs are actual outputs transferred from the final runner logs. The CI artifacts include the complete routing evaluation and browser evidence (30-day artifact retention). The screenshots and JSON results here remain in Git. For run commands see the [README](../README.md).

No private research source, real production data, real operator accounts, model weights or factory integration are included. The local demo is not production-ready or independently security-audited. It demonstrates application behavior, transactional data management, a bounded advisory model, and a connected synthetic workflow.
