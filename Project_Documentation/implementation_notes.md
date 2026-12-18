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
