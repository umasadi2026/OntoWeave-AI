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
