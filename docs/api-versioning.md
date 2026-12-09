# API versioning

The canonical business API uses the major-version prefix `/api/v1`. The OpenAPI contract at `/openapi.json` identifies v1 as `1.0.0`; interactive documentation stays at `/docs`. This API contract version is separate from the Python application package version.

Current v1 endpoints:

- `GET /api/v1/documents?limit=20&offset=0`: stored metadata, without page text or private paths.
- `POST /api/v1/documents`: validate, extract, and persist a PDF; return metadata and extracted pages.
- `GET /api/v1/documents/{document_id}`: stored metadata and all pages.
- `GET /api/v1/documents/{document_id}/pages/{page_number}`: one stored page.
- `GET /api/v1/search?q=...&limit=10`: BM25 keyword search over page chunks, with page references and character ranges.
- `POST /api/v1/answers`: answer a question only from retrieved passages, with page citations, or report `insufficient_evidence`.

Operational liveness remains `GET /health` and does not require a database connection.

`app/api/v1/router.py` collects v1 routes. Shared extraction and storage services remain independent of the URL version. Future breaking request/response changes should introduce an explicit new major-version router and tests; additive compatible fields can remain in v1.

The early `/api/documents` GET and POST URLs (listing and upload only) remain compatibility aliases to the same handlers and database. They are hidden from OpenAPI so new clients use v1. No removal date is scheduled; removing aliases requires a documented migration/release decision and client checks. Existing document IDs and database schema are unchanged by URL versioning.

The separate Sastra-front client uses a configurable `VITE_API_BASE_URL`, defaulting to `http://127.0.0.1:8000/api/v1`. It appends `/documents`; do not configure a URL already ending in `/documents`.

For direct browser development, `SASTRA_CORS_ORIGINS` accepts comma-separated HTTP(S) origins without paths or trailing slashes. Defaults are `http://127.0.0.1:5173,http://localhost:5173`. Set an empty value to disable cross-origin browser access. Wildcards and URLs containing credentials are rejected. CORS allows GET/POST and Content-Type without credentialed browser requests. It does not implement authentication or document access control.
