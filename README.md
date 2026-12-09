# Sastra

Sastra is a proposed bilingual Khmer–English, evidence-first document research workspace for students and researchers.

This repository contains a FastAPI backend with PDF validation, page-wise text extraction, and PostgreSQL persistence, alongside project planning and collaboration tools. The React/TypeScript frontend lives in the separate [Sastra-front repository](https://github.com/SoeukBondol-ai/Sastra-front). Retrieval, authentication, and model serving are not implemented. Sastra will investigate multilingual retrieval, document-grounded answers with verifiable source pages, and inference performance using LLMs and vLLM.

See [architecture](docs/architecture.md), [evaluation](docs/evaluation.md), [roadmap](docs/roadmap.md), [project management](docs/project-management.md), and [contributor instructions](AGENTS.md) for architecture and team workflow.

## Local setup

The canonical document API is `/api/v1/documents`. The early `/api/documents` URLs remain compatibility aliases; new clients should use v1. OpenAPI at `/openapi.json` describes contract version `1.0.0`, and `/docs` remains the interactive entry point. See [API versioning and browser origins](docs/api-versioning.md).

Backend prerequisites: Python 3.12, [uv](https://docs.astral.sh/uv/getting-started/installation/) (CI uses 0.11.0), and PostgreSQL 17. The local setup below uses Docker with Compose for PostgreSQL. The separate frontend requires Node.js 24 LTS with npm; Node.js 26 is also supported. No GPU, model weights, or external model credentials are needed.

From the repository root, start the API:

```sh
cd backend
uv sync --locked
cp .env.example .env
docker compose up -d --wait db
uv run --env-file .env --locked alembic upgrade head
uv run --env-file .env --locked uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The example credentials are for a local development database only. Keep real credentials in the ignored `.env` file or the runtime environment. For an existing PostgreSQL server, set `SASTRA_DATABASE_URL` instead of starting Compose. Both `postgresql://` and `postgresql+psycopg://` URLs use the psycopg driver. Run migrations explicitly before using the document API; the app does not create or migrate tables at startup. `app/settings.py` loads `SASTRA_DATABASE_URL`, `SASTRA_CORS_ORIGINS` and `SASTRA_MAX_PDF_BYTES` once when the API starts; an invalid value fails startup with an error that names the variable without echoing its value.

Compose binds PostgreSQL to `127.0.0.1:5432` and stores data in a named volume. `docker compose stop db` stops the database while retaining that volume. The original PDF bytes are not retained; document metadata and extracted page text are persisted. The current API has no authentication or per-user access controls, so keep this foundation local until those features are implemented.

Check `http://127.0.0.1:8000/health` with a browser or `curl`:

```sh
curl http://127.0.0.1:8000/health
# {"status":"ok"}
```

Interactive API docs are at `http://127.0.0.1:8000/docs`. The health endpoint checks API liveness only; it does not connect to PostgreSQL. With no database configured, the API can still serve `/health`; document endpoints return a safe `503`. Unavailable storage or missing migrations also produce `503` rather than reporting a successful upload. Database exception details and SQL parameters are not included in API responses.

### Try a PDF upload

Use `POST /api/v1/documents` in the interactive API docs or run:

```sh
curl --fail-with-body -F 'file=@sample.pdf;type=application/pdf' \
  http://127.0.0.1:8000/api/v1/documents
```

The response contains `document_id`, `filename`, `size_bytes`, `page_count`, `created_at`, `status`, `warning_count`, and `pages`. Each page preserves its `document_id`, one-based `page_number`, Unicode `text`, and a nullable `warning`:

```json
{
  "document_id": "16ac7840-38ea-4cf2-8b9c-e9171b9c32b7",
  "filename": "sample.pdf",
  "size_bytes": 1024,
  "page_count": 1,
  "created_at": "2026-11-17T06:00:00Z",
  "status": "ready",
  "warning_count": 0,
  "pages": [
    {
      "document_id": "16ac7840-38ea-4cf2-8b9c-e9171b9c32b7",
      "page_number": 1,
      "text": "English evidence សេចក្តីយោងខ្មែរ",
      "warning": null
    }
  ]
}
```

This is an illustrative response; byte sizes and IDs depend on the upload. English and Khmer text layers are extracted without translation or Unicode normalization. Blank, whitespace-only, and image-only pages receive `no_extractable_text`. A page whose text cannot be decoded receives `text_extraction_failed`, while other readable pages retain their text and original page numbers. These warnings identify extraction-limited pages, not proof that a page contains no information. OCR is not available, and PDF font encodings and reading order can affect extraction quality.

The default file limit is 10 MiB. Set `SASTRA_MAX_PDF_BYTES` to a positive integer before starting the API to override it. Oversized files return `413`, wrong media types return `415`, and invalid, empty, or encrypted PDFs return `422` when storage is configured. A successful upload commits the document metadata and all page text/warnings in one transaction. If storage fails, the request fails without keeping a partial document. The document UUID remains stable across API restarts; re-uploading a PDF creates a separate document with a new UUID. `status` is `ready` when every page has text and `extraction_limited` when any page has a warning. `warning_count` counts pages with warnings. Treat extracted content as untrusted source data.

### List stored documents

```sh
curl --fail-with-body 'http://127.0.0.1:8000/api/v1/documents?limit=20&offset=0'
```

The response is a JSON array, empty when there are no documents. Each item contains the upload's metadata fields above, without `pages`, raw page text, or storage paths. Results sort by creation time descending, then document UUID descending for ties. `limit` defaults to 20 and accepts 1–100; `offset` defaults to 0 and must be nonnegative. Offsets can shift when new uploads arrive. Upload and listing remain available at the early `/api/documents` alias; the read and search endpoints below are v1 only.

### Reopen a document or page

```sh
curl --fail-with-body http://127.0.0.1:8000/api/v1/documents/<document_id>
curl --fail-with-body http://127.0.0.1:8000/api/v1/documents/<document_id>/pages/1
```

The document endpoint returns the same shape as an upload response: metadata and every page in order. The page endpoint returns one page's `document_id`, `page_number`, `text` and `warning`. Unknown documents or pages return `404`; malformed UUIDs and page numbers below 1 return `422`.

### Keyword search

```sh
curl --fail-with-body --get --data-urlencode 'q=ទន្លេមេគង្គ fisheries' \
  'http://127.0.0.1:8000/api/v1/search?limit=10'
```

Each upload's pages are split into overlapping passages (chunks) that never cross a page boundary. Search ranks chunks with BM25: English and other spaced scripts match whole case-folded words, and Khmer, which has no spaces between words, matches overlapping character pairs, so Khmer, English and mixed queries need no language setting. Each result has `document_id`, `filename`, `page_number`, `chunk_index`, `char_start`/`char_end` (a range in that page's `text`), the passage `text` and its `score`. `q` must contain 1–500 characters with at least one letter or digit; `limit` accepts 1–50 (default 10). This is a keyword baseline: it does not understand synonyms or translate between languages, and it scores every matching chunk, so it suits small research corpora.

Documents uploaded before the chunk migration, or indexed with older chunking rules, are found only after rebuilding the index from stored pages:

```sh
uv run --env-file .env --locked python -m app.indexing
```

### Ask a question

```sh
curl --fail-with-body -H 'Content-Type: application/json' \
  -d '{"question": "What does rice farming depend on?", "passages": 5}' \
  http://127.0.0.1:8000/api/v1/answers
```

The API searches for `passages` (1–10, default 5) chunks, then answers only from them. `status` is `answered` with `answer` and `citations`, or `insufficient_evidence` with a null `answer` and no citations when the passages do not support an answer. Each citation's `quote` equals the cited page's `text[char_start:char_end]`, so clients can open and highlight it with the page endpoint. `generator` names the adapter that produced the answer.

Two generators are available:

- `extractive` (default) needs no model, GPU or network. It quotes up to three retrieved sentences that together contain at least 60% of the question's terms (common English question words and the Khmer `តើ … ទេ` frame are ignored). It cannot paraphrase, translate or reason across sentences.
- `openai_compatible` calls the `/chat/completions` endpoint of vLLM or another OpenAI-compatible server. Retrieved passages are sent as clearly delimited, untrusted sources, and the model must cite them as `[n]`. Citations to sources it was not given are removed, and an answer with no valid citation becomes `insufficient_evidence`. Generator failures return a static `503`.

```sh
SASTRA_ANSWER_GENERATOR=openai_compatible
SASTRA_LLM_BASE_URL=http://127.0.0.1:8001/v1   # e.g. `vllm serve <model> --port 8001`
SASTRA_LLM_MODEL=<served model name>
SASTRA_LLM_API_KEY=<optional; keep it out of Git>
SASTRA_LLM_TIMEOUT_SECONDS=60
```

Model answers are only as reliable as the model: validate citation correctness and unsupported claims with the [evaluation workflow](docs/evaluation.md) before relying on them.

### Start the frontend

Keep the projects beside each other:

```text
Year5/
  Sastra/           # This repository; API code is in backend/
  Sastra-front/     # Independent React/TypeScript repository
```

In a second terminal, from the Sastra repository root:

```sh
cd ../Sastra-front
npm ci
npm run dev -- --port 5173 --strictPort
```

Open `http://127.0.0.1:5173` for the initial Sastra page. The frontend is a static foundation and does not call the API yet. Stop either server with Ctrl+C.

## Checks

From `backend/`:

```sh
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
```

The default pytest run skips PostgreSQL integration tests unless `SASTRA_TEST_DATABASE_URL` is set. To run the full suite against a dedicated database, create it once in the local Compose service, then run:

```sh
docker compose exec db createdb -U sastra sastra_test
SASTRA_TEST_DATABASE_URL='postgresql+psycopg://sastra:sastra_local_only@127.0.0.1:5432/sastra_test' \
  uv run --locked pytest
```

Use your configured local password if it differs from `.env.example`. The test database name must end in `_test`. Integration tests apply the actual migrations in a unique schema per test and remove only that schema afterward. They verify migration upgrade/downgrade, schema/model agreement, Unicode page persistence across API restarts, pagination, transaction rollback, and safe storage failures. No private PDFs are used. CI supplies a PostgreSQL service and runs these tests without skipping them.

Check database migrations against the development database:

```sh
uv run --env-file .env --locked alembic upgrade head
uv run --env-file .env --locked alembic check
```

For schema changes, add a reviewed migration and keep `app/tables.py` in agreement; do not call `create_all()` from the application. `alembic downgrade base` removes the document tables and their data, so reserve it for disposable databases.

From the sibling `Sastra-front/` project:

```sh
npm run typecheck
npm run build
```

The build runs TypeScript checks and writes production assets to `Sastra-front/dist/`. After building, `npm run preview` serves them locally. Frontend verification currently covers types and bundling; browser interaction tests will accompany interactive features.

From the repository root, `uv run --locked --project backend python scripts/validate_repository.py` checks the repository scaffold. This repository's GitHub Actions runs scaffold validation, migrations, backend unit/PostgreSQL integration tests and Ruff on pull requests and pushes to main. The separate frontend repository has its own workflow for type/build checks. A checkout of this repository alone does not include the frontend.

Commit `backend/uv.lock` when changing API dependencies, and the frontend's `package-lock.json` in its own repository when changing web dependencies. Use `uv add <package>` in `backend/` and `npm install <package>` in `Sastra-front/`; use the locked install commands above for reproducible setup. The Python application is run directly from `backend/` and is not packaged for distribution.

This repository is private. Do not commit private PDFs, API keys, model weights, or personally identifiable research data.
