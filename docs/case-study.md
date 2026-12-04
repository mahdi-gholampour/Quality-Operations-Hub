# Inspection to action — engineering case study

## Operational problem

An inspection alert is not a quality decision. The operator needs a record to review; the engineer needs responsibility, evidence and a controlled lifecycle; a manager needs an actionable backlog and a reliable audit history.

[Follow one seeded inspection through replay, assignment and closure](reviewer-demo.md).

## Design decisions

| Need | Implemented control | Evidence |
| --- | --- | --- |
| Trace an observation | Validate and normalize the inspection record; preserve its digest | [Contract](../quality_hub/contracts.py), [input example](../examples/inspection.json) |
| Prevent duplicate work | Idempotent import; reject context conflicts | [Service](../quality_hub/service.py) |
| Keep people responsible | Advisory routing may abstain; only an engineer confirms assignment and transitions | [Design](design.md), [routing results](../evidence/README.md#advisory-routing-evaluation) |
| Protect concurrent changes | Version check and transactional event append | [Service tests](../tests/test_service.py) |
| Turn a metric into action | Drill down from backlog and reopened cases to the same filtered register and CSV | [Desktop capture](../evidence/process-insights.jpg), [web tests](../tests/test_web.py) |
| Recover a service | Consistent local SQLite snapshot, restored access and continued authorized workflow | [Recovery rehearsal](recovery-rehearsal.md) |

## Three inspection outcomes

The connected synthetic experiment in the original public portfolio produced three outcomes: a non-flagged frame did not create an incident; a flagged scratch was reviewed through closure; an uninspectable frame created an open review incident. The [original integration run](https://github.com/mahdi-gholampour/mahdi-gholampour/actions/runs/47311961270) at [source commit](https://github.com/mahdi-gholampour/mahdi-gholampour/commit/238effb3b9df82210648e4bb39f7e52bd52afd45) recorded the actual CLI and HTTP checks. The standalone sample includes the historical inspection JSON, its digest, and tests of the receiving workflow; the fresh image generator remains in the [steel lab](https://github.com/mahdi-gholampour/mahdi-gholampour/blob/238effb3b9df82210648e4bb39f7e52bd52afd45/public-projects/steel-surface-inspection-lab/README.md). The full connected run is documented [in the original portfolio](https://github.com/mahdi-gholampour/mahdi-gholampour/blob/238effb3b9df82210648e4bb39f7e52bd52afd45/docs/inspection-to-incident.md).

## Review and adoption boundary

A factory rollout would require authorized asset/batch identities, agreed quality criteria, real independent evaluation data, operator procedures, authentication, backup policy and integration with existing systems. A local synthetic demonstration does not establish accuracy on steel surfaces, production availability, realized savings, or IT/OT integration. No external operational data or private research assets are distributed here.

[Application overview](../README.md) · [Architecture](design.md) · [Verification](verification.md)
