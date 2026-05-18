# RAG Quality Assurance

## MVP Quality Checks

ViceMe validates the knowledge retrieval path with:

- ingestion tests;
- relevant document ranking tests;
- empty query rejection;
- graceful fallback for unknown queries;
- citation/source attribution tests;
- `precision@k`;
- expected source retrieved;
- retrieval confidence;
- hallucination-risk flag for claims without citations.

## UI Evidence

The Goals page includes a RAG QA panel showing:

- `precision@k`;
- expected source retrieved;
- retrieval confidence;
- hallucination risk;
- fallback warning.

## Current Limits

This is not a full offline evaluation benchmark. Production should add:

- labeled retrieval test set;
- precision/recall over a larger corpus;
- semantic relevance evaluator;
- answer faithfulness scoring;
- bias and accessibility review over representative user profiles.
