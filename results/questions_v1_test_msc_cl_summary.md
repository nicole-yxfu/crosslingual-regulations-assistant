# Retrieval comparison: questions_v1_test_msc_cl

Recall@5, n = 237 question-language pairs (refusals excluded), 52 distinct gold sets

| config | all | per gold set | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|---|
| bm25 + original | 0.156 | 0.147 | 0.127 | 0.063 | 0.278 | 0.144 | 0.190 |
| bm25 + plain | 0.316 | 0.292 | 0.354 | 0.316 | 0.278 | 0.345 | 0.238 |
| bm25 + glossary | 0.363 | 0.336 | 0.481 | 0.329 | 0.278 | 0.397 | 0.270 |
| bge_m3 + original | 0.667 | 0.647 | 0.658 | 0.684 | 0.658 | 0.736 | 0.476 |
| rrf + plain | 0.540 | 0.528 | 0.544 | 0.570 | 0.506 | 0.598 | 0.381 |
| rrf + glossary | 0.574 | 0.560 | 0.633 | 0.582 | 0.506 | 0.655 | 0.349 |
| rerank + original | 0.717 | 0.707 | 0.772 | 0.646 | 0.734 | 0.793 | 0.508 |

The whatsapp_group column is computed from questions that are kept out of this repository (data/local/); only these aggregate numbers are published.

## McNemar tests (exact, two-sided; comparisons fixed in advance)

| A | B | question | lang | A | B | A-only | B-only | p |
|---|---|---|---|---|---|---|---|---|
| bm25+original | bm25+plain | does translating the question help BM25? | all | 0.156 | 0.316 | 4 | 42 | 0.0000 |
| bm25+original | bm25+plain |  | zh | 0.127 | 0.354 | 3 | 21 | 0.0003 |
| bm25+original | bm25+plain |  | en | 0.063 | 0.316 | 1 | 21 | 0.0000 |
| bm25+original | bm25+plain |  | de | 0.278 | 0.278 | 0 | 0 | 1.0000 |
| bm25+plain | bm25+glossary | does the glossary help the translation? | all | 0.316 | 0.363 | 7 | 18 | 0.0433 |
| bm25+plain | bm25+glossary |  | zh | 0.354 | 0.481 | 3 | 13 | 0.0213 |
| bm25+plain | bm25+glossary |  | en | 0.316 | 0.329 | 4 | 5 | 1.0000 |
| bm25+plain | bm25+glossary |  | de | 0.278 | 0.278 | 0 | 0 | 1.0000 |
| bm25+glossary | bge_m3+original | translate-then-BM25 vs multilingual dense | all | 0.363 | 0.667 | 16 | 88 | 0.0000 |
| bm25+glossary | bge_m3+original |  | zh | 0.481 | 0.658 | 9 | 23 | 0.0201 |
| bm25+glossary | bge_m3+original |  | en | 0.329 | 0.684 | 4 | 32 | 0.0000 |
| bm25+glossary | bge_m3+original |  | de | 0.278 | 0.658 | 3 | 33 | 0.0000 |
| bge_m3+original | rrf+glossary | does fusion beat the best single retriever? | all | 0.667 | 0.574 | 44 | 22 | 0.0092 |
| bge_m3+original | rrf+glossary |  | zh | 0.658 | 0.633 | 14 | 12 | 0.8450 |
| bge_m3+original | rrf+glossary |  | en | 0.684 | 0.582 | 13 | 5 | 0.0963 |
| bge_m3+original | rrf+glossary |  | de | 0.658 | 0.506 | 17 | 5 | 0.0169 |
| bge_m3+original | rerank+original | does reranking BGE-M3's top 20 help? | all | 0.667 | 0.717 | 12 | 24 | 0.0652 |
| bge_m3+original | rerank+original |  | zh | 0.658 | 0.772 | 3 | 12 | 0.0352 |
| bge_m3+original | rerank+original |  | en | 0.684 | 0.646 | 6 | 3 | 0.5078 |
| bge_m3+original | rerank+original |  | de | 0.658 | 0.734 | 3 | 9 | 0.1460 |

## Open corpus vs program filter `msc_cl` (added after the first test run)

| A | B | question | lang | A | B | A-only | B-only | p |
|---|---|---|---|---|---|---|---|---|
| bm25+original open | filtered |  | all | 0.139 | 0.156 | 0 | 4 | 0.1250 |
| bm25+original open | filtered |  | zh | 0.114 | 0.127 | 0 | 1 | 1.0000 |
| bm25+original open | filtered |  | en | 0.063 | 0.063 | 0 | 0 | 1.0000 |
| bm25+original open | filtered |  | de | 0.241 | 0.278 | 0 | 3 | 0.2500 |
| bm25+plain open | filtered |  | all | 0.219 | 0.316 | 0 | 23 | 0.0000 |
| bm25+plain open | filtered |  | zh | 0.253 | 0.354 | 0 | 8 | 0.0078 |
| bm25+plain open | filtered |  | en | 0.165 | 0.316 | 0 | 12 | 0.0005 |
| bm25+plain open | filtered |  | de | 0.241 | 0.278 | 0 | 3 | 0.2500 |
| bm25+glossary open | filtered |  | all | 0.257 | 0.363 | 0 | 25 | 0.0000 |
| bm25+glossary open | filtered |  | zh | 0.329 | 0.481 | 0 | 12 | 0.0005 |
| bm25+glossary open | filtered |  | en | 0.203 | 0.329 | 0 | 10 | 0.0020 |
| bm25+glossary open | filtered |  | de | 0.241 | 0.278 | 0 | 3 | 0.2500 |
| bge_m3+original open | filtered |  | all | 0.578 | 0.667 | 0 | 21 | 0.0000 |
| bge_m3+original open | filtered |  | zh | 0.582 | 0.658 | 0 | 6 | 0.0312 |
| bge_m3+original open | filtered |  | en | 0.595 | 0.684 | 0 | 7 | 0.0156 |
| bge_m3+original open | filtered |  | de | 0.557 | 0.658 | 0 | 8 | 0.0078 |
| rrf+plain open | filtered |  | all | 0.333 | 0.540 | 0 | 49 | 0.0000 |
| rrf+plain open | filtered |  | zh | 0.342 | 0.544 | 0 | 16 | 0.0000 |
| rrf+plain open | filtered |  | en | 0.342 | 0.570 | 0 | 18 | 0.0000 |
| rrf+plain open | filtered |  | de | 0.316 | 0.506 | 0 | 15 | 0.0001 |
| rrf+glossary open | filtered |  | all | 0.388 | 0.574 | 1 | 45 | 0.0000 |
| rrf+glossary open | filtered |  | zh | 0.506 | 0.633 | 1 | 11 | 0.0063 |
| rrf+glossary open | filtered |  | en | 0.342 | 0.582 | 0 | 19 | 0.0000 |
| rrf+glossary open | filtered |  | de | 0.316 | 0.506 | 0 | 15 | 0.0001 |
| rerank+original open | filtered |  | all | 0.612 | 0.717 | 1 | 26 | 0.0000 |
| rerank+original open | filtered |  | zh | 0.671 | 0.772 | 0 | 8 | 0.0078 |
| rerank+original open | filtered |  | en | 0.595 | 0.646 | 0 | 4 | 0.1250 |
| rerank+original open | filtered |  | de | 0.570 | 0.734 | 1 | 14 | 0.0010 |
