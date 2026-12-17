| Setting | Correct | Refusals | Wrong guesses | Avg s |
| --- | --- | --- | --- | --- |
| Plain LLM, no library | 0/20 | 4/5 | 1 | 1.0 |
| RAG, chunk 1000, no gate | 19/20 | 5/5 | 1 | 2.2 |
| RAG, chunk 500, no gate | 19/20 | 5/5 | 1 | 1.6 |
| Chunk 500 + refusal gate | 19/20 | 5/5 | 1 | 1.3 |
| + hybrid search + re-ranker | 18/20 | 5/5 | 1 | 3.7 |
| chunk 500 + gate 0.55 | 19/20 | 5/5 | 1 | 1.8 |
| chunk 500 + gate 0.72 | 19/20 | 5/5 | 1 | 1.3 |
