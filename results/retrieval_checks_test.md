# Retrieval checks (test split, program filter `msc_cl`)

237 question-language pairs (refusals excluded). Exploratory: added after the test results were known.

## Recall@k

| config | @5 | @8 | @10 | @20 |
|---|---|---|---|---|
| bge_m3 | 0.667 | 0.768 | 0.793 | 0.886 |
| bge_m3 + translation | 0.726 | 0.789 | 0.823 | 0.890 |
| bge_m3 multi-query (RRF) | 0.726 | 0.802 | 0.823 | 0.882 |
| rerank (v0.1 best) | 0.717 | 0.823 | 0.848 | 0.886 |
| rerank, union candidates | 0.713 | 0.827 | 0.848 | 0.903 |
| rerank by translation | 0.789 | 0.852 | 0.865 | 0.886 |
| rerank by translation, union | 0.776 | 0.852 | 0.869 | 0.903 |
| rerank by translation + tier cap | 0.802 | 0.840 | 0.857 | 0.886 |

## By group (Recall@5 / @10)

| group | n | bge_m3 | bge_m3 + translation | bge_m3 multi-query (RRF) | rerank (v0.1 best) | rerank, union candidates | rerank by translation | rerank by translation, union | rerank by translation + tier cap |
|---|---|---|---|---|---|---|---|---|---|
| de | 79 | 0.658 / 0.772 | 0.658 / 0.772 | 0.658 / 0.772 | 0.734 / 0.835 | 0.734 / 0.835 | 0.734 / 0.835 | 0.734 / 0.835 | 0.759 / 0.823 |
| en | 79 | 0.684 / 0.772 | 0.759 / 0.848 | 0.747 / 0.835 | 0.646 / 0.823 | 0.646 / 0.823 | 0.810 / 0.873 | 0.810 / 0.911 | 0.823 / 0.873 |
| zh | 79 | 0.658 / 0.835 | 0.759 / 0.848 | 0.772 / 0.861 | 0.772 / 0.886 | 0.759 / 0.886 | 0.823 / 0.886 | 0.785 / 0.861 | 0.823 / 0.873 |
| synthetic | 174 | 0.736 / 0.856 | 0.799 / 0.868 | 0.816 / 0.874 | 0.793 / 0.902 | 0.793 / 0.902 | 0.839 / 0.902 | 0.833 / 0.891 | 0.845 / 0.879 |
| whatsapp_group | 63 | 0.476 / 0.619 | 0.524 / 0.698 | 0.476 / 0.683 | 0.508 / 0.698 | 0.492 / 0.698 | 0.651 / 0.762 | 0.619 / 0.810 | 0.683 / 0.794 |
| multi_step | 63 | 0.413 / 0.635 | 0.524 / 0.683 | 0.524 / 0.698 | 0.413 / 0.667 | 0.397 / 0.635 | 0.556 / 0.698 | 0.508 / 0.683 | 0.540 / 0.667 |
| single | 123 | 0.756 / 0.829 | 0.780 / 0.854 | 0.780 / 0.846 | 0.797 / 0.878 | 0.797 / 0.894 | 0.837 / 0.894 | 0.846 / 0.911 | 0.854 / 0.894 |
| source_conflict | 18 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| version | 33 | 0.636 / 0.848 | 0.758 / 0.879 | 0.758 / 0.879 | 0.848 / 1.000 | 0.848 / 1.000 | 0.939 / 1.000 | 0.909 / 1.000 | 1.000 / 1.000 |

## Share of the top 5 that is not binding regulation (exam-office page, student guide)

| config | lower-tier share of top-5 slots | ranked first |
|---|---|---|
| bge_m3 | 0.476 | 0.506 |
| bge_m3 + translation | 0.317 | 0.287 |
| bge_m3 multi-query (RRF) | 0.381 | 0.380 |
| rerank (v0.1 best) | 0.424 | 0.392 |
| rerank, union candidates | 0.420 | 0.392 |
| rerank by translation | 0.213 | 0.169 |
| rerank by translation, union | 0.193 | 0.169 |
| rerank by translation + tier cap | 0.116 | 0.169 |

## Exact McNemar at k = 5 against the v0.1 best (per language)

| config | lang | v0.1 | config | v0.1-only | config-only | p |
|---|---|---|---|---|---|---|
| bge_m3 | zh | 0.772 | 0.658 | 12 | 3 | 0.035 |
| bge_m3 | en | 0.646 | 0.684 | 3 | 6 | 0.508 |
| bge_m3 | de | 0.734 | 0.658 | 9 | 3 | 0.146 |
| bge_m3 + translation | zh | 0.772 | 0.759 | 6 | 5 | 1.000 |
| bge_m3 + translation | en | 0.646 | 0.759 | 1 | 10 | 0.012 |
| bge_m3 + translation | de | 0.734 | 0.658 | 9 | 3 | 0.146 |
| bge_m3 multi-query (RRF) | zh | 0.772 | 0.772 | 6 | 6 | 1.000 |
| bge_m3 multi-query (RRF) | en | 0.646 | 0.747 | 1 | 9 | 0.021 |
| bge_m3 multi-query (RRF) | de | 0.734 | 0.658 | 9 | 3 | 0.146 |
| rerank, union candidates | zh | 0.772 | 0.759 | 1 | 0 | 1.000 |
| rerank, union candidates | en | 0.646 | 0.646 | 0 | 0 | 1.000 |
| rerank, union candidates | de | 0.734 | 0.734 | 0 | 0 | 1.000 |
| rerank by translation | zh | 0.772 | 0.823 | 4 | 8 | 0.388 |
| rerank by translation | en | 0.646 | 0.810 | 0 | 13 | 0.000 |
| rerank by translation | de | 0.734 | 0.734 | 0 | 0 | 1.000 |
| rerank by translation, union | zh | 0.772 | 0.785 | 6 | 7 | 1.000 |
| rerank by translation, union | en | 0.646 | 0.810 | 0 | 13 | 0.000 |
| rerank by translation, union | de | 0.734 | 0.734 | 0 | 0 | 1.000 |
| rerank by translation + tier cap | zh | 0.772 | 0.823 | 4 | 8 | 0.388 |
| rerank by translation + tier cap | en | 0.646 | 0.823 | 0 | 14 | 0.000 |
| rerank by translation + tier cap | de | 0.734 | 0.759 | 1 | 3 | 0.625 |
