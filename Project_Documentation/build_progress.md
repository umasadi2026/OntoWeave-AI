# OntoWeave AI build progress

| Stage | Status | Evidence |
| --- | --- | --- |
| 0 | Approved by user | Read-only inspection and implementation plan reviewed |
| 1 | Approved, committed and pushed by user | Offline foundation, preserved runtime sources, TS01 persistence and empty registries |
| 2 | Approved, committed and pushed by user | Stage 2 remediation and evidence validation; baseline commit `5887e95` |
| 3 | Approved and complete | Persisted human-approved Version 4; 85 registry bindings, deferred items excluded |
| 4 | Implemented; awaiting user stage review | Active approved ontology/Neo4j version, actual vector retrieval, 70 offline + 4 real Neo4j tests passed |
| 5–7 | Not started | Require subsequent stage approval |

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

## Stage 3 checkpoint — 19 December 2026

Implemented only A01 supervision, parallel LangGraph A02/A03/A04 convergence, A05
declarative inference/validation, persistent SQLite checkpoints, CLI human
approve/correct/reject, immutable review versions and the three approval-gated
Trusted Knowledge Registries. Sources remain read-only and original bytes preserved.
No A06/A07, Neo4j publication, embeddings or Stage 4 work was performed.

Actual live workflow `wf-stage3-live-review`, run
`run:d900843e-8726-49bd-8493-27b798099c42`, reached a real durable `human_review`
interrupt. Fresh CLI processes restored the same version 1/hash and interrupt.
Resume without a human decision was refused as expected. Synthetic integration
tests exercised approval, correction/re-interruption, rejection and restart/resume;
the implementation agent did not approve live knowledge.

A02/A03/A04 completed concurrently against actual registered sources. A05's final
proposal has nine concepts, 53 mappings (41 structured fields and 12 document
attributes), nine measured relationships, six exceptions and eight limitations.
No entity associations, rules or findings were manufactured. Document mappings
cover EOB_C301.pdf only; the plan is explicitly partial. Source evidence contains
all ten PDF pages and 119 validated document attributes.

Eight earlier A05 responses were rejected; their original outputs and costs remain
audited. Runtime source-reference selectors, measured cardinalities, physical
bindings and supported-transform feedback corrected representation defects without
weakening validators or supplying canned business knowledge. Only failed A05 tasks
were retried; completed discovery branches did not rerun.

The live proposal still has **four source-scope citation blockers** (ex2–ex5):
exception narratives about encounter/claim/remittance cite provider evidence.
They are preserved for human correction/rejection and cannot be approved through
the service or registry application. Further prose entailment/semantic review is
still necessary, including ex6's broader formatting claim. No automatic repair or
approval occurred. Golden Entity / Trusted Semantic / Validated Findings remain
**0 / 0 / 0**; human decisions and approved plan bindings both remain zero.

Final full regression execution: **56 passed, zero failures/errors, 157.142 seconds**,
using `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`. The suite
includes the original 42 regression tests and 14 Stage 3 tests. It covers parallel
barriers, durable review/resume, exact reviewed-version registry bindings, forged/
stale decisions, valid corrections, source changes, latest-version reuse, original
record identities, bounded usage and source-scope approval blocking. No hidden
business acceptance or graph application acceptance was run.

Actual Stage 3 API usage: **19 requests, 293,170 input and 54,978 output tokens**;
additional conservative estimate **$0.2052328**, below the enforced $0.50 target.
All charges are known; no requests remain pending/unknown. This includes every
rejected A05 attempt. Historical Stage 2 remains $0.0440844; combined estimate is
$0.2493172. No LLM calls occurred after the successful review checkpoint.

Integrity: all 14 working files and HEAD blobs equal the original ZIP bytes;
all 1,879 records and 12 API rows from the historical pre-remediation backup are
unchanged. SQLite integrity/foreign-key checks passed. Runtime databases and
credentials remain ignored and unstaged; no private QA was accessed.

Added only the SQLite LangGraph checkpoint adapter and its two required transitive
dependencies; requirements.txt records installed versions. Detailed file inventory,
actual evidence IDs/locators, test execution, costs, limits and review commands:
`runtime/stage3_review.md`. Runtime is ignored by Git; the report is saved locally.

Recommendation: **not ready to advance to Stage 4 yet**. Review/correct or reject
the blocked live proposal and obtain explicit stage approval first. Technical
components and the persisted review checkpoint are implemented; no live business
knowledge is approved.

Proposed commit: `Implement Stage 3 supervised discovery and human-reviewed semantic plans`

No commit or push performed. Stopped within Stage 3.

## Focused Stage 3 remediation — current checkpoint

Resolved the four exception citation scope mismatches offline:

- **ex3 corrected:** actual complete-scan remittance profiles for allowed_amt,
  pat_resp and cntr_adj each show 17 missing values among 90 rows. References now
  cite those original measurements; the narrative was not rewritten.
- **ex4 corrected:** original remittance patient-responsibility profile plus the
  exact EOB_C301.pdf page 1 collection disclaimer support the reporting qualifier.
  No collection/receipt or non-collection claim was manufactured.
- **ex2 quarantined:** observed structural links do not prove the composite
  negative claim that no other direct encounter/claim link exists.
- **ex5 quarantined:** two observed disposition codes do not prove absence of a
  payer master or detailed adjudication code sets. The code measurement remains.

Original version 1, original MT01–MT06 payloads, citations and checkpoint history
remain preserved. Append-only technical remediation records capture original and
replacement citations, quarantine reasons, actor, time and both proposal hashes.
No human review was impersonated. The current review packet exposes quarantine
separately from the eligible proposal and annotates the original historical issues.

Current proposal **version 2**, hash
`proposal:6ca35971ab422cc82b66e1c9ab0a7a8d37323b5946e2dd2601f948db8927d70c`,
has **zero approval blockers** and two visible quarantined findings. A new persisted
`human_review` interrupt was verified in fresh CLI processes; `resume` without a
human decision still refuses execution. The original run/snapshot, completed
agent results, nine concepts, 53 mappings, nine relationships and eight limitations
are unchanged. Four exceptions remain active, two are quarantined for review.
Human decisions, approved bindings and all three trusted registries remain zero.

Offline baseline regression: **56 passed**, zero failures/errors, **138.975 seconds**.
Focused new tests: **2 passed**, zero failures/errors, **7.724 seconds**. Final full
regression: **58 passed**, zero failures/errors, **153.194 seconds**, using
`.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
Tests cover immutable audit,
invalid-citation rollback, checkpoint rebinding/restart, stale-version refusal,
replay idempotence and recovery after a revision commit before checkpoint update.

Additional API calls/tokens/cost: **0 / 0 / $0.00**. Stage 3 totals remain 19
requests and estimated $0.2052328; no charges are unresolved. No dependencies were
added, no source bytes changed, no private QA was accessed, and no Neo4j work,
commit, push or Stage 4 implementation occurred. Metadata/API/source hash checks
and SQLite integrity/foreign-key checks passed.

Updated complete report: `runtime/stage3_review.md`; current evidence review:
`runtime/reviews/wf-stage3-live-review_v2_review.json`. The original report and
pre-remediation metadata/checkpoint backups remain available under runtime.

Recommendation: **ready for Stage 4 implementation only after explicit user
approval**. Publication still requires human knowledge approval of the exact
current plan. Two quarantined business claims, partial mapping coverage and normal
semantic/prose review remain disclosed limitations, not automatically approved facts.

## Stage 3 semantic coverage review — current version 3

Used existing persisted discovery evidence only; no further API calls or source
scans. The scoped VST_EXPORT bridge was recovered from eligible measured candidates:
100 audit records link 100 clinical visits to 100 billing claims, with all 100
service dates agreeing. Clinical patient associations can follow the original
patient/visit key and this event path. No direct visit/billing key equality was
invented.

All ten document-content claim identifiers match unique observed billing keys.
Their dates, billed amounts, clinical birth dates and names agree (names after an
explicit comparison-only comma/whitespace/casefold transformation). These are
qualified correspondence candidates, not automatically approved person identity.
Nine additional document claim-ID mappings extend coverage to all ten EOBs.

Identity remains qualified: 50 clinical patients correspond to 49 account
references. AC6397 is shared by P049 and P050 (C448/C449); do not merge those people
or use account reference alone as a patient identity key. Ownership/reason is unknown.
Formal entity-association merges remain empty. First-class document relationship
publication requires an explicitly reviewed declarative contract, not prose joins.

Measured optionality: claim to remittance is 0..1 with ten unmatched claims;
claim headers and visits have 1..2 line/service children. Financial checks confirm
100 header/line reconciliations and a unique observed (claim_no, ln_num) line key.
Naive line joins inflate reported charges from 106850.00 to 131050.00 and reported
payments from 47420.00 to 59780.00. Six structured financial mappings now propose
the existing validated decimal parser; unknown amounts remain unknown.

Unsupported absence/linkage claims were removed from active descriptions and
limitations, preserving originals in history. The unsupported cross-document
date-format claim ex6 was also quarantined; ex2/ex5 remain quarantined. Source
provenance was narrowed to actual mapped assets rather than unrelated citations.

Current unapproved version 3 has nine concepts, 62 mappings, 11 relationships,
three rules, eight findings, four active exceptions and 11 limitations. Hash:
`proposal:4876f31b8c26ebfad83b9f804a1591942b9f3022845032633fe8c86e4534f41b`.
It is paused at human review with zero source-scope blockers. Registries, human
decisions and approved bindings remain empty; substantive semantic review is required.

Fixed an immutable relationship-ID collision exposed by changed concept endpoint
versions: A05 relationship IDs now include both endpoint IDs. New regression proves
original records, endpoint versions and idempotence. Targeted test: one passed in
2.397 seconds; final full regression: **59 passed, zero failures/errors, 139.003
seconds**. Existing 3,838 metadata payloads remain unchanged; new candidates/history
were appended. SQLite integrity and foreign-key checks passed.

Complete results and source witnesses: `runtime/semantic_review.md` and
`runtime/semantic_coverage_measurements.json`. Current review packet:
`runtime/reviews/wf-stage3-live-review_v3_review.json`. Additional API cost $0.00;
Stage 3 estimate remains $0.2052328 / 19 requests. No private QA, automatic knowledge
approval, Neo4j publication, commit/push or Stage 4 work occurred.

## Stage 4 — current publication checkpoint

Implemented A06 only. It consumes exact persisted human-approved Version 4/hash
`proposal:39741bd815d62175a22174d17fe611f9c37270e5e42712256e7f3fe378036e92`,
the applied approval, 85 valid registry bindings and associated source snapshot.
No regenerated/unapproved semantic plan is accepted. Current active ontology/graph:
`publication:12cfa616e0dc7d6c8e33e883be103837c4f7737783b71bafb445bc3b9d2b378b`.

Versioned machine-readable ontology and exact graph manifest are under
runtime/ontologies and runtime/publications. Neo4j contains 1,553 version nodes
(including 696 source-record entities), one control node and 3,962 relationships.
All approved concepts/attributes/relationships/rules/findings, provenance, observed
optionality, four open and three quarantined exceptions are retained. No inferred
patient/account merging or deferred document-to-claim instance links were published.
Exact decimal strings, original values, null/unknown flags and source-record grain
are preserved.

Publication uses controlled labels, parameterized writes, version-scoped MERGE,
exact full-manifest validation and transactional compare-and-set activation.
Initial real publication completed in 31.921 seconds; actual production replay
completed in 13.969 seconds with identical counts and no additional paid requests.
Fresh-process workflow status restores A06/A01 Completed and both active versions.

Twenty page-bound chunks from ten approved source-evidence pages are embedded with
text-embedding-3-small (1,536 dimensions). Server compatibility and official pricing
were verified first. Vector index ow_vec_29d474be0f4692e3 is ONLINE; self-retrieval
and a newly embedded source-excerpt query passed actual Neo4j vector search.
The source-page top match was EOB_C307.pdf page 1, score 0.9919797778129578.

Final offline regression: **70 passed, zero failures/errors, 172.784 seconds**.
New Stage 4 tests alone: **11 passed**, 25.205 seconds (included in 70).
Real Neo4j integration: **4 passed, zero failures/errors, 55.812 seconds**;
**74 distinct suite/integration cases passed overall**. Integration tests use cached
real vectors in a unique app namespace, verify per-relation counts/provenance,
idempotence, preserved last-active graph on failure, rejection of inactive-version
retrieval and tamper detection. Only test-owned fixtures/indexes were cleaned up;
production and an unrelated sentinel were preserved. No hidden/private QA or full
business acceptance was executed.
Final hardening verifies raw row counts and endpoint app/version identity, rejecting
duplicate relationship IDs and cross-version endpoint substitution. Offline/real
adversarial tests and live production revalidation passed; the graph still has
1,554 total nodes, 3,962 edges, 51 explicit unknown flags and zero deferred document
instance links. No test fixtures remain.

Additional estimated API cost: **$0.00004978** for **2 embedding requests / 2,489
input tokens**. Chat generation calls: zero. Unknown charges: zero. Both production
replay and integration tests used the cache with no new paid calls. Stage 4 remains
below its enforced $0.50 ceiling. No dependency installation was necessary;
requirements.txt remains unchanged and pip check passes.

All 3,898 original metadata records, approvals, registry bindings/contents and 14
source ZIP/HEAD byte comparisons passed. SQLite integrity/foreign-key checks passed.
No credentials/runtime databases/private QA are staged. No commit/push performed.

The separate EOB-link contract remains unapproved and disabled:
`runtime/contracts/e3261c8181b8fd9c49ffb060a827ee1a0a92791eb34a7fe4150368049331090c.json`
and its Markdown review companion. It proposes ten content-derived matches with
explicit missing/duplicate-match, provenance, identity and reported-payment rules.
It requires separate human approval and guarded execution review before links are
enabled. Existing document attributes/chunks do not authorize those joins.

Complete implementation, test, cost, artifact and verification report:
`runtime/stage4_review.md`. Proposed commit:
`Implement Stage 4 approval-gated ontology and Neo4j publication`.

Ready for Stage 5 implementation on the approved published subset upon explicit
user approval. A07/Stage 5, Streamlit and private acceptance remain unimplemented.


## Stage 4: separately approved EOB-to-claim execution support

Uma approved exact contract Version 2; separate execution/publication approval is still pending. Added `ontoweave/document_links.py`, offline link tests and an isolated real Neo4j integration case. The dry run proposes one semantic relationship definition and ten associations, with zero new source entities. All 20 embeddings are cache-only. Detailed implementation, manifest hashes, review/execute commands and final test results: `runtime/eob_claim_link_execution_review.md`. No production links, API requests, commit/push or Stage 5 work are authorized by contract approval alone.


Stage 4 document-link execution verification complete: **86 offline regression tests passed / 0 failed (252.478 s); 5 real isolated Neo4j integration tests passed / 0 failed (94.436 s)**. No OpenAI calls or additional cost. Actual production graph remains 1,554 nodes / 3,962 relationships, zero new document-link associations; all 14 source files match ZIP and HEAD bytes. Uma's Version 2 contract approval is persisted independently; publication/execution authorization remains absent. Exact proposed manifest and future CLI steps: `runtime/eob_claim_link_execution_review.md`; dry-run: `runtime/document_link_dry_run.json` (hash `document_link_manifest:e4d6caf53842118325302dc17ba3889086116df84af7b0f0633c6436b1cca5ac`). Proposed new inactive version: 1,554 version nodes / 3,972 relationships, comprising unchanged base plus one relationship definition and ten associations. No new source entities, production publication, commit/push or Stage 5 work. Awaiting human dry-run review and separate execution authorization.


## Human-authorized document linkage publication completed

Uma separately authorized exact manifest `document_link_manifest:e4d6caf53842118325302dc17ba3889086116df84af7b0f0633c6436b1cca5ac`. Guarded publication and activation succeeded. Active graph version: `publication:fd7821bebf3d518613cb69da83383b6aff5dda54fb9bc8fbdfca30e82eae1c15`; verified active version nodes/relationships: 1,554 / 3,972, plus one shared application control node. All ten approved EOB-to-claim associations matched the exact authorized pairs, contract approval and evidence IDs. The previous 1,553-node / 3,962-relationship version remains intact. Across retained versions the application has 3,108 nodes including control and 7,934 relationships. The new vector index is ONLINE and actual active-version retrieval passed using cached vectors; the embedding ledger is unchanged at two requests / 2,489 tokens / $0.00004978 cumulative. Additional API cost: $0.00. No remaining publication blockers, no Stage 5, no commit/push. Detailed verification: `runtime/document_link_publication_verification.json`; persisted authorization and execution receipt retained. The immutable dry-run manifest intentionally retains its original preparation status; the execution audit and this verification record establish completion.


## Stage 5 ? A07 GraphRAG Intelligence and WF02 ready for review

Implemented UI-independent A07 services and persistent LangGraph WF02 question answering:
strict dynamic ontology-based plans, read-only parameterized graph tools, verified document
vector retrieval, source-record-grain Decimal calculations, original evidence citations,
quarantined invalid interpretations/clarification, usage/event/retrieval storage and CLI
ask/show/resume. No new agents/frameworks, dependencies or Streamlit code were added.

Final tests: **110 passed / 0 failed** (86 existing + 24 Stage 5 offline tests);
**5/5 actual live smoke categories passed** (structured, documents, cross-system,
financial, unanswerable). Actual financial outputs: 106850.00 claim-header charges
from 100 records; 47420.00 reported remittance payments from 90 records, independently
verified against original raw fields. These reports do not establish bank receipts.
Actual vector retrieval, citation/page validation and completed-question CLI restart/resume passed.

Protection checks: all 14 source files still match ZIP and HEAD bytes, 18 protected
file hashes unchanged, both retained Neo4j version hashes unchanged, zero graph writes.
The active graph remains publication:fd7821bebf3d518613cb69da83383b6aff5dda54fb9bc8fbdfca30e82eae1c15.
Trusted registry data and original metadata were not modified by A07.

Completed request usage: 101379 input / 1039 output tokens; 10 chat requests and one
query embedding completed. Known-usage cost estimate: **$0.04221096**. Two sandbox
connection failures have unknown actual charges; explicit operator review retained
their full **$0.0468952** reservations. Conservative combined charge ceiling:
**$0.08910616**, below $0.50. Provider billing reconciliation remains an accounting
follow-up, not a hidden zero-charge assumption. All attempts/reviews remain auditable.

No technical implementation blockers remain for Stage 6 UI integration upon explicit
user approval. Model interpretation and bounded scope limitations are documented;
private business acceptance/Stage 7 evaluation has not been performed.
Detailed report: `runtime/stage5_review.md`; smoke results, final protection verification,
per-question artifacts/checkpoints and usage ledger are under runtime and Git-ignored.
No commit, push or Stage 6 work occurred. Suggested commit:
`Implement A07 guarded GraphRAG and persistent WF02 question answering`.


## Stage 6 ? Streamlit UI implemented; browser verification unverified by user instruction

Implemented the static landing, exactly five workspaces, and the internal two-step
human-review checkpoint over the existing Stage 1?5 services. Includes source
inventory/schema/CSV/PDF previews, actual discovery history/events and explicit
run/resume, governed Include/Defer/correct/approve/reject, separate guarded publication,
active-version concept/entity graph search/select/expand/provenance, and real Q&A
submission/history/clarification/evidence/traces with budget consent and no calls on render.
The graph component implements canvas pan/zoom/drag/Fit and selection callbacks;
physical browser behavior has NOT been verified.

Final complete regression: **127 passed / 0 failed** (110 prior + 17 Stage 6).
Focused final UI rerun: **17 passed / 0 failed**. Source previews, active/bounded graph
reads, AppTest screens/navigation, isolated review/mutation guards, Q&A persistence
and rerun deduplication passed. Streamlit launch/HTTP health 200 and pip check passed.
No paid API tests were run: additional Stage 6 expenditure **$0.00**. All 14 sources
match ZIP/HEAD bytes, 19 protected files and both graph versions remain unchanged.
No production knowledge was approved or graph data modified by UI tests.

Chrome computer-use permission was denied. The user explicitly instructed finishing
with browser visual testing marked unverified. No application screenshots or physical
canvas gesture checks are claimed. **Stage 7 readiness is not claimed until manual
browser/layout/gesture verification.** Existing Version 4/cache-only publisher guards,
operator-led draft sidecar approval and synchronous execution limits are documented.

Installed only Streamlit 1.68.0, st-link-analysis 0.4.0 and required dependencies;
requirements.txt was updated from the verified project virtual environment. No new
agent, independent web service, private QA access, commit/push or Stage 7 work.
Report: `runtime/stage6_review.md`; tests: `runtime/stage6_regression_final.log`,
`runtime/stage6_ui_tests.log`; protection: `runtime/stage6_final_verification.json`.
Launch: `.\.venv\Scripts\python.exe -m streamlit run app.py` (local 127.0.0.1:8501).
Proposed commit: `Implement Streamlit workspaces and governed Stage 6 UI integration`.


## Focused Ask Enterprise AI interpretation remediation (2026-12-19)

Inspected persisted question `qa-60d1e826c19743959d659562a12f068d`.
Its actual approved-role plan was rejected before retrieval because selected
additional cohorts were mistaken for graph cycles. Added actual forest-cycle/depth
validation, intersection of preselected target cohorts, bounded shared-intermediary
path explanations and approved role/evidence references in backend and Ask UI.
The active approved snapshot is explicit context when no temporal restriction is
requested. Precise future rejection reasons are persisted; historical execution
and checkpoint records are unchanged. No question-specific answer or mapping was
added, and financial source-record grain/evidence/approval safeguards remain.

Read-only replay of the saved proposal answers with 100 complete encounter-to-claim
paths through actual clinical-event IDs and 303 source citations. The 101-edge
broad audit association remains distinct from the 100-edge VST_EXPORT claim role.
Pre-change offline regression: 127 passed / 0 failed. Final targeted verification:
24 A07 + 10 new connection tests passed / 0 failed. Full final regression outcome
is recorded in `runtime/graphrag_linkage_review.md` and its linked test log.
All 21 protected file hashes match, including source data, registries, question
history/checkpoints and API ledgers. Active graph integrity verified read-only.
No new API calls ($0.00); fresh paid interpretation deliberately not run.
Report: `runtime/graphrag_linkage_review.md`; actual offline replay:
`runtime/graphrag_linkage_offline_replay.json`. No commit/push or Stage 7 work.

Final full offline regression: 137 passed / 0 failed in 227.909 seconds; exit 0.


Focused repeated-scope remediation: generic compatible concept-scope conjunction before validation, retaining original predicates and relationships and auditing normalization. Contradictory/unsupported scopes rejected. Both persisted failed question plans now replay offline as Answered: 100 encounter-to-claim paths (303 citations), and one EOB original page (with its one approved claim association independently retrieved and verified). Final affected regressions: 46 passed / 0 failed (12 new normalization, 10 connection, 24 A07). No new API calls; 21 protected hashes unchanged. Report: runtime/qa_scope_normalization_review.md; replay: runtime/qa_scope_normalization_replays.json. No Stage 7, commit or push.


## Ontology-bound A07 question planning and bounded repair remediation

Latest browser trace qa-cf0a8450df414425abaeb6cae860fee6 contained a repeated
r1 traversal and disconnected requested entities; it failed cycle/duplicate-join
validation before retrieval. Added strict ontology-bound traversal direction and
target-property variants, explicit connection endpoints, definition-based entity
selection, bounded approved route context, deterministic compatible scope and
reference normalization, and safe path ordering/orientation. Target predicates
and source-retention conditions are preserved. Explicit endpoints impose the
stricter connection constraint. Genuine conflicts/cycles still fail closed.

An invalid internal plan gets at most one specific-error/schema-guided repair;
all attempts and normalization are persisted. Exhausted repair is Planning failed,
separate from genuine Needs clarification. Read-only/evidence/approval checks,
source-record financial grain and active-version safeguards remain in force.
The mixed CSV/PDF evidence dropdown refresh closure was also corrected and tested.

Final complete regression: 172 passed / 0 failed, 218.561 seconds. All four live
scenarios passed (two original questions and their paraphrases), independently
verified by final-code offline replay. Earlier unsuccessful attempts and two
budget-blocked calls remain in history. Encounter formulations retrieved 100
actual complete paths and 302 citations; EOB formulations retrieved one approved
claim/document link and two original citations including EOB_C301.pdf page 1.

Across all live rounds: 19 completed chat requests, 189867 input / 3351 output
tokens, no embedding calls, estimated additional $0.0813084 within the unchanged
shared $0.10 cap. Conservative input reservations were not bypassed; simple final
checks tightened output caps to 512/384 tokens, while production default remains
2200 (constructor permits only 256..2200). No unresolved new charges. All 18
protected original-source/approval/cache files and active graph (1554 nodes /
3972 relationships) remain unchanged. No dependency installs, approval, publication,
private QA access, commit/push or Stage 7. Existing browser visual-verification
limitation is unchanged; Streamlit functional tests passed.

Detailed report: runtime/qa_plan_repair_review.md. Acceptance audit:
runtime/qa_plan_repair_verified_acceptance.json. Final regression:
runtime/qa_plan_repair_complete_regression_tests.log.


## Ask Enterprise AI business-answer presentation

Added a reusable deterministic presentation model and Streamlit adapter over each
question's existing verified answer, approved catalog and persisted retrieval.
Business summaries, amounts/outcomes/dates and numbered filename/page/row citations
lead; contextual unknowns and applicable open exceptions remain visible. Raw
records, hashes, cardinality metadata, original technical response, full limitations
and execution/cost details are expandable. Applies to record/report, calculation,
relationship, document, hybrid, empty, clarification and planning-error answers.
No question-specific mappings or answers were added. Dates are formatted only
when unambiguous, currency symbols require explicit same-amount source evidence,
and calculation grain/precision/groups are unchanged. Legacy connection summaries
are derived only from the existing approved saved paths with the bounded formatter.

Offline verification: all 24 existing verified answers across six persisted answer
categories; 47 tests passed / 0 failed in 6.409 seconds (22 presentation, 24 A07 and
1 existing UI submit/refresh regression). Streamlit AppTest rendered/refreshed the
saved categories and checked technical JSON is expandable. No browser visual
verification is claimed. All 21 protected source/runtime/registry/cache/usage files
remain byte-identical. No Neo4j/OpenAI API calls; additional cost $0.00. No retrieval
safeguard changes, dependency installs, approvals, commit/push or Stage 7 work.
Report: runtime/answer_presentation_review.md; offline views:
runtime/answer_presentation_offline_views.json; final log:
runtime/answer_presentation_complete_tests.log. Refresh Ask Enterprise AI and open
a saved answer to verify the presentation without running a new question.


## Focused Stage 6 visual polish

Explorer-only styles enlarge concept/entity nodes to 80/64 px and labels to 18/14 px;
label-aware initial fit, directed concept layout, compact entity spacing, category
shapes/palette/legend and selected-state styling improve readability. Actual graph
roles/directions, selection callbacks, native pan/zoom/drag, search, filters,
neighbor limits and reset are preserved. No backend logic or other screen redesign.

Discovery Center now renders separate A02/A03/A04 parallel branches, A05 convergence,
human review and gated A06. A07 is a separate on-demand WF02 lane. Current saved
checkpoint status and timestamped historical agent status are explicitly distinct;
unknown status in loaded history is not represented as a skipped/live agent.

Offline verification: 56 passed / 0 failed in 11.951 seconds (9 polish, 22 answer
presentation, 24 A07, 1 UI submit/refresh). Actual saved publication/SQLite history
were used without API clients; callbacks/search/concept/source/role filters,
neighbor expansion/bounds/reset/direction and historical-status semantics passed.
Browser pixel verification and native mouse pan/zoom/drag remain unverified under
the earlier Chrome restriction; no new visual-browser verification is claimed.
No API calls, graph writes, dependency installs, approvals, commit/push or Stage 7.
Report: runtime/stage6_visual_polish_review.md; verification:
runtime/stage6_visual_polish_verification.json; test log:
runtime/stage6_polish_final_regression.log; static workflow preview:
runtime/stage6_workflow_polish_preview.html.


### Stage 6 focused A07 stabilization (2026-12-19)

Implemented approved-schema typed question requests, deterministic record versus
relationship normalization, literal prefix and explicit ALL/ANY filtering, locked
intent/source/measure fidelity during the one bounded repair, original-document
page coverage and quoted observations, separate contextual source differences,
and complete bounded answer verification/pagination. Financial grain, patient
identity and publication authority safeguards are retained. Existing answer tables
support pagination; UI design/navigation/styles are unchanged.

Offline replays of the two persisted failures use corrected declarative requests
against the actual approved artifact, not fresh LLM interpretation: nine patient
source records (three pages), and four document-reported denials across all ten
original EOB pages. Independent original SQLite/PDF/CSV oracles agree. Two source
differences are retained separately rather than substituting remittance reasons.
Focused capability tests: 28 passed / 0 failed. Full offline regression results:
runtime/a07_stabilization_test_results.json. Live graph-dependent UIReadTests are
excluded explicitly, not counted as passed. Detailed report:
runtime/a07_stabilization_review.md. Source oracle and replay outputs:
runtime/a07_stabilization_source_oracles.json and a07_stabilization_replays.json.
All 34 protected files, including 14 original sources, match before hashes.
No paid API calls ($0.00), graph writes, approvals, dependency changes, commit,
push, Stage 6B or Stage 7. Fresh model and real vector verification still require
separate paid-call approval. This is readiness for bounded live verification,
not a claim that fresh natural-language interpretation has been verified.


Final offline regression execution: 223 passed / 0 failed, 223.563 seconds; 8 live graph-dependent tests excluded. The 28 focused stabilization tests are included in the 223 total, not additional to it.


### Stage 6B - focused enterprise UI polish (2026-12-19)

Enhanced all six screens using the existing Streamlit presentation layer: enterprise
navy/teal/indigo visual system, Discover. Understand. Connect. hero and capability
pillars, differentiated actual source cards and static ecosystem illustration,
agent identities/parallel workflow, concept/governance panels, graph legend/frame
and selected details, and saved-answer/question/citation/limitations presentation.
All execution, consent, budget, review, publication and graph interaction handlers
are preserved. No A07/WF02, UIService, answer-model or other backend changes.

Final focused offline suite: 98 passed / 0 failed, including six new
all-screen/provenance/escaping checks and existing graph, answer, A07 and UI
submission/governance regressions. Browser initialization timed out; pixel-level
and native graph mouse interactions remain unverified. All 59 protected backend,
data, dependency and persisted-state hashes match, including 14 original sources.
No model/embedding calls ($0.00), graph writes, ontology/dependency changes,
staging, commits, pushes, Stage 6A reliability redesign or Stage 7. The four known
live A07 failures are unchanged; no new reliability claim is made.
Report: runtime/stage6b_review.md. Test results: runtime/stage6b_focused_results.json.
