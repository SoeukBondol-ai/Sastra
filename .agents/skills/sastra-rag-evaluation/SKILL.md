---
name: sastra-rag-evaluation
description: Run reproducible bilingual retrieval, citation and inference evaluations for Sastra.
---

# Sastra RAG evaluation

Use when testing retrieval or answer grounding in Khmer and English.
1. Verify the evaluation dataset is authorized, versioned and free of secrets.
2. Use the same questions and document corpus across compared configurations.
3. Compare keyword, dense and hybrid retrieval using Recall@5 and MRR.
4. Check whether each cited answer claim is supported by original text and page.
5. Report Khmer and English results separately, with sample sizes and confidence caveats.
6. When inference is available, measure p50/p95 latency and throughput at controlled concurrency.
7. Save reproducible experiment metadata. Never invent results or claim a model is better without evidence.
