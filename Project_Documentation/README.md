# OntoWeave AI — Project Documentation

This folder records the approved pilot baseline and contains the two original assets safe for the application build. The full six-file archive is maintained separately in ChatGPT Library, in **OntoWeave AI - Private Project Archive**. It contains the original architecture specification, data foundation manual, acceptance criteria, minimal business context, runtime sources and synthetic data/QA kit.

| Item | Purpose |
| --- | --- |
| PROJECT_BASELINE.md | Approved product scope, architecture, execution and development checkpoint |
| TECHNICAL_CONTRACTS.md | TS01 metadata/evidence record types and TS02 agent workflow/state contract |
| SemantiQ_Weave_Pilot_v1.0_Minimal_Business_Context.docx | Original neutral runtime orientation |
| Data_Foundation/SemantiQ_Weave_Pilot_v1.0_Runtime_Sources.zip | Original runtime-only source package |

## Isolation rules

Keep private QA, generator, expected answers, canonical fixture, golden crosswalk, controlled variants, and detailed answer-bearing reference manuals outside this repository and outside all agent prompts, connector roots, embeddings and graph imports. The runtime ZIP contains only the source assets and its README. Extract its data directory into the application workspace when implementation starts; register only the three approved source paths. Do not register this documentation folder or the repository root. The general business context is orientation, not evidence for organization-specific claims.

The original files retain their SemantiQ Weave pilot names. OntoWeave AI is the approved product name. The synthetic data foundation has passed 33/33 source-data checks; the application acceptance tests have not been executed. The full QA kit remains the independent evaluator's oracle.

This documentation commit does not install dependencies, modify the existing source scripts or implement the agents.
