# Answers: gpt-5.4-mini, closed book, test split

294 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | 1.000 (39/39) | 1.000 (13/13) | 1.000 (13/13) | 1.000 (13/13) | 1.000 (36/36) | 1.000 (3/3) |
| refusal accuracy (v1.1, hard in-domain) | 1.000 (18/18) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (18/18) | – |
| false refusals (answerable questions) | 0.945 (224/237) | 0.937 (74/79) | 0.949 (75/79) | 0.949 (75/79) | 0.937 (163/174) | 0.968 (61/63) |
| … of which gold was in the passages | 0.000 (0/224) | 0.000 (0/74) | 0.000 (0/75) | 0.000 (0/75) | 0.000 (0/163) | 0.000 (0/61) |
| gold cited (answered) | 0.000 (0/13) | 0.000 (0/5) | 0.000 (0/4) | 0.000 (0/4) | 0.000 (0/11) | 0.000 (0/2) |
| citation precision, gold ∪ support (answered) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| answered without any citation | 0.000 (0/13) | 0.000 (0/5) | 0.000 (0/4) | 0.000 (0/4) | 0.000 (0/11) | 0.000 (0/2) |
| quotes found verbatim in the cited chunk | 0.000 (0/18) | 0.000 (0/9) | 0.000 (0/4) | 0.000 (0/5) | 0.000 (0/16) | 0.000 (0/2) |
| fabricated § (citations) | 0.167 (3/18) | 0.222 (2/9) | 0.000 (0/4) | 0.200 (1/5) | 0.188 (3/16) | 0.000 (0/2) |
| answer in the question's language (non-empty answers) | 1.000 (16/16) | 1.000 (8/8) | 1.000 (4/4) | 1.000 (4/4) | 1.000 (14/14) | 1.000 (2/2) |
| version questions: cite only the applicable PO (W5) | 0.030 (1/33) | 0.091 (1/11) | 0.000 (0/11) | 0.000 (0/11) | 0.030 (1/33) | – |
| source conflicts: follow the binding PO (W5) | 0.056 (1/18) | 0.000 (0/6) | 0.167 (1/6) | 0.000 (0/6) | 0.056 (1/18) | – |
| source conflicts: name the guide / outdated rule (W5, keywords) | 0.000 (0/18) | 0.000 (0/6) | 0.000 (0/6) | 0.000 (0/6) | 0.000 (0/18) | – |
| German quotation inside the answer text (zh/en; rule 2) | – | – | – | – | – | – |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 63 | 0.984 (62/63) | 0.000 (0/1) |
| refusal | 57 | 1.000 (57/57) | – |
| single | 123 | 0.919 (113/123) | 0.000 (0/10) |
| source_conflict | 18 | 0.944 (17/18) | 0.000 (0/1) |
| version | 33 | 0.970 (32/33) | 0.000 (0/1) |

Cost: 89388 prompt + 66998 completion tokens ≈ $0.369 ($0.0013 per answer, list prices 0.75/4.5 USD per 1M, Azure unverified). Latency p50 1.9 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
