# OntoWeave AI build progress

| Stage | Status | Evidence |
| --- | --- | --- |
| 0 | Approved by user | Read-only inspection and implementation plan reviewed |
| 1 | Approved, committed and pushed by user | Offline foundation, preserved runtime sources, TS01 persistence and empty registries |
| 2–7 | Not started | Require subsequent stage approval |

## Stage 1 checkpoint — 18 December 2026

- Runtime initialization succeeded: three registered source types, 14 file assets,
  one source snapshot and one inventory run. No discovered business knowledge seeded.
- Original SQLite/CSV/PDF bytes match their ZIP entries. ZIP and DOCX preserved.
- OpenAI calls: 0; embedding calls: 0; API cost: $0 from this implementation.
- Neo4j connections/writes: 0. Dependencies installed: 0. Commits/pushes: 0.
- Automated verification: **13 tests passed**, 0 failures/errors, in 1.455 seconds,
  using `.venv\\Scripts\\python.exe -B -m unittest discover -s tests -v`.
  `git diff --check` passed; Git emitted only its Windows LF/CRLF notice.
- Full application acceptance: not executed; no acceptance PASS claim.

Review the new package, test suite, runtime briefing conversion, extracted sources
and scoped .gitignore change. See implementation_notes.md for commands and limits.
Stage 2 was subsequently approved by the user; Stage 1 remains an historical checkpoint.


## Stage 2 checkpoint ? 18 December 2026

Implemented only A02/A03/A04 and supporting LangChain tools, evidence persistence,
execution tracking and cumulative API-budget controls. No Stage 3 work started.
Only PyMuPDF 1.26.7 was installed; requirements.txt was refreshed.

### Actual discoveries and representative evidence

- **A02:** examined five SQLite tables and three CSV files, 686 source rows and
  43 attributes. Measured eight structural overlap candidates, then retained eight
  unapproved contextual LLM associations (16 MT04 total). For example,
  billing.csv.clm_num and claim_lines.csv.claim_no share 100 distinct observed
  values, with an observed one-to-many pattern. Evidence e738 in A02's report
  resolves to the full EvidenceRecord ID and billing.csv header/full-scan scope.
  These are structural candidates, not approved business equivalence. Three real
  model-directed sample calls examined cln_mstr, pt_mstr and vst_hdr.
- **A03:** extracted actual text from all ten one-page PDFs and retained 127
  proposed attribute extractions covering all ten pages. Original page wording
  and source paths are preserved. Example: EOB_C301.pdf page 1 says payer payment
  $480.00; raw/normalized values are separate and this does not prove receipt.
  EOB_C302.pdf page 1 includes `Not established` financial fields; those remain
  nonnumeric quoted text, never zero. Variable labels such as Payer payment,
  Plan paid and Insurer payment produce unapproved semantic proposals. A single
  targeted supplement filled two pages uncovered by the first structured result;
  it reused persisted text rather than redoing full discovery.
- **A04:** model selected if_audit and its observed event/timestamp/message columns.
  Deterministic grouping found 100 VST_EXPORT events and one SUB_ACK event, with
  no invalid timestamps. Complete observed timestamps span 2026-07-01T14:00:00
  through 2026-11-07T14:00:00. Four event-scoped structural candidates were measured:
  SUB_ACK src_ref to vst_hdr.vst_id and ext_ref to billing.clm_num; VST_EXPORT
  src_ref to vst_hdr.vst_id and ext_ref to billing.enc_ref. These are value-overlap
  observations, not identity approvals. The original TX003 record in if_audit
  says `Submission acknowledgement received`; acknowledgement is not adjudication.

### Persisted record counts for the three independent smoke-test runs

| Agent | MT01 assets | MT02 attributes | MT03 evidence | MT04 relationships | MT05 semantics | MT06 exceptions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A02 | 22 | 43 | 745 | 16 | 0 | 16 |
| A03 | 24 | 0 | 20 | 0 | 127 | 17 |
| A04 | 22 | 43 | 743 | 4 | 0 | 9 |

Counts include initial file assets, supporting deterministic inspection metadata,
proposals and historical coverage/validation exceptions; they are not counts of
approved or deduplicated enterprise knowledge. Each agent was tested separately.
All three Trusted Knowledge Registries were inspected and contain zero rows.

### Actual API usage and estimated cost

| Agent | Requests | Input tokens | Output tokens | Estimated USD |
| --- | ---: | ---: | ---: | ---: |
| A02 | 5 | 25,823 | 4,585 | 0.0176652 |
| A03 | 4 | 19,470 | 8,404 | 0.0212344 |
| A04 | 3 | 10,586 | 594 | 0.0051848 |
| Total | 12 | 55,879 | 13,583 | 0.0440844 |

Actual provider-reported usage; estimated standard text charges conservatively
ignore cached-input discounts. Pricing source and verification date are recorded
in implementation_notes.md and runtime/stage2_summary.json. No embeddings were
called. No unresolved requests remain. The $0.50 local target was not exceeded.

### Tests and integrity checks

- Before the first paid call: 27 offline tests passed.
- Final complete suite: **32 technical automated tests passed**, zero failures or
  errors, in **92.267 seconds**, using project Python 3.11.3:
  `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
- These are unit/regression tests, not the separate 32 business/registry/functional
  application acceptance tests. Private/full application acceptance was not run.
- Actual live A02, A03 and A04 calls and tools executed. Validation exceptions are
  disclosed below; no rejected model output was labelled valid evidence.
- Metadata SQLite integrity_check: ok; foreign_key_check: no violations.
- All 14 working source files AND committed HEAD blobs match original ZIP entries.
- No Neo4j connections/writes, private QA access, commits or pushes occurred.

### Known limitations and validation history

A02's first final output failed schema/citation constraints. One paid correction
fixed identifiers/shape but eight paraphrased summaries still failed quote checks;
all eight were quarantined. Its measured facts and eight evidence-linked
associations remain available, without an accepted LLM narrative summary.
A03 quarantined nine initial items and five supplement items; 127 fields remain.
A04 quarantined two insufficiently supported aggregate claims and replaced the
report's aggregate scope with deterministic full-table measurements. Revalidating
stored outputs never changes fabricated quotes into valid source evidence.

Coverage of every PDF page does not prove exhaustive field extraction or correct
business interpretation. All inferred fields/relationships require human review.
Earlier failures and exceptions remain historical; current reports show retained
outputs. Source-independent semantic accuracy needs later validation. Parallel
same-run ownership, orchestration, review, checkpointing and reuse are not Stage 2
acceptance claims; they belong to Stage 3 and later approved stages.

Reports are local/ignored: runtime/stage2_summary.json and the three per-agent
JSON reports linked there. Reports resolve short evidence aliases into full IDs
and physical source locators. Original agent_results snapshots are retained;
agent_result_revisions stores later immutable revisions. Consumers must use the
latest revision when present, falling back to the original snapshot.

### Verify without additional API spend

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
Get-Content -Encoding UTF8 runtime/stage2_summary.json
Get-ChildItem runtime/stage2_A*.json
.\.venv\Scripts\python.exe -B -m ontoweave.stage2 --agent A02
.\.venv\Scripts\python.exe -B -m ontoweave.stage2 --agent A03
.\.venv\Scripts\python.exe -B -m ontoweave.stage2 --agent A04
git status --short
git diff --check
```

Offline agent commands create local observation runs but no API calls or trusted
knowledge. Existing live reports can be read without rerunning the agents.

Proposed commit: `Implement Stage 2 evidence-grounded discovery agents`

**Stopped after Stage 2. Await explicit approval before Stage 3.**


## Focused Stage 2 remediation checkpoint

The previous review's technical blockers have been remediated without starting
Stage 3. The original checkpoint counts and review remain historical; current
eligibility is in runtime/stage2_remediation_summary.json and the updated
runtime/stage2_discovery_review.md.

- A02 citation contracts separate interpretations, literal quotations and exact
  JSON pointers. Fabricated/paraphrased quotes remain rejected.
- Cardinality proofs are recomputed from source-record observations, with scoped
  event filters, endpoint direction and coverage checked. Two contradictory or
  overbroad A02 relationship labels are quarantined, not exposed as eligible.
- Lifecycle is append-only: open/resolved/rejected/superseded are distinguished.
  Missing-page exceptions now resolve against validated coverage; duplicate
  notices and obsolete candidate revisions are superseded, preserving originals.
- Normalization is allowlisted and traceable to exact page text spans; legitimate
  currency/date/list representations are supported. Eleven rejected field
  representations were recovered offline, producing 138 eligible A03 candidates.
- The only supported later-stage input is
  `DiscoveryGovernance.eligible_discovery(run_id)`: missing/stale validation,
  changed source fingerprints and altered candidate records fail closed. Eligible
  means evidence/representation validation, not approved business knowledge.

| Agent | Eligible candidates | Quarantined candidates | Open review context |
| --- | ---: | ---: | ---: |
| A02 | 14 | 2 | 6 |
| A03 | 138 | 0 | 11 |
| A04 | 4 | 0 | 5 |

Across 42 original exception records: 22 open, 3 resolved, 6 rejected, 11
superseded (effective lifecycle; raw historical payloads are retained). All 127
original MT05 records remain preserved but superseded by traceable revisions.

Actual tests: baseline **32 passed** in 69.333 seconds; final **42 passed**, zero
failures/errors, in **92.709 seconds**, using:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Tests cover citation pointers, exact quotes, contradictory cardinality, reversed
relationships, ambiguous/missing source values, normalization, multi-value spans,
forged normalized zeros, lifecycle transitions, duplicate issues, immutable history,
idempotent replay and stale/missing eligibility manifests. These are technical
unit/regression tests; private/full application acceptance was not executed.

Integrity: all 1,879 prior record payloads and the API ledger match pre-remediation
checksums; all 14 source files and HEAD blobs match the original ZIP. SQLite
integrity/foreign-key checks passed. Trusted registries remain 0/0/0.

Additional API expenditure **$0.00**, zero additional calls. Cumulative Stage 2
estimate remains **$0.0440844** (12 original requests). No live retest was necessary:
validation defects were reproduced and corrected using persisted outputs and
synthetic offline tests. No new dependencies or architecture changes were made.

Remaining: business-semantic uncertainty, non-exhaustive extraction, two isolated
relationship conflicts and uncalibrated model uncertainty labels require review.
Revised A02 output schema has offline coverage; no new live narrative was claimed.
Recommendation: **ready for Stage 3 implementation upon explicit approval**, using
the eligibility boundary. Stage 3, registry approval and publication have not begun.

Proposed commit: `Remediate Stage 2 validation and discovery lifecycle`

No commit or push performed.
