# Retrieval comparison: examples

Recall@5, n = 4 question-language pairs (refusals excluded), 4 distinct gold sets

| config | all | per gold set | zh | en | de | synthetic |
|---|---|---|---|---|---|---|
| bm25 + original | 0.000 | 0.000 | 0.000 | – | – | 0.000 |
| bm25 + plain | 0.250 | 0.250 | 0.250 | – | – | 0.250 |
| bm25 + glossary | 0.500 | 0.500 | 0.500 | – | – | 0.500 |
| bge_m3 + original | 0.250 | 0.250 | 0.250 | – | – | 0.250 |
| rrf + plain | 0.250 | 0.250 | 0.250 | – | – | 0.250 |
| rrf + glossary | 0.500 | 0.500 | 0.500 | – | – | 0.500 |

## McNemar tests (exact, two-sided; comparisons fixed in advance)

| A | B | question | lang | A | B | A-only | B-only | p |
|---|---|---|---|---|---|---|---|---|
| bm25+original | bm25+plain | does translating the question help BM25? | all | 0.000 | 0.250 | 0 | 1 | 1.0000 |
| bm25+original | bm25+plain |  | zh | 0.000 | 0.250 | 0 | 1 | 1.0000 |
| bm25+plain | bm25+glossary | does the glossary help the translation? | all | 0.250 | 0.500 | 0 | 1 | 1.0000 |
| bm25+plain | bm25+glossary |  | zh | 0.250 | 0.500 | 0 | 1 | 1.0000 |
| bm25+glossary | bge_m3+original | translate-then-BM25 vs multilingual dense | all | 0.500 | 0.250 | 1 | 0 | 1.0000 |
| bm25+glossary | bge_m3+original |  | zh | 0.500 | 0.250 | 1 | 0 | 1.0000 |
| bge_m3+original | rrf+glossary | does fusion beat the best single retriever? | all | 0.250 | 0.500 | 0 | 1 | 1.0000 |
| bge_m3+original | rrf+glossary |  | zh | 0.250 | 0.500 | 0 | 1 | 1.0000 |
