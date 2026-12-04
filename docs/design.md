# Design and operational boundary

## Context

In an industrial digital-transformation workflow, a vision alert is an observation, not a disposition. A quality engineer needs context, responsible ownership, state history and traceable evidence. This application implements a small local incident register and a quality-review workflow around public generated examples. It does not replace MES, QMS, ERP, CMMS, access-control infrastructure or a safety system.

## Architecture and data model

Three persistent relational entities:

```mermaid
erDiagram
    USERS ||--o{ INCIDENTS : records
    USERS ||--o{ EVENTS : performs
    INCIDENTS ||--|{ EVENTS : records_history
    USERS {
        int id PK
        string username UK
        string password_hash
        string role
    }
    INCIDENTS {
        int id PK
        string source_digest UK
        string status
        string team
        int version
        int created_by FK
        string source_payload
        string suggestion_json
    }
    EVENTS {
        int id PK
        int incident_id FK
        int actor_id FK
        int incident_version
        string kind
        string at
    }
```

The incident is the current projection; each accepted mutation appends exactly one event in the same write transaction. BEGIN IMMEDIATE serializes writers; the submitted version must match the current version. A stale form fails with HTTP 409 rather than silently overwriting. Foreign keys, enumerated state checks, unique source digest, and unique event version reinforce the service contracts. Database triggers prevent normal UPDATE/DELETE of audit events; administrators with direct file/schema access can bypass them, so this is not a tamper-proof ledger.

### Lifecycle and access

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> Investigating: assigned team + engineer
    Investigating --> Resolved: reason required
    Resolved --> Investigating: reopen with reason
    Resolved --> Closed: verification reason
```

Operator: create/import/read/export. Engineer: same, plus assign/reassign active records and transition. No deletion, automatic assignment, direct manual edits to evidence, priority changes, or reopening closed records in V1. Every action records actor, UTC timestamp, reason and version. Local accounts are fictional, password hashes use Werkzeug's scrypt default; no default fixed password is used by the CLI.

### Integration contract

The exact public inspection v1 record is validated at import: dimensions, pixel counts, box geometry, region IDs, method configuration, image digest format, review state and quality-screen reason. The canonical JSON normalizes numeric threshold and residual representations and sorts region IDs. A SHA-256 digest is unique per normalized record. Same context returns the existing incident; different context conflicts. The digest is an integrity/identity aid, not a signature or proof that a real sensor produced the record. The original source image is not stored. The app cannot verify region-mask geometry against an unavailable image; bounding boxes may overlap. Non-actionable frames are rejected, so this database cannot measure defect rate per inspected coil.

### Dashboard definitions

Active = open + investigating. High priority counts only active records. Awaiting closure = resolved. Closed = closed. Workload groups active incidents by confirmed team, including unassigned. Counts are database-wide and read in the same snapshot as the filtered list; the register and CSV use the selected filters. CSV has a 1,000-row cap and protects formula-leading strings; search is literal, parameterized and matches title, asset and batch. Pages contain eight rows.

### Process insights

The authenticated `/process-insights` view and `/api/process-insights` JSON endpoint read a consistent database snapshot. Unassigned active share = active incidents with no confirmed team / all active incidents. The reopened cohort = distinct incidents that transitioned from resolved to investigating / distinct incidents ever transitioned to resolved. Repeated reopens count once per case in the fraction and separately as events. Missing denominators yield null, not 0%. The area table aggregates active incidents, unassigned active and high-priority active. Each metric links to the same authenticated register and its CSV filters. The active pseudo-status matches open plus investigating (never a persisted lifecycle state); area filters use the allowlisted areas; the reopened filter uses a correlated EXISTS over transition events, so repeated reopen events do not duplicate records. These are all-history/local-backlog indicators, not a calendar-window SLA, production defect rate, OEE or realized savings. No fabricated time measurements or additional schema are required.

### Recoverability

The [local recovery rehearsal](recovery-rehearsal.md) uses the SQLite backup API rather than copying the main file and ignoring WAL data. It requires a new destination, checks schema/integrity/references/event projection and tests authenticated continuation against the recovered copy. Backup data stays in a temporary directory; only aggregate evidence is exported. There is no production recovery guarantee, schedule, encryption or off-host storage.

### Advisory ML

A binary-feature multinomial Naive Bayes baseline (unique English tokens per note, additive smoothing, empirical priors, stable log-sum-exp normalization) learns a team vocabulary from 48 authored training notes. A prediction requires at least two known terms, >=35% vocabulary coverage, top posterior >=0.65 and margin >=0.15. Repetition does not inflate the score. Scores are not calibrated probabilities of actual responsibility. Low coverage and ambiguity abstain. Four labels: quality, maintenance, data, operations. The 32 separately authored basic evaluation notes include 24 labeled and eight expected-abstention cases. After the initial basic evaluation, a separate 20-note challenge suite was authored with paraphrases, unseen industrial vocabulary and mixed-team cues (16 labeled, four expected-abstention). Model training, tokenization and decision thresholds were unchanged. This is a fixed toy corpus with shared terminology, not a realistic or blind factory-language benchmark. No Persian model or external LLM is used. See verification and actual evaluation outputs.

### Deployment and security boundary

Local development server only, loopback binding, no debug. Signed session cookie, CSRF check on POST including login, server-side role resolution, parameterized SQL, template autoescaping, CSP, no external scripts, input and upload bounds. No TLS, production identity provider, rate limiting, backup policy, centralized monitoring, secret vault, multitenant access isolation, production web server or independent security audit. Restarting invalidates local sessions. Do not connect real factory equipment, host publicly or store sensitive operational data. A real implementation needs defined authorization scopes, integration contracts, authentication hardening, data retention and backup/recovery procedures, load/concurrency testing and acceptance by the quality organization.
