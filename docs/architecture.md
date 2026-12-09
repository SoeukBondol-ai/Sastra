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

The backend validates one multipart PDF at `POST /api/v1/documents` and extracts its text layer page by page in a worker thread. Environment configuration is validated once in `app/settings.py` when the app is created. The upload route handles HTTP validation and safe response metadata; `app/extraction.py` handles PDF parsing without depending on FastAPI. Responses preserve English and Khmer Unicode, a per-upload document UUID, and one-based page references. Blank and image-only pages carry `no_extractable_text`; individual decoding failures carry `text_extraction_failed` without dropping subsequent readable pages. Neither warning claims OCR or complete extraction. Test fixtures contain synthetic text and images, including a Unicode character map for Khmer; they do not verify every font encoding or complex visual reading order.

PostgreSQL now stores document UUIDs, safe filenames, byte/page counts, creation timestamps, extraction status, warning counts, and each page's text and warning. Original PDF bytes are not stored. `app/storage.py` exposes a typed repository interface and implements SQLAlchemy transactions: the parent document and all pages commit together or roll back together. A composite document/page primary key, foreign key and check constraints protect page references and valid metadata values. Alembic owns schema versioning; startup does not silently create tables or run migrations.

`POST /api/v1/documents` returns success only after persistence commits. IDs are durable across API restarts; repeated uploads are separate records. `GET /api/v1/documents` returns paginated metadata, newest first with UUID tie-breaking, and omits page text and private paths. PostgreSQL I/O and PDF extraction run outside the event loop. Each repository operation owns its session, while the app owns and disposes its engine/pool during its lifespan. Storage failures return a static 503 response without SQL diagnostics or bound parameters.

Integration tests use real PostgreSQL and the versioned migrations in isolated schemas. They cover migration reversibility/model agreement, page text/warnings after a new API instance starts, document listing, and rollback after a real page constraint failure. CI supplies a dedicated PostgreSQL service. Unit tests use an explicit in-memory repository double rather than claiming SQLite proves PostgreSQL behavior.

Keyword retrieval: on upload, `app/retrieval.py` splits each page into overlapping chunks (about 800 characters, 120 overlap) that never cross pages, cut at line, sentence (including Khmer ។), or word boundaries and never inside a Khmer consonant cluster. `app/text.py` turns text into search terms: NFC-normalized, case-folded words for spaced scripts and overlapping character bigrams for Khmer runs, which avoids depending on a Khmer word segmenter. Chunks, their terms (a GIN-indexed text array) and character offsets into the page text are stored in `document_chunks` in the same transaction as the document. Search fetches chunks sharing any query term and ranks them with BM25 (k1 1.2, b 0.75) in Python, so the PostgreSQL repository and the test double score identically; an integration test checks that they agree. `python -m app.indexing` rebuilds chunks from stored pages.

Answers: `app/answering.py` defines an `AnswerGenerator` adapter. The default extractive generator quotes retrieved sentences and needs no model; `OpenAICompatibleGenerator` calls vLLM or another OpenAI-compatible server. Both return citations built from retrieved chunks, never from model output, so every citation is an exact document/page/character range. Model-produced source numbers are checked against the passages that were sent, and uncited answers become `insufficient_evidence`. Passages are delimited as untrusted sources and the system prompt forbids following instructions inside them; this reduces but does not eliminate prompt-injection risk.

Dense retrieval, claim-level verification and permissions remain proposed. The frontend does not yet make API calls. The app is a local development foundation without authentication; add ownership/access checks before shared use. `/health` checks liveness without querying the database or model services. Document routes require a configured, migrated PostgreSQL database. Document/page read and keyword search APIs exist; pgvector and frontend search/evidence views remain later work.
