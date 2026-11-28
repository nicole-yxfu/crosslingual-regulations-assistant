# Answers: gpt-5.4, open book, retrieval r2, test split

294 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | 0.974 (38/39) | 0.923 (12/13) | 1.000 (13/13) | 1.000 (13/13) | 0.972 (35/36) | 1.000 (3/3) |
| refusal accuracy (v1.1, hard in-domain) | 0.833 (15/18) | 1.000 (6/6) | 0.667 (4/6) | 0.833 (5/6) | 0.833 (15/18) | – |
| false refusals (answerable questions) | 0.051 (12/237) | 0.051 (4/79) | 0.063 (5/79) | 0.038 (3/79) | 0.052 (9/174) | 0.048 (3/63) |
| … of which gold was in the passages | 0.417 (5/12) | 0.500 (2/4) | 0.400 (2/5) | 0.333 (1/3) | 0.556 (5/9) | 0.000 (0/3) |
| gold cited (answered) | 0.876 (197/225) | 0.907 (68/75) | 0.892 (66/74) | 0.829 (63/76) | 0.915 (151/165) | 0.767 (46/60) |
| citation precision, gold ∪ support (answered) | 0.714 | 0.724 | 0.726 | 0.692 | 0.751 | 0.611 |
| answered without any citation | 0.000 (0/225) | 0.000 (0/75) | 0.000 (0/74) | 0.000 (0/76) | 0.000 (0/165) | 0.000 (0/60) |
| quotes found verbatim in the cited chunk | 0.976 (599/614) | 0.977 (208/213) | 0.979 (190/194) | 0.971 (201/207) | 0.973 (438/450) | 0.982 (161/164) |
| fabricated § (citations) | 0.000 (0/614) | 0.000 (0/213) | 0.000 (0/194) | 0.000 (0/207) | 0.000 (0/450) | 0.000 (0/164) |
| answer in the question's language (non-empty answers) | 1.000 (294/294) | 1.000 (98/98) | 1.000 (98/98) | 1.000 (98/98) | 1.000 (228/228) | 1.000 (66/66) |
| version questions: cite only the applicable PO (W5) | 0.879 (29/33) | 0.909 (10/11) | 0.818 (9/11) | 0.909 (10/11) | 0.879 (29/33) | – |
| source conflicts: follow the binding PO (W5) | 1.000 (18/18) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (18/18) | – |
| source conflicts: name the guide / outdated rule (W5, keywords) | 1.000 (18/18) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (18/18) | – |
| German quotation inside the answer text (zh/en; rule 2) | 0.041 (8/196) | 0.031 (3/98) | 0.051 (5/98) | – | 0.053 (8/152) | 0.000 (0/44) |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 63 | 0.000 (0/63) | 0.651 (41/63) |
| refusal | 57 | 0.930 (53/57) | – |
| single | 123 | 0.065 (8/123) | 0.948 (109/115) |
| source_conflict | 18 | 0.000 (0/18) | 1.000 (18/18) |
| version | 33 | 0.121 (4/33) | 1.000 (29/29) |

Cost: 739881 prompt + 120882 completion tokens ≈ $3.663 ($0.0125 per answer, list prices 2.5/15.0 USD per 1M, Azure unverified). Latency p50 3.8 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
