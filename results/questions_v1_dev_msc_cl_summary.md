# Retrieval comparison: questions_v1_dev_msc_cl

Recall@5, n = 33 question-language pairs (refusals excluded), 10 distinct gold sets

| config | all | per gold set | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|---|
| bm25 + original | 0.121 | 0.133 | 0.182 | 0.000 | 0.182 | 0.167 | 0.000 |
| bm25 + plain | 0.273 | 0.300 | 0.364 | 0.273 | 0.182 | 0.375 | 0.000 |
| bm25 + glossary | 0.303 | 0.333 | 0.364 | 0.364 | 0.182 | 0.417 | 0.000 |
| bge_m3 + original | 0.485 | 0.533 | 0.455 | 0.455 | 0.545 | 0.667 | 0.000 |
| rrf + plain | 0.576 | 0.633 | 0.545 | 0.636 | 0.545 | 0.708 | 0.222 |
| rrf + glossary | 0.576 | 0.633 | 0.545 | 0.636 | 0.545 | 0.708 | 0.222 |
| rerank + original | 0.515 | 0.567 | 0.545 | 0.545 | 0.455 | 0.708 | 0.000 |

The whatsapp_group column is computed from questions that are kept out of this repository (data/local/); only these aggregate numbers are published.

## McNemar tests (exact, two-sided; comparisons fixed in advance)

| A | B | question | lang | A | B | A-only | B-only | p |
|---|---|---|---|---|---|---|---|---|
| bm25+original | bm25+plain | does translating the question help BM25? | all | 0.121 | 0.273 | 1 | 6 | 0.1250 |
| bm25+original | bm25+plain |  | zh | 0.182 | 0.364 | 1 | 3 | 0.6250 |
| bm25+original | bm25+plain |  | en | 0.000 | 0.273 | 0 | 3 | 0.2500 |
| bm25+original | bm25+plain |  | de | 0.182 | 0.182 | 0 | 0 | 1.0000 |
| bm25+plain | bm25+glossary | does the glossary help the translation? | all | 0.273 | 0.303 | 0 | 1 | 1.0000 |
| bm25+plain | bm25+glossary |  | zh | 0.364 | 0.364 | 0 | 0 | 1.0000 |
| bm25+plain | bm25+glossary |  | en | 0.273 | 0.364 | 0 | 1 | 1.0000 |
| bm25+plain | bm25+glossary |  | de | 0.182 | 0.182 | 0 | 0 | 1.0000 |
| bm25+glossary | bge_m3+original | translate-then-BM25 vs multilingual dense | all | 0.303 | 0.485 | 1 | 7 | 0.0703 |
| bm25+glossary | bge_m3+original |  | zh | 0.364 | 0.455 | 1 | 2 | 1.0000 |
| bm25+glossary | bge_m3+original |  | en | 0.364 | 0.455 | 0 | 1 | 1.0000 |
| bm25+glossary | bge_m3+original |  | de | 0.182 | 0.545 | 0 | 4 | 0.1250 |
| bge_m3+original | rrf+glossary | does fusion beat the best single retriever? | all | 0.485 | 0.576 | 1 | 4 | 0.3750 |
| bge_m3+original | rrf+glossary |  | zh | 0.455 | 0.545 | 1 | 2 | 1.0000 |
| bge_m3+original | rrf+glossary |  | en | 0.455 | 0.636 | 0 | 2 | 0.5000 |
| bge_m3+original | rrf+glossary |  | de | 0.545 | 0.545 | 0 | 0 | 1.0000 |
| bge_m3+original | rerank+original | does reranking BGE-M3's top 20 help? | all | 0.485 | 0.515 | 1 | 2 | 1.0000 |
| bge_m3+original | rerank+original |  | zh | 0.455 | 0.545 | 0 | 1 | 1.0000 |
| bge_m3+original | rerank+original |  | en | 0.455 | 0.545 | 0 | 1 | 1.0000 |
| bge_m3+original | rerank+original |  | de | 0.545 | 0.455 | 1 | 0 | 1.0000 |
