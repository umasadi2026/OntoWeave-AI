# OntoWeave AI — Approved Project Baseline

**Baseline date:** 18 December 2026. **Status:** design approved; implementation pending.

## Product
OntoWeave AI is an agentic enterprise ontology discovery and intelligence platform, aligned with SemantiQ Weave. Initial demonstration: a fictional US healthcare provider revenue-cycle ecosystem, serving Emily (revenue cycle analyst). Discover technical, structural, operational and business evidence from disconnected sources; infer candidate semantics with minimal business knowledge; require human review; publish a unified ontology and a Neo4j knowledge graph; provide grounded GraphRAG answers.

Scope: single-user, on-demand, local functional proof of concept. It does not replace transactional systems, perform ETL/ELT, serve as production MDM, or prescribe clinical decisions. No prebuilt ontology, source mapping or answer graph. No production security claims, continuous monitoring, OCR or formal OWL reasoning in the MVP.

## Approved decisions
| ID | Decision |
| --- | --- |
| D01 | Streamlit frontend |
| D02 | Modular Python application services, independent of UI; no FastAPI for MVP |
| D03 | Versioned JSON ontology (concepts, properties, relations, constraints, mappings, rules, evidence and approval metadata) |
| D04 | Three lightweight SQLite Trusted Knowledge Registry tables: golden entities/crosswalk, trusted semantics, validated findings. Start empty; explicit human approval; retain provenance, versions and reviewer/time |
| D05 | On-demand discovery, separate user-triggered Q&A. No continuously running agents |
| D06 | Minimal business context, without preconfigured organization-specific maps |
| D07 | Target all 32 application acceptance tests, prioritize working end-to-end demo first and report unexecuted/failed tests |

## Core product modules
M01 Source Connectivity; M02 Metadata & Evidence Discovery; M03 Semantic Intelligence; M04 Ontology Engineering; M05 Knowledge Graph Management; M06 Knowledge Consumption. Orchestration, governance and observability are cross-cutting.

## Seven logical agents, not separate services
| ID | Responsibilities |
| --- | --- |
| A01 | Supervisor: discovery workflow state, source/run initialization, events, progress and routing |
| A02 | Structured Data Discovery: schema inventory, declared constraints, profiling, observed candidate keys and structural relationships using read-only tools |
| A03 | Unstructured Data Intelligence: text-native EOB extraction, terminology, attributes, document-page evidence; extract from contents, not filenames alone |
| A04 | Operational Intelligence: interpret interface audit event evidence, original references and dependencies, distinguish event types |
| A05 | Semantic Intelligence: consolidate evidence, propose concepts, mappings, relationships, crosswalks and rules, reconcile approved knowledge and flag conflicts |
| A06 | Ontology & Knowledge Graph: deterministically validate and publish approved versioned JSON and Neo4j knowledge with source lineage; protect last successful publication |
| A07 | GraphRAG Intelligence: on-demand graph traversal, vector/text evidence retrieval, grounded answers, deterministic calculations, limitations, validation and optional finding proposals |

A02–A04 execute independently and converge at A05. Validation and human approval are workflow nodes and services, not additional agents. A07 does not self-approve and does not rebuild the ontology for each question.

## Data foundation
| Source | Format | Registered path after extraction | Volume |
| --- | --- | --- | --- |
| S01 Clinical | Read-only SQLite | data/sources/S01_clinical/clinical_system.db | 5 tables, 376 rows (50 patients, 5 clinicians, 100 encounters, 120 service records, 101 audit events) |
| S02 Revenue cycle | UTF-8 CSV | data/sources/S02_revenue_cycle/ | 3 files, 310 rows (100 claim headers, 120 claim lines, 90 remit records) |
| S03 Payer correspondence | PDFs | data/sources/S03_documents/ | 10 text-native EOBs, 3 layouts |

All fictional; 14 original source files. Independent verification of 33 static checks passed. Do not seed business mappings from the data foundation manual, expected graph contract or private evaluator. This inventory is for developers; agents must inspect registered source paths themselves. Do not infer business semantics from counts.

## Architecture and technical stack
Windows VS Code, Python 3.11.3 virtual environment, LangChain, LangGraph, OpenAI GPT-4.1 Mini, Neo4j local database `ontoweave`, graph and vector retrieval, Streamlit, Pydantic, SQLite, Pandas, PyMuPDF, Plotly and PyVis (compatible versions to be tested). Use deterministic tools for extraction, arithmetic and writes; LLM for interpretation and bounded inference. Use secure local `.env` (excluded from Git). Track API usage, initial prepaid budget $5; avoid unnecessary calls. No secrets or private evaluation data in the repository.

## User workspaces
Source Ecosystem; Agent Discovery Center (including metadata/evidence explorer); Unified Ontology/Ontology Studio (including registry review); Knowledge Graph Explorer; Ask Enterprise AI. Display real statuses and citations, not preseeded demo metrics.

## Checkpoint and implementation sequence
Environment, LangChain/LangGraph installation, OpenAI and Neo4j connectivity, source data validation and Git setup completed locally. Initial baseline commit 08e4519 includes dependencies, ignore file and two connectivity tests. No seven-agent application or acceptance runs yet. TS01 and TS02 approved; minimal business context reviewed/adopted. Prepare implementation instructions; extract runtime sources; implement repository/models; build and test A02, A03, A04; integrate A01 and A05, human review and A06 publication; implement A07; integrate Streamlit; evaluate and rehearse. Commit reviewed, tested increments. Existing design decisions must not change without user agreement.

## Acceptance
The separate private evaluator contains 20 business questions, five Trusted Knowledge Registry checks, seven functional gates; full acceptance target >=18/20 business questions with 100% required numeric accuracy and citation validity, mandatory correct handling of specified uncertainty/conflict questions, all registry and functional gates. Do not present a partial demonstration as full acceptance. Basic approval and persistence are prioritized; unchanged-rerun and controlled evidence-revalidation tests remain full-acceptance targets and may be deferred only with disclosure if time runs out. No oracle facts or specific test answers are embedded in this baseline.
