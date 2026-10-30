# Sastra architecture

## Research goal
Evaluate bilingual Khmer–English retrieval and evidence verification for academic documents.

## Proposed architecture
- Web: React + TypeScript research workspace.
- API: FastAPI with typed request/response models.
- Ingestion: validate PDF uploads, extract page-wise text, preserve source and page metadata.
- Storage: PostgreSQL and pgvector with explicit ownership and document access controls.
- Retrieval: compare BM25, dense multilingual embeddings, then hybrid reciprocal-rank fusion.
- Generation: LLM adapter, small local baseline initially and vLLM when compatible GPU resources exist.
- Verification: answer citations map to real source-page passages; identify unsupported claims.

## Boundaries
No arbitrary code execution from PDFs. Avoid logging raw uploaded content. Keep external model calls explicit. OCR, multi-tenant permissions and fine-tuning are later extensions.

## Research metrics
Recall@5, MRR, citation correctness, answer quality, unsupported-claim rate, p50/p95 latency, throughput and GPU usage when available.

These are proposed components, not implemented functionality.
