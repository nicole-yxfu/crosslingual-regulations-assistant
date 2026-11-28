# Answers: gpt-5.4-mini, open book, retrieval r2, test split

294 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | 0.974 (38/39) | 0.923 (12/13) | 1.000 (13/13) | 1.000 (13/13) | 0.972 (35/36) | 1.000 (3/3) |
| refusal accuracy (v1.1, hard in-domain) | 1.000 (18/18) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (18/18) | – |
| false refusals (answerable questions) | 0.089 (21/237) | 0.076 (6/79) | 0.076 (6/79) | 0.114 (9/79) | 0.057 (10/174) | 0.175 (11/63) |
| … of which gold was in the passages | 0.714 (15/21) | 0.833 (5/6) | 0.500 (3/6) | 0.778 (7/9) | 0.700 (7/10) | 0.727 (8/11) |
| gold cited (answered) | 0.838 (181/216) | 0.822 (60/73) | 0.877 (64/73) | 0.814 (57/70) | 0.890 (146/164) | 0.673 (35/52) |
| citation precision, gold ∪ support (answered) | 0.768 | 0.751 | 0.761 | 0.792 | 0.784 | 0.716 |
| answered without any citation | 0.000 (0/216) | 0.000 (0/73) | 0.000 (0/73) | 0.000 (0/70) | 0.000 (0/164) | 0.000 (0/52) |
| quotes found verbatim in the cited chunk | 0.919 (374/407) | 0.952 (140/147) | 0.884 (122/138) | 0.918 (112/122) | 0.919 (285/310) | 0.918 (89/97) |
| fabricated § (citations) | 0.000 (0/407) | 0.000 (0/147) | 0.000 (0/138) | 0.000 (0/122) | 0.000 (0/310) | 0.000 (0/97) |
| answer in the question's language (non-empty answers) | 0.986 (290/294) | 0.959 (94/98) | 1.000 (98/98) | 1.000 (98/98) | 0.987 (225/228) | 0.985 (65/66) |
| version questions: cite only the applicable PO (W5) | 0.818 (27/33) | 0.818 (9/11) | 0.818 (9/11) | 0.818 (9/11) | 0.818 (27/33) | – |
| source conflicts: follow the binding PO (W5) | 1.000 (18/18) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (18/18) | – |
| source conflicts: name the guide / outdated rule (W5, keywords) | 0.889 (16/18) | 0.833 (5/6) | 1.000 (6/6) | 0.833 (5/6) | 0.889 (16/18) | – |
| German quotation inside the answer text (zh/en; rule 2) | 0.092 (18/196) | 0.122 (12/98) | 0.061 (6/98) | – | 0.099 (15/152) | 0.068 (3/44) |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 63 | 0.016 (1/63) | 0.548 (34/62) |
| refusal | 57 | 0.982 (56/57) | – |
| single | 123 | 0.114 (14/123) | 0.936 (102/109) |
| source_conflict | 18 | 0.000 (0/18) | 1.000 (18/18) |
| version | 33 | 0.182 (6/33) | 1.000 (27/27) |

Cost: 739881 prompt + 100280 completion tokens ≈ $1.006 ($0.0034 per answer, list prices 0.75/4.5 USD per 1M, Azure unverified). Latency p50 2.4 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
