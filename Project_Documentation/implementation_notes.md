# OntoWeave AI implementation notes

## Stage 1 — 18 December 2026

Implemented the approved foundation using existing Python 3.11.3 and Pydantic.
No dependencies were added; requirements.txt remains the verified existing snapshot.
No OpenAI calls, Neo4j connections, private evaluation access, commits or pushes occurred.

### Components and storage

- `ontoweave/contracts.py`: strict MT01–MT06 Pydantic records, typed locators,
  observation/proposal separation, evidence requirements and version fields.
- `ontoweave/repository.py`: separate metadata/evidence and trusted-registry SQLite
  storage. Metadata records are immutable within a run; persisted links enforce
  same-run references. Missing evidence, mismatched asset fingerprints and locator
  paths fail validation. SQLite connections close explicitly on Windows.
- `ontoweave/sources.py`: exactly the three approved source roots; safe local
  filename resolution, symlink/junction/traversal rejection, streaming SHA-256,
  deterministic namespaced IDs, bounded inventory/schema/sampling tools.
  Source SQLite uses URI mode=ro and query_only; no public arbitrary SQL tool.
  Samples have a 100-row limit, returned tools a 64 KiB serialized limit,
  and SQLite connections an approximately one-million-VM-instruction work limit.
- `ontoweave/stage1.py`: offline initializer persists source registration, source
  snapshot, run and file assets. Repeated initialization preserves identical
  snapshot IDs, creates distinct run IDs, and never seeds trusted knowledge.
- `runtime/metadata.sqlite3`: source registry, snapshots, runs, records and links.
- `runtime/registries.sqlite3`: separate golden_entities, trusted_semantics and
  validated_findings tables, all initialized empty. Approval/version/provenance
  columns are present; approval service is deliberately deferred to Stage 3.

The original runtime ZIP and DOCX are unchanged. Only data/sources was extracted:
one SQLite file, three CSVs and ten PDFs; all 14 files match archive bytes.
The DOCX paragraphs/table text were converted in document order into UTF-8
`config/runtime_business_context.md`, without inferred mappings or extra facts.
Document formatting is flattened; the DOCX remains authoritative.

`/runtime/` is narrowly ignored. Extracted source assets remain trackable.
Existing .env, connectivity scripts and approved specifications were not modified.

### Tests and verification

Run from the project root in VS Code PowerShell:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -m ontoweave.stage1
git status --short
git diff -- .gitignore
```

Use explicit unittest discovery under tests: root test_llm.py and test_neo4j.py
are executable connectivity scripts and must not be collected for offline tests.
The initializer creates local state if absent and another inventory run if repeated.
Tests use disposable source copies; mutation tests never modify original assets.

Coverage: archive/source byte identity; schemas and samples; SQLite write denial;
SQL name injection; traversal and file-type rejection; row and result-byte limits;
SQLite work limit; CSV physical lines including multiline records; PDF inventory;
all six contract round trips; missing-reference rejection; immutable records;
fingerprint consistency; required locators; empty registries; persistent restart;
unchanged/changed snapshot identity; initializer with network sockets blocked.

Initial run: 11 tests, five errors (four Windows connection-cleanup errors and
one missing-file exception mismatch). Fixed connection lifecycle and checked file
types before resolution. Second run: 11/11 passed. Two additional budget tests
were added for final verification; final execution is recorded in build_progress.md.

### Boundaries and remaining work

No discovery agents, semantic mappings, ontology, graph writes, workflow approval,
vector retrieval or UI are implemented. PDF text/page extraction starts in Stage 2;
Stage 1 inventories and fingerprints PDFs only. Detailed attribute profiling,
relationship investigation and operational interpretation also start in Stage 2.
Stored Stage 1 evidence references are validated structurally; semantic correctness
and source record/page resolution need discovery-stage validation. No business
acceptance or private evaluator tests were executed. No connectivity was rechecked.
The configured Neo4j database and all existing graph content remain untouched.

Proposed commit: `Implement Stage 1 source foundations and TS01 persistence`


## Stage 2 ? independent discovery agents (18 December 2026)

### Implementation

- `discovery_tools.py`: bounded read-only SQLite/CSV scans, schema and attribute
  profiles, observed single/composite key checks, declared constraints, exact value
  overlaps and observed cardinalities. Candidate joins are evidence-linked proposals,
  never semantic equivalence. A04's event-specific overlap preserves event scope.
- `discovery_agents.py`: A02, A03 and A04 only. LangChain StructuredTools and actual
  GPT-4.1 Mini tool selection, up to three investigation calls and one structured
  final call. Zero automatic transport retries. One explicit output correction may
  reuse persisted observations without rescanning or repeating paid discovery.
- `discovery_store.py`: TS01 observations/candidates/exceptions, durable evidence
  aliases, execution status/events, tool names/arguments, elapsed times and safe
  error types. No hidden reasoning or credential-bearing exceptions are logged.
- `llm_budget.py`: durable SQLite cost reservations and usage ledger, cumulative
  Stage 2 target at most $0.50, conservative input byte/token envelope (64,000),
  1,600 output-token investigation limit, final limits 6,000 (A02/A04) and 16,000
  (A03). Unknown usage or transport outcomes stop further paid calls. Successful
  identical requests can reuse persisted responses; reused responses bill no new
  tokens. Unresolved reservations must be reconciled, never silently deleted.
- `stage2.py`: explicit independent agent runner; deterministic offline mode by
  default, paid calls require --live. Reports and API responses remain under
  ignored runtime storage. There is no A01/A05 orchestration, registry approval,
  graph connection, ontology publication or UI in Stage 2.

### Evidence and boundaries

Each scan persists original row observations. SQLite row evidence uses observed
primary keys (rowid if no declared key); CSV locators preserve physical starting
lines, including multiline records. Profiles and overlap evidence identify their
schema/file and complete bounded scan scope. A03 uses actual PyMuPDF page text,
retains document/page references and source wording, and stores extracted raw and
normalized values separately in proposed MT05 records. Exact source quotes and
known evidence/asset references are validated before candidate persistence.
Missing document extraction creates coverage exceptions; unknown amounts stay
unknown. A04 interpretations are MT06 review-required exceptions, and reference
associations are unapproved MT04 candidates. Deterministic source infrastructure
also inventories/profiles the supporting datasets used by A04; it does not add an
agent or seed a registry.

Only the approved source roots and minimal runtime briefing enter discovery.
Source fingerprints are compared with the run snapshot before inspection and
before inference persistence. Original source assets remain unchanged and retain
Git's `data/sources/** -text` byte-preservation rule. No private QA is accessed.

### Dependencies and API pricing

Installed only PyMuPDF 1.26.7, verified local import, and refreshed requirements.txt.
The latest PyMuPDF package's unnecessary layout/ML dependency download was cancelled
before installation; those packages were not installed. Pandas was unnecessary:
standard-library CSV, SQLite and Decimal provide deterministic measurements here.

GPT-4.1 Mini standard text pricing was verified on 18 December 2026 at
https://developers.openai.com/api/docs/models/gpt-4.1-mini : $0.40/million input,
$1.60/million output. Estimates conservatively ignore cached-input discounts and
are usage-based estimates, not an independently reconciled OpenAI invoice. The
existing approved model was retained. The published model page marks it deprecated;
no model migration was made. Pricing must be rechecked before later paid stages.

### Commands

From the project root in VS Code PowerShell:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -m ontoweave.stage2 --agent A02
.\.venv\Scripts\python.exe -B -m ontoweave.stage2 --agent A03
.\.venv\Scripts\python.exe -B -m ontoweave.stage2 --agent A04
```

Offline commands create new inventory/observation runs; they do not call OpenAI.
Add `--live` only to request another paid investigation. All paid invocations share
one durable Stage 2 ledger and $0.50 ceiling; rerunning creates another discovery
run, so inspect persisted results first. To correct one failed structured output:

```powershell
.\.venv\Scripts\python.exe -B -m ontoweave.stage2 --agent A02 --live --repair-run <run-id>
```

Do not collect root test_llm.py/test_neo4j.py as offline tests. No private evaluator
or full application acceptance run is included. Actual live results, costs and
final tests are recorded in build_progress.md at the Stage 2 checkpoint.


### Validation failures and partial results

The first A02 live result violated citation and agent-output contracts. Its raw
response remains in the private local API ledger, not trusted metadata. One paid
correction fixed the enum/shape violations but retained eight paraphrased quotes.
Those eight summaries were rejected, never rewritten into source evidence.
Measured metadata and eight evidence-referenced contextual associations were
retained. Invalid inference is explicitly quarantined in MT06 and execution events;
reports mark the rejection count and limitations. Candidate references and exact
quotes are still checked individually; validation has not been bypassed. Stored
results can be validated offline with `--validate-run <run-id>`, without another
API request. Evidence aliases are durable and reports resolve them to full IDs and
source locators. Earlier failure events and exceptions remain historical evidence.

Document page coverage is checked; a field on every page does not prove complete
attribute extraction. Semantic interpretation, normalization ambiguity and candidate
relationships still require human review in later approved stages. Stage 2 never
marks an inferred candidate approved or writes a Trusted Knowledge Registry.


### Final Stage 2 verification and persistence details

Final combined suite: 32 technical tests passed in 92.267 seconds (13 Stage 1
regressions plus 19 Stage 2 tests). They are distinct from private application
acceptance. Verified 14 original working source files and HEAD blobs against ZIP
entries. SQLite integrity and foreign keys passed; all trusted registry tables
remain empty. All three real agent tests completed with explicit quarantines and
an A03 targeted coverage supplement. Final usage/cost and per-agent counts are in
build_progress.md and ignored runtime/stage2_summary.json.

Later result versions append to agent_result_revisions; the original agent_results
snapshot is retained. Read the highest revision if present, otherwise the original.
A03 --supplement-run <run-id> --live permits at most one targeted call for pages
with no retained fields. It preserves old candidates, adds an immutable result
revision and does not rescan source documents. A04 offline validation can measure
reference candidates from the persisted table/column selection, scoped separately
to each observed event type. Complete timestamp bounds are deterministic. Aggregate
claims supported only by a schema or single row/page are quarantined.

Initial development tests caught API-ledger SQL placeholder and immutable exception
ID collisions; both were fixed and regression tests passed. Repeated source tools
reuse the original observations rather than changing immutable timestamps.
Historical errors/coverage exceptions remain visible even when later results fill
coverage. They must not be confused with the current retained result version.

Stage 2 is complete for review. No Stage 3 integration, ontology/graph publication,
UI, commit or push has been performed.


## Focused Stage 2 remediation

New modules: discovery_validation.py (exact citations, allowlisted transformations,
source-span traces and independently recomputed cardinality), discovery_governance.py
(append-only lifecycle and fail-closed eligible discovery bundles), and
stage2_remediation.py (offline replay/inspection). DiscoveryAgent now validates
citations/fields/relationships through these functions before persistence and
reconciles lifecycle afterward. Evidence alias allocation reuses durable IDs when
stores are reopened. No extra agent, framework, trusted registry or source exists.

Source observations and original record payloads remain immutable. Lifecycle lives
in append-only discovery_dispositions; effective exception projections distinguish
open/resolved/rejected/superseded while raw original MT06 status remains historical.
Candidate validation is not human approval. Original MT05 revisions are superseded,
not overwritten; new definitions separate agent_reported_value, source raw_values,
normalized_value, quote_start and transform spans/version. Ambiguous, invented,
malformed or nonfinite values are rejected. Multi-value members must each match a
distinct nonoverlapping source span. No arbitrary executable mapping is accepted.

Consumer contract for subsequent approved integration:
`DiscoveryGovernance(root).eligible_discovery(run_id)`. It verifies current source
fingerprints, a complete record-set manifest, policy version, record hashes and
proofs. Only eligible_candidates may be used as validated discovery proposals.
unresolved_conflicts and open_issues are review-only context; historical_records
are not current assertions. measured_observations are explicitly separate from
agent interpretations. Do not reconstruct current state by scanning raw records
or older agent_results snapshots. No Stage 3 agent or workflow was implemented.

Additional estimated API cost: zero; no model retest needed. Baseline 32 offline
tests and final 42 tests passed; final runtime 92.709 seconds. Raw 1,879 original
record payloads, API ledger, 14 source assets and HEAD blobs were verified unchanged.
Current state, evidence examples, remaining uncertainty and verification commands
are in the updated discovery review/build progress and ignored remediation summary.

## Stage 3 orchestration and semantic review — 19 December 2026

Implemented on approved commit `5887e95`. `discovery_graph.py` provides deterministic
A01 supervision, actual three-way LangGraph A02/A03/A04 fan-out and a barrier before
A05. Branch state contains durable references and statuses, not copies of the source
corpus. SQLite asset insertion is atomic across branches; only A02 owns MT02 records.
Governance reconciliation runs after discovery convergence. Missing/failed branches
stop semantic inference. Production runners always invoke the existing LangChain
discovery agents; dependency-injected runners are restricted to synthetic tests.

`semantic_models.py` defines the public declarative plan. `semantic_agent.py`
consumes eligible discovery candidates, measured observations, current exceptions,
the minimal business briefing and valid previously approved registry records.
Unresolved conflicts remain review context rather than eligible mappings.
`semantic_wire.py` builds finite citation choices and physical binding selectors
from actual runtime metadata: source column addresses and validated document
attributes. Selecting a binding does not approve a business mapping. Model-inferred
concepts, property names, concept assignments and relationship meanings remain
unapproved interpretations. Trusted code resolves original citations and measured
cardinality; the full public-plan validator still checks source membership,
relationship direction, transforms, original row identity and measurement proofs.
Document mapping selectors consume an existing normalized candidate without
recasting it; their validated type and identity transform are compiled directly.
Structured bindings expose actual samples and deterministically supported parsers.
No canned plan, predefined business ontology or executable model code is used.

Each A05 invocation permits at most two structured attempts, 11,000 output tokens
per attempt and zero transport retries. Failed responses remain in the usage audit.
The Stage 3 budget uses a separate durable ledger with a cumulative $0.50 ceiling,
atomic reservations including in-flight parallel requests, conservative input-byte
limits (100,000 including framing allowance), and a stop on unknown API cost.
`retry --live` is an explicit operator action for the saved failed task; it does not
repeat completed discovery branches. CLI inspection and human review use no LLM.

`workflow_store.py` stores immutable proposal versions and hashes, human decisions,
application receipts and approved registry bindings. `SqliteSaver` persists real
LangGraph interrupts in `runtime/checkpoints.sqlite3`. Corrections create a new
version and interrupt again; they are never implicit approvals. Approvals bind the
exact reviewed hash and source snapshot. A forged/stale decision, changed source,
nonexistent mapping or unsupported relationship fails validation. Rejection writes
no trusted knowledge. Resume is idempotent after a recorded applied decision.

`trusted_registry.py` writes the existing three logical registry tables only after
an explicit persisted approval. Stable IDs are assigned during approval, original
source/evidence references and approver/time retained, and unchanged approved
content reused without duplication. Both measured endpoints are fingerprint
dependencies; changed supporting sources mark affected records `needs_review` with
an audit event. Approval and exact-plan registry bindings share an attached-SQLite
transaction. Golden entities require original cross-source record locators and a
validated unique measured match; structural overlap alone is insufficient.
Canonical mapping, relationship and rule references resolve to actual assigned
registry IDs. Mapping identity includes its owning concept; relationship identity
includes its directed endpoints, preventing collisions between distinct proposals
on the same physical sources.
Reuse selects only the latest approved version and never falls back to an older
version when the latest needs review. Historical versions remain auditable.
Review packets separately expose `approval_blockers`: an exception whose evidence
does not support its affected source scope may be inspected at the checkpoint but
cannot be approved. Both CLI/service submission and registry application enforce
this gate. Human correction creates another immutable version for fresh review;
the application never silently rewrites an agent's narrative or source citations.

Added only `langgraph-checkpoint-sqlite==3.2.0` and its required transitive packages
`aiosqlite==0.22.1` and `sqlite-vec==0.1.9` to the dependency snapshot. The latter is
unused here; embeddings/vector indexing remain outside Stage 3. No A06/A07, Neo4j
connection/publication, Streamlit integration or Stage 4 implementation was added.

Regression command: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
The repository-root connectivity scripts are not offline tests and are deliberately
not collected. Final execution details, live checkpoint, spending, review commands,
evidence examples and limitations are recorded in `runtime/stage3_review.md`.

Final Stage 3 regression: 56 tests passed, zero failures/errors, 157.142 seconds.
The real workflow is paused at version 1 of `wf-stage3-live-review`; fresh-process
status/show restore the same interrupt. It is not approved: ex2–ex5 contain four
source-scope citation blockers requiring human correction/rejection. The live plan
is partial (41 structured-field and 12 single-document attribute mappings).
All three registries remain empty; no human decisions have been recorded.
Stage 3 actual API usage totals 293,170 input / 54,978 output tokens over 19 requests,
including eight rejected A05 responses, estimated conservatively at $0.2052328.
No charges are unresolved. Do not advance to Stage 4 until review and explicit
user approval; no further calls were made after the successful live interrupt.

The subsequent offline semantic coverage review created unapproved version 3
using existing eligible event relationships and original document/record evidence.
See runtime/semantic_review.md for actual bridge, document links, identity conflict,
optionality and grain checks. No business/source mappings were hardcoded into the
application. One defect was exposed during revised-candidate persistence: A05
relationship IDs depended on relation content but omitted changed concept endpoint
versions, causing an immutable-record collision. IDs now include the actual
from/to concept IDs. A synthetic regression verifies both versions remain immutable
and repeat persistence is idempotent. Full regression: 59 passed in 139.003 seconds.
The current proposal remains at human review; all trusted registries remain empty.

## Stage 4 A06 — approved publication

Subsequently the user explicitly approved Version 4 (85 selected items). A06 now
loads that exact applied decision/hash/snapshot and bound registry versions, checks
source and evidence validity, and compiles deterministic ontology/graph manifests.
It does not approve or regenerate semantic knowledge. Semantic stable IDs come
from approval bindings; instance IDs are original source-record namespaces/locators.
No account-based or inferred patient merging is performed.

New modules: publication_plan.py (approved compiler and disabled document-link
draft), publication_embeddings.py (durable $0.50 reservation/cache/usage policy),
publication_graph.py (local configured Neo4j, controlled parameterized graph writes,
vector index, full-manifest validation and CAS activation), ontology_publisher.py
(A06 staged orchestration and audit) and stage4.py (CLI). Existing LangGraph adds
A06 only behind explicit publication_requested; ordinary Stage 3 approval still
does not trigger chargeable publication. Checkpoints retain active ontology/graph
versions and A06 completion references.

Original records are materialized independently at source grain, with JSON original
and mapped values, exact decimal strings/type metadata and null/unknown fields.
Relationship joins come only from approved measured candidates, including actual
event scope and endpoint direction. Their min/max degrees and unmatched counts are
retained. Exceptions/quarantines are review context, never approved assertions.

Only original PDF pages referenced by approved items are chunked (1,000 characters,
150 overlap, page-bound offsets). OpenAI text-embedding-3-small/1536 dimensions and
$0.02/M input pricing were verified before payment. Requests have zero transport
retries, input/batch limits, atomic durable cost reservations, unknown-charge stops,
actual server usage and model/text/dimension cache keys. Neo4j per-app/version chunk
labels/indexes and active-version filters prevent cross-version retrieval leakage.

Graph activation is transactional after full content/retrieval validation and an
immediate approval/source recheck. The control pointer is authoritative; artifacts
exist first, and idempotent replay reconciles a cross-store interruption. Inactive
staging is not returned by supported retrieval. No publication code deletes data.
Integration cleanup is limited to unique test-owned app/index/sentinel identities.

Active version:
`publication:12cfa616e0dc7d6c8e33e883be103837c4f7737783b71bafb445bc3b9d2b378b`.
Actual graph: 1,553 version nodes + one control, 3,962 edges, 696 entity instances,
20 chunks; vector index ONLINE and actual retrieval passed. Offline regression
70 passed in 172.784 seconds; four real Neo4j tests passed in 55.812 seconds.
Additional API estimate $0.00004978 / 2 calls / 2,489 input tokens, no unknown costs.
No additional packages were needed. Details and verification commands are saved in
runtime/stage4_review.md. Deferred EOB link contracts remain unapproved/disabled;
no A07, Stage 5, commit or push was performed.

Final graph validation checks raw node/relationship row counts as well as complete
property equality, preventing duplicate IDs from being hidden by dictionary
deduplication. It verifies every relationship endpoint's application and version.
Synthetic and actual Neo4j inactive-version tests reject duplicates and substituted
cross-version endpoints; the active production graph passed live revalidation.
Approved unfiltered/scoped audit relations may share physical endpoint pairs while
having different semantic IDs. Future traversal/calculation must choose explicit
approved relation IDs/scopes and preserve source-record grain, not aggregate every
generic OW_LINK path indiscriminately.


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
