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

Issue #1 establishes `backend/` in this repository (uv, FastAPI, a typed `GET /health` liveness response, pytest and Ruff) and a separate sibling project, `Sastra-frontend/` (Vite, React and strict TypeScript with an initial Sastra page). Each project has its own GitHub Actions workflow; the frontend workflow will run when the project is published in a separate repository. See the root README for setup and verification commands.

The backend now validates one multipart PDF at `POST /api/documents` and returns its display filename, byte size and page count. It does not persist the upload or extract text. Storage, retrieval, generation, verification and permissions remain proposed. The frontend does not yet make API calls, and the health endpoint has no database or model dependencies.
