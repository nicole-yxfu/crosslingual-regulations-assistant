# Retrieval checks (dev split, program filter `msc_cl`)

33 question-language pairs (refusals excluded). Exploratory: added after the test results were known.

## Recall@k

| config | @5 | @8 | @10 | @20 |
|---|---|---|---|---|
| bge_m3 | 0.485 | 0.545 | 0.606 | 0.636 |
| bge_m3 + translation | 0.606 | 0.606 | 0.636 | 0.727 |
| bge_m3 multi-query (RRF) | 0.545 | 0.606 | 0.636 | 0.697 |
| rerank (v0.1 best) | 0.515 | 0.576 | 0.636 | 0.636 |
| rerank, union candidates | 0.515 | 0.545 | 0.636 | 0.697 |
| rerank by translation | 0.515 | 0.606 | 0.636 | 0.636 |
| rerank by translation, union | 0.576 | 0.636 | 0.697 | 0.727 |
| rerank by translation + tier cap | 0.545 | 0.606 | 0.636 | 0.636 |

## By group (Recall@5 / @10)

| group | n | bge_m3 | bge_m3 + translation | bge_m3 multi-query (RRF) | rerank (v0.1 best) | rerank, union candidates | rerank by translation | rerank by translation, union | rerank by translation + tier cap |
|---|---|---|---|---|---|---|---|---|---|
| de | 11 | 0.545 / 0.636 | 0.545 / 0.636 | 0.545 / 0.636 | 0.455 / 0.636 | 0.455 / 0.636 | 0.455 / 0.636 | 0.455 / 0.636 | 0.545 / 0.636 |
| en | 11 | 0.455 / 0.545 | 0.636 / 0.636 | 0.545 / 0.545 | 0.545 / 0.545 | 0.545 / 0.545 | 0.545 / 0.545 | 0.727 / 0.727 | 0.545 / 0.545 |
| zh | 11 | 0.455 / 0.636 | 0.636 / 0.636 | 0.545 / 0.727 | 0.545 / 0.727 | 0.545 / 0.727 | 0.545 / 0.727 | 0.545 / 0.727 | 0.545 / 0.727 |
| synthetic | 24 | 0.667 / 0.750 | 0.750 / 0.750 | 0.750 / 0.792 | 0.708 / 0.792 | 0.708 / 0.792 | 0.708 / 0.792 | 0.708 / 0.792 | 0.750 / 0.792 |
| whatsapp_group | 9 | 0.000 / 0.222 | 0.222 / 0.333 | 0.000 / 0.222 | 0.000 / 0.222 | 0.000 / 0.222 | 0.000 / 0.222 | 0.222 / 0.444 | 0.000 / 0.222 |
| multi_step | 6 | 0.000 / 0.333 | 0.333 / 0.500 | 0.000 / 0.333 | 0.000 / 0.333 | 0.000 / 0.333 | 0.000 / 0.333 | 0.167 / 0.500 | 0.000 / 0.333 |
| single | 18 | 0.389 / 0.500 | 0.500 / 0.500 | 0.500 / 0.556 | 0.444 / 0.556 | 0.444 / 0.556 | 0.444 / 0.556 | 0.500 / 0.611 | 0.500 / 0.556 |
| version | 9 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |

## Share of the top 5 that is not binding regulation (exam-office page, student guide)

| config | lower-tier share of top-5 slots | ranked first |
|---|---|---|
| bge_m3 | 0.394 | 0.394 |
| bge_m3 + translation | 0.224 | 0.242 |
| bge_m3 multi-query (RRF) | 0.291 | 0.303 |
| rerank (v0.1 best) | 0.388 | 0.303 |
| rerank, union candidates | 0.382 | 0.303 |
| rerank by translation | 0.139 | 0.061 |
| rerank by translation, union | 0.127 | 0.061 |
| rerank by translation + tier cap | 0.091 | 0.061 |

## Exact McNemar at k = 5 against the v0.1 best (per language)

| config | lang | v0.1 | config | v0.1-only | config-only | p |
|---|---|---|---|---|---|---|
| bge_m3 | zh | 0.545 | 0.455 | 1 | 0 | 1.000 |
| bge_m3 | en | 0.545 | 0.455 | 1 | 0 | 1.000 |
| bge_m3 | de | 0.455 | 0.545 | 0 | 1 | 1.000 |
| bge_m3 + translation | zh | 0.545 | 0.636 | 0 | 1 | 1.000 |
| bge_m3 + translation | en | 0.545 | 0.636 | 0 | 1 | 1.000 |
| bge_m3 + translation | de | 0.455 | 0.545 | 0 | 1 | 1.000 |
| bge_m3 multi-query (RRF) | zh | 0.545 | 0.545 | 0 | 0 | 1.000 |
| bge_m3 multi-query (RRF) | en | 0.545 | 0.545 | 0 | 0 | 1.000 |
| bge_m3 multi-query (RRF) | de | 0.455 | 0.545 | 0 | 1 | 1.000 |
| rerank, union candidates | zh | 0.545 | 0.545 | 0 | 0 | 1.000 |
| rerank, union candidates | en | 0.545 | 0.545 | 0 | 0 | 1.000 |
| rerank, union candidates | de | 0.455 | 0.455 | 0 | 0 | 1.000 |
| rerank by translation | zh | 0.545 | 0.545 | 0 | 0 | 1.000 |
| rerank by translation | en | 0.545 | 0.545 | 0 | 0 | 1.000 |
| rerank by translation | de | 0.455 | 0.455 | 0 | 0 | 1.000 |
| rerank by translation, union | zh | 0.545 | 0.545 | 0 | 0 | 1.000 |
| rerank by translation, union | en | 0.545 | 0.727 | 0 | 2 | 0.500 |
| rerank by translation, union | de | 0.455 | 0.455 | 0 | 0 | 1.000 |
| rerank by translation + tier cap | zh | 0.545 | 0.545 | 0 | 0 | 1.000 |
| rerank by translation + tier cap | en | 0.545 | 0.545 | 0 | 0 | 1.000 |
| rerank by translation + tier cap | de | 0.455 | 0.545 | 0 | 1 | 1.000 |
