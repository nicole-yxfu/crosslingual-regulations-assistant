# Answers: gpt-5.4-nano, open book, retrieval r2, test split

294 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | 0.974 (38/39) | 1.000 (13/13) | 1.000 (13/13) | 0.923 (12/13) | 0.972 (35/36) | 1.000 (3/3) |
| refusal accuracy (v1.1, hard in-domain) | 0.944 (17/18) | 0.833 (5/6) | 1.000 (6/6) | 1.000 (6/6) | 0.944 (17/18) | – |
| false refusals (answerable questions) | 0.245 (58/237) | 0.215 (17/79) | 0.253 (20/79) | 0.266 (21/79) | 0.149 (26/174) | 0.508 (32/63) |
| … of which gold was in the passages | 0.828 (48/58) | 0.824 (14/17) | 0.850 (17/20) | 0.810 (17/21) | 0.885 (23/26) | 0.781 (25/32) |
| gold cited (answered) | 0.827 (148/179) | 0.823 (51/62) | 0.847 (50/59) | 0.810 (47/58) | 0.851 (126/148) | 0.710 (22/31) |
| citation precision, gold ∪ support (answered) | 0.915 | 0.911 | 0.929 | 0.904 | 0.931 | 0.836 |
| answered without any citation | 0.000 (0/179) | 0.000 (0/62) | 0.000 (0/59) | 0.000 (0/58) | 0.000 (0/148) | 0.000 (0/31) |
| quotes found verbatim in the cited chunk | 0.953 (264/277) | 0.927 (89/96) | 0.977 (86/88) | 0.957 (89/93) | 0.955 (211/221) | 0.946 (53/56) |
| fabricated § (citations) | 0.000 (0/277) | 0.000 (0/96) | 0.000 (0/88) | 0.000 (0/93) | 0.000 (0/221) | 0.000 (0/56) |
| answer in the question's language (non-empty answers) | 0.986 (288/292) | 0.969 (94/97) | 0.990 (97/98) | 1.000 (97/97) | 0.982 (224/228) | 1.000 (64/64) |
| version questions: cite only the applicable PO (W5) | 0.606 (20/33) | 0.636 (7/11) | 0.727 (8/11) | 0.455 (5/11) | 0.606 (20/33) | – |
| source conflicts: follow the binding PO (W5) | 0.833 (15/18) | 0.833 (5/6) | 0.667 (4/6) | 1.000 (6/6) | 0.833 (15/18) | – |
| source conflicts: name the guide / outdated rule (W5, keywords) | 0.778 (14/18) | 0.667 (4/6) | 0.667 (4/6) | 1.000 (6/6) | 0.778 (14/18) | – |
| German quotation inside the answer text (zh/en; rule 2) | 0.112 (22/196) | 0.092 (9/98) | 0.133 (13/98) | – | 0.125 (19/152) | 0.068 (3/44) |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 63 | 0.159 (10/63) | 0.491 (26/53) |
| refusal | 57 | 0.965 (55/57) | – |
| single | 123 | 0.260 (32/123) | 0.956 (87/91) |
| source_conflict | 18 | 0.167 (3/18) | 1.000 (15/15) |
| version | 33 | 0.394 (13/33) | 1.000 (20/20) |

Cost: 739881 prompt + 69225 completion tokens ≈ $0.235 ($0.0008 per answer, list prices 0.2/1.25 USD per 1M, Azure unverified). Latency p50 1.8 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
