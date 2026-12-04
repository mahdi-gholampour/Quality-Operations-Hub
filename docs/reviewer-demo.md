# From an inspection report to a closed incident

An operator replays the generated inspection report for camera `CAM-03`, batch `DEMO-2609`. The upload returns the existing incident. A quality engineer takes ownership, records the review and closes the incident. The active queue reflects those decisions.

![Chromium replay of the unassigned queue, duplicate upload, closed record, five audit events and updated backlog](../evidence/reviewer-replay/reviewer-replay.gif)

*19-second replay captured in Chromium at 1280 × 850 on app commit `8d9bfb7`. The database, roles and inspection report are fictional.*

[Still image of the audit history](../evidence/reviewer-replay/reviewer-audit.jpg) · [Inspection input](../examples/inspection.json) · [Recorded browser result and artifact hashes](../evidence/reviewer-replay/reviewer-replay.json)

| Checkpoint | Browser result |
| --- | --- |
| Seeded queue | **2 of 7** active incidents have no confirmed team. |
| Operator replays the inspection file | The existing `QI-0010` is returned at version 1. Its source reports 166 flagged pixels in one region. The same 2 of 7 active incidents remain unassigned. |
| Engineer assigns Quality | The unassigned share becomes **1 of 7** while the incident remains active. |
| Engineer investigates, resolves and closes | `QI-0010` is closed at version 5, with five audit events and the original source digest. The share becomes **1 of 6**, and the filtered queue returns one row in the CSV. |

Here, active means open or investigating. The denominator counts recorded incidents, so these numbers describe the fictional workload. Closure records an engineer's workflow decision. The report and the demo carry no product-release decision.

## Reproduce the workflow

1. Start with a fresh seeded database using the [quick start](../README.md#quick-start). Sign in as `operator`, open **Process insights**, and check **Unassigned active incidents**.
2. Select **Import inspection**, upload [the sample JSON](../examples/inspection.json), and enter **Inspection**, `CAM-03` and `DEMO-2609`. Select **Import for review**. Expect **Already imported. Showing the existing incident.** and one audit event. The operator can read the record and its source details.
3. Sign out and sign in as `engineer`. Open `QI-0010` from the incident register or visit `/incidents/10` on the local server. Assign **Quality** with a reason. Then select **Investigating**, **Resolved** and **Closed** in sequence, recording a reason for each action. Confirm that **Audit history** lists the five events and **View JSON** contains the source digest.
4. Open **Process insights**, select **Review unassigned queue**, and download the CSV. Confirm that the queue contains one record, **Review checklist update**. The closed inspection remains available in the full incident register.

[How imports and lifecycle transitions work](design.md) · [Verification protocol](verification.md) · [Portfolio snapshot and AI-assisted development provenance](../README.md#provenance-and-scope)
