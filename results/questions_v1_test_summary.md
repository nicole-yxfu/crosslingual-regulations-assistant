# Retrieval comparison: questions_v1_test

Recall@5, n = 237 question-language pairs (refusals excluded), 52 distinct gold sets

| config | all | per gold set | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|---|
| bm25 + original | 0.139 | 0.127 | 0.114 | 0.063 | 0.241 | 0.126 | 0.175 |
| bm25 + plain | 0.219 | 0.195 | 0.253 | 0.165 | 0.241 | 0.241 | 0.159 |
| bm25 + glossary | 0.257 | 0.238 | 0.329 | 0.203 | 0.241 | 0.282 | 0.190 |
| bge_m3 + original | 0.578 | 0.567 | 0.582 | 0.595 | 0.557 | 0.638 | 0.413 |
| rrf + plain | 0.333 | 0.323 | 0.342 | 0.342 | 0.316 | 0.362 | 0.254 |
| rrf + glossary | 0.388 | 0.378 | 0.506 | 0.342 | 0.316 | 0.443 | 0.238 |
| rerank + original | 0.612 | 0.602 | 0.671 | 0.595 | 0.570 | 0.678 | 0.429 |

The whatsapp_group column is computed from questions that are kept out of this repository (data/local/); only these aggregate numbers are published.

## McNemar tests (exact, two-sided; comparisons fixed in advance)

| A | B | question | lang | A | B | A-only | B-only | p |
|---|---|---|---|---|---|---|---|---|
| bm25+original | bm25+plain | does translating the question help BM25? | all | 0.139 | 0.219 | 5 | 24 | 0.0005 |
| bm25+original | bm25+plain |  | zh | 0.114 | 0.253 | 3 | 14 | 0.0127 |
| bm25+original | bm25+plain |  | en | 0.063 | 0.165 | 2 | 10 | 0.0386 |
| bm25+original | bm25+plain |  | de | 0.241 | 0.241 | 0 | 0 | 1.0000 |
| bm25+plain | bm25+glossary | does the glossary help the translation? | all | 0.219 | 0.257 | 9 | 18 | 0.1221 |
| bm25+plain | bm25+glossary |  | zh | 0.253 | 0.329 | 5 | 11 | 0.2101 |
| bm25+plain | bm25+glossary |  | en | 0.165 | 0.203 | 4 | 7 | 0.5488 |
| bm25+plain | bm25+glossary |  | de | 0.241 | 0.241 | 0 | 0 | 1.0000 |
| bm25+glossary | bge_m3+original | translate-then-BM25 vs multilingual dense | all | 0.257 | 0.578 | 12 | 88 | 0.0000 |
| bm25+glossary | bge_m3+original |  | zh | 0.329 | 0.582 | 7 | 27 | 0.0008 |
| bm25+glossary | bge_m3+original |  | en | 0.203 | 0.595 | 2 | 33 | 0.0000 |
| bm25+glossary | bge_m3+original |  | de | 0.241 | 0.557 | 3 | 28 | 0.0000 |
| bge_m3+original | rrf+glossary | does fusion beat the best single retriever? | all | 0.578 | 0.388 | 63 | 18 | 0.0000 |
| bge_m3+original | rrf+glossary |  | zh | 0.582 | 0.506 | 15 | 9 | 0.3075 |
| bge_m3+original | rrf+glossary |  | en | 0.595 | 0.342 | 25 | 5 | 0.0003 |
| bge_m3+original | rrf+glossary |  | de | 0.557 | 0.316 | 23 | 4 | 0.0003 |
| bge_m3+original | rerank+original | does reranking BGE-M3's top 20 help? | all | 0.578 | 0.612 | 17 | 25 | 0.2800 |
| bge_m3+original | rerank+original |  | zh | 0.582 | 0.671 | 4 | 11 | 0.1185 |
| bge_m3+original | rerank+original |  | en | 0.595 | 0.595 | 6 | 6 | 1.0000 |
| bge_m3+original | rerank+original |  | de | 0.557 | 0.570 | 7 | 8 | 1.0000 |
