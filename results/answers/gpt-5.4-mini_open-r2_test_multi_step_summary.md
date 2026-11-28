# Answers: gpt-5.4-mini, open book, retrieval r2, test split, multi_step only

63 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | – | – | – | – | – | – |
| refusal accuracy (v1.1, hard in-domain) | – | – | – | – | – | – |
| false refusals (answerable questions) | 0.016 (1/63) | 0.000 (0/21) | 0.000 (0/21) | 0.048 (1/21) | 0.026 (1/39) | 0.000 (0/24) |
| … of which blocked by the Azure content filter | 0.000 (0/1) | – | – | 0.000 (0/1) | 0.000 (0/1) | – |
| … of which gold was in the passages | 1.000 (1/1) | – | – | 1.000 (1/1) | 1.000 (1/1) | – |
| gold cited (answered) | 0.548 (34/62) | 0.571 (12/21) | 0.619 (13/21) | 0.450 (9/20) | 0.632 (24/38) | 0.417 (10/24) |
| citation precision, gold ∪ support (answered) | 0.774 | 0.802 | 0.757 | 0.762 | 0.868 | 0.625 |
| answered without any citation | 0.000 (0/62) | 0.000 (0/21) | 0.000 (0/21) | 0.000 (0/20) | 0.000 (0/38) | 0.000 (0/24) |
| quotes found verbatim in the cited chunk | 0.914 (128/140) | 0.939 (46/49) | 0.918 (45/49) | 0.881 (37/42) | 0.942 (81/86) | 0.870 (47/54) |
| fabricated § (citations) | 0.000 (0/140) | 0.000 (0/49) | 0.000 (0/49) | 0.000 (0/42) | 0.000 (0/86) | 0.000 (0/54) |
| agent: tool calls per question (mean) | – | – | – | – | – | – |
| agent: stopped at the tool-call limit | – | – | – | – | – | – |
| agent: citations of chunks no tool returned | 0.000 (0/140) | 0.000 (0/49) | 0.000 (0/49) | 0.000 (0/42) | 0.000 (0/86) | 0.000 (0/54) |
| answer in the question's language (non-empty answers) | 1.000 (63/63) | 1.000 (21/21) | 1.000 (21/21) | 1.000 (21/21) | 1.000 (39/39) | 1.000 (24/24) |
| version questions: cite only the applicable PO (W5) | – | – | – | – | – | – |
| source conflicts: follow the binding PO (W5) | – | – | – | – | – | – |
| source conflicts: name the guide / outdated rule (W5, keywords) | – | – | – | – | – | – |
| German quotation inside the answer text (zh/en; rule 2) | 0.143 (6/42) | 0.190 (4/21) | 0.095 (2/21) | – | 0.192 (5/26) | 0.062 (1/16) |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 63 | 0.016 (1/63) | 0.548 (34/62) |

Cost: 151950 prompt + 31068 completion tokens ≈ $0.254 ($0.0040 per answer, list prices 0.75/4.5 USD per 1M, Azure unverified). Latency p50 3.0 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
