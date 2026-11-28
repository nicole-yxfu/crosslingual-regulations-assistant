# Answers: gpt-5.4-mini, open book, retrieval r1, test split

294 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | 0.974 (38/39) | 0.923 (12/13) | 1.000 (13/13) | 1.000 (13/13) | 0.972 (35/36) | 1.000 (3/3) |
| refusal accuracy (v1.1, hard in-domain) | 1.000 (18/18) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (18/18) | – |
| false refusals (answerable questions) | 0.152 (36/237) | 0.114 (9/79) | 0.190 (15/79) | 0.152 (12/79) | 0.086 (15/174) | 0.333 (21/63) |
| … of which gold was in the passages | 0.361 (13/36) | 0.444 (4/9) | 0.333 (5/15) | 0.333 (4/12) | 0.533 (8/15) | 0.238 (5/21) |
| gold cited (answered) | 0.761 (153/201) | 0.771 (54/70) | 0.719 (46/64) | 0.791 (53/67) | 0.824 (131/159) | 0.524 (22/42) |
| citation precision, gold ∪ support (answered) | 0.775 | 0.750 | 0.799 | 0.779 | 0.798 | 0.690 |
| answered without any citation | 0.000 (0/201) | 0.000 (0/70) | 0.000 (0/64) | 0.000 (0/67) | 0.000 (0/159) | 0.000 (0/42) |
| quotes found verbatim in the cited chunk | 0.936 (308/329) | 0.917 (110/120) | 0.950 (95/100) | 0.945 (103/109) | 0.933 (237/254) | 0.947 (71/75) |
| fabricated § (citations) | 0.000 (0/329) | 0.000 (0/120) | 0.000 (0/100) | 0.000 (0/109) | 0.000 (0/254) | 0.000 (0/75) |
| answer in the question's language (non-empty answers) | 0.997 (293/294) | 0.990 (97/98) | 1.000 (98/98) | 1.000 (98/98) | 0.996 (227/228) | 1.000 (66/66) |
| version questions: cite only the applicable PO (W5) | 0.848 (28/33) | 0.909 (10/11) | 0.727 (8/11) | 0.909 (10/11) | 0.848 (28/33) | – |
| source conflicts: follow the binding PO (W5) | 0.944 (17/18) | 1.000 (6/6) | 0.833 (5/6) | 1.000 (6/6) | 0.944 (17/18) | – |
| source conflicts: name the guide / outdated rule (W5, keywords) | 0.944 (17/18) | 1.000 (6/6) | 0.833 (5/6) | 1.000 (6/6) | 0.944 (17/18) | – |
| German quotation inside the answer text (zh/en; rule 2) | 0.092 (18/196) | 0.112 (11/98) | 0.071 (7/98) | – | 0.099 (15/152) | 0.068 (3/44) |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 63 | 0.111 (7/63) | 0.321 (18/56) |
| refusal | 57 | 0.982 (56/57) | – |
| single | 123 | 0.195 (24/123) | 0.929 (92/99) |
| source_conflict | 18 | 0.000 (0/18) | 1.000 (18/18) |
| version | 33 | 0.152 (5/33) | 0.893 (25/28) |

Cost: 459653 prompt + 91938 completion tokens ≈ $0.758 ($0.0026 per answer, list prices 0.75/4.5 USD per 1M, Azure unverified). Latency p50 2.1 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
