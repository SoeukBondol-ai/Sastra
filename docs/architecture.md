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

## Current foundation

Issue #1 establishes `backend/` in this repository (uv, FastAPI, a typed `GET /health` liveness response, pytest and Ruff) and the separate `Sastra-front` repository (Vite, React and strict TypeScript with an initial Sastra page). Each repository has its own GitHub Actions workflow. See the root README for setup and verification commands.

The backend validates one multipart PDF at `POST /api/documents` and extracts its text layer page by page in a worker thread. The upload route handles HTTP validation and safe response metadata; `app/extraction.py` handles PDF parsing without depending on FastAPI. Responses preserve English and Khmer Unicode, a per-upload document UUID, and one-based page references. Blank and image-only pages carry `no_extractable_text`; individual decoding failures carry `text_extraction_failed` without dropping subsequent readable pages. Neither warning claims OCR or complete extraction. Test fixtures contain synthetic text and images, including a Unicode character map for Khmer; they do not verify every font encoding or complex visual reading order.

Uploads and extracted text are not persisted. Document IDs are response-scoped references until metadata and page storage are implemented in issue #4. Storage, retrieval, generation, verification and permissions remain proposed. The frontend does not yet make API calls, and the health endpoint has no database or model dependencies.
