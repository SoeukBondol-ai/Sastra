# Evaluation

`backend/app/evaluation.py` scores retrieval and answers on a fixed question set, so changes to chunking, ranking, dense retrieval or generators can be compared on the same questions.

## Metrics

- **Recall@5**: share of a question's relevant pages found in the top five distinct pages. Several chunks from one page count once.
- **MRR**: mean reciprocal rank of the first relevant page (0 when none is retrieved in the top ten).
- **Search latency** p50/p95 in milliseconds (nearest-rank).
- **Answered when answerable**: share of answerable questions that received an answer.
- **Citation page precision**: share of citations in those answers that point to a labeled relevant page.
- **Refused when unanswerable**: share of unanswerable questions answered with `insufficient_evidence`.
- **Answer latency** p50/p95, including model calls for `openai_compatible`.

Retrieval metrics use answerable questions only and are also reported per `language` label. Citation precision checks the page, not whether the quoted sentence fully supports the answer; judge answer quality and unsupported claims manually.

## Question format

One JSON object per line:

```json
{"id": "km-01", "language": "km", "question": "តើស្រូវ ត្រូវការ ទឹកភ្លៀង ដែរឬទេ?", "relevant": [{"filename": "agriculture.pdf", "page_number": 3}], "answerable": true}
```

`answerable: false` questions have no `relevant` pages. IDs must be unique. Relevant pages are matched by filename and page number, so filenames must be unique within the evaluated corpus.

## Running

From `backend/`, the synthetic smoke set needs no database:

```sh
uv run --locked python -m app.evaluation \
  --corpus evaluation/synthetic/corpus.json \
  --questions evaluation/synthetic/questions.jsonl \
  --output /tmp/sastra-report.json
```

To evaluate documents uploaded to the configured database, omit `--corpus` and run with `--env-file .env`. Set `SASTRA_ANSWER_GENERATOR` and the `SASTRA_LLM_*` variables to evaluate a vLLM-served model instead of the extractive baseline.

## Limits of the synthetic set

`backend/evaluation/synthetic/` has 5 short documents and 14 questions (English, Khmer, mixed; 3 unanswerable). It was written alongside the baseline and used to tune it, so its perfect scores show that the pipeline works, not that Sastra is accurate. Its Khmer has not been reviewed by a native speaker. The research benchmark (roadmap week 5) still needs a manually verified question set over an authorized corpus, labeled by people who did not tune the system.

Keyword-baseline results on the synthetic set with the extractive generator: Recall@5 1.0, MRR 1.0, answered 1.0, citation page precision 1.0, refused 1.0. Before the per-word coverage change, the same set exposed a wrongly answered mixed-language question and loosely related extra citations (precision 0.8, refusal 0.67).
