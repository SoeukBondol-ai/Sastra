# Sastra

Sastra is a proposed bilingual Khmer–English, evidence-first document research workspace for students and researchers.

This repository contains a FastAPI backend with PDF validation and page-wise text extraction, alongside project planning and collaboration tools. The React/TypeScript frontend lives in the separate [Sastra-front repository](https://github.com/SoeukBondol-ai/Sastra-front). Storage, retrieval, authentication, and model serving are not implemented. Sastra will investigate multilingual retrieval, document-grounded answers with verifiable source pages, and inference performance using LLMs and vLLM.

## Local setup

Prerequisites: Python 3.12, [uv](https://docs.astral.sh/uv/getting-started/installation/) (CI uses 0.11.0), and Node.js 24 LTS with npm. Node.js 26 is also supported. No database, GPU, model weights, credentials, or environment variables are required for this foundation.

From the repository root, start the API:

```sh
cd backend
uv sync --locked
uv run --locked uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/health` with a browser or `curl`:

```sh
curl http://127.0.0.1:8000/health
# {"status":"ok"}
```

Interactive API docs are at `http://127.0.0.1:8000/docs`. The health endpoint checks API liveness only; it does not check external services.

### Try a PDF upload

Use `POST /api/documents` in the interactive API docs or run:

```sh
curl --fail-with-body -F 'file=@sample.pdf;type=application/pdf' \
  http://127.0.0.1:8000/api/documents
```

The response contains `document_id`, `filename`, `size_bytes`, `page_count`, and `pages`. Each page preserves its `document_id`, one-based `page_number`, Unicode `text`, and a nullable `warning`:

```json
{
  "document_id": "16ac7840-38ea-4cf2-8b9c-e9171b9c32b7",
  "filename": "sample.pdf",
  "size_bytes": 1024,
  "page_count": 1,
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

The default file limit is 10 MiB. Set `SASTRA_MAX_PDF_BYTES` to a positive integer before starting the API to override it. Oversized files return `413`, wrong media types return `415`, and invalid, empty, or encrypted PDFs return `422`. The endpoint does not retain uploads or extracted text after the response. IDs are generated for each upload; they are not yet persistent document records or retrieval URLs. Re-uploading a PDF generates a new ID. A document listing endpoint will follow with persistence in issue #4. Treat extracted content as untrusted source data.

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

From the sibling `Sastra-front/` project:

```sh
npm run typecheck
npm run build
```

The build runs TypeScript checks and writes production assets to `Sastra-front/dist/`. After building, `npm run preview` serves them locally. Frontend verification currently covers types and bundling; browser interaction tests will accompany interactive features.

From the repository root, `uv run --locked --project backend python scripts/validate_repository.py` checks the repository scaffold. This repository's GitHub Actions runs scaffold validation, backend tests and Ruff on pull requests and pushes to main. The separate frontend repository has its own workflow for type/build checks. A checkout of this repository alone does not include the frontend.

Commit `backend/uv.lock` when changing API dependencies, and the frontend's `package-lock.json` in its own repository when changing web dependencies. Use `uv add <package>` in `backend/` and `npm install <package>` in `Sastra-front/`; use the locked install commands above for reproducible setup. The Python application is run directly from `backend/` and is not packaged for distribution.

See [architecture](docs/architecture.md), [roadmap](docs/roadmap.md), and [contributor instructions](AGENTS.md).

This repository is private. Do not commit private PDFs, API keys, model weights, or personally identifiable research data.
