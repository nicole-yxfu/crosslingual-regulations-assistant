# Answers: gpt-5.4-mini, open book, retrieval r2, questions_holdout_whatsapp_v1 split

40 answers.

| metric | all | zh | en | de | whatsapp_group |
|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | 0.900 (18/20) | – | 0.900 (18/20) | – | 0.900 (18/20) |
| refusal accuracy (v1.1, hard in-domain) | – | – | – | – | – |
| false refusals (answerable questions) | 0.150 (3/20) | – | 0.150 (3/20) | – | 0.150 (3/20) |
| … of which blocked by the Azure content filter | 0.000 (0/3) | – | 0.000 (0/3) | – | 0.000 (0/3) |
| … of which gold was in the passages | 0.000 (0/3) | – | 0.000 (0/3) | – | 0.000 (0/3) |
| gold cited (answered) | 0.824 (14/17) | – | 0.824 (14/17) | – | 0.824 (14/17) |
| citation precision, gold ∪ support (answered) | 0.613 | – | 0.613 | – | 0.613 |
| answered without any citation | 0.000 (0/17) | – | 0.000 (0/17) | – | 0.000 (0/17) |
| quotes found verbatim in the cited chunk | 0.923 (36/39) | – | 0.923 (36/39) | – | 0.923 (36/39) |
| fabricated § (citations) | 0.000 (0/39) | – | 0.000 (0/39) | – | 0.000 (0/39) |
| answer in the question's language (non-empty answers) | 0.975 (39/40) | – | 0.975 (39/40) | – | 0.975 (39/40) |
| version questions: cite only the applicable PO (W5) | – | – | – | – | – |
| source conflicts: follow the binding PO (W5) | – | – | – | – | – |
| source conflicts: name the guide / outdated rule (W5, keywords) | – | – | – | – | – |
| German quotation inside the answer text (zh/en; rule 2) | 0.100 (4/40) | – | 0.100 (4/40) | – | 0.100 (4/40) |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 1 | 0.000 (0/1) | 1.000 (1/1) |
| refusal | 20 | 0.900 (18/20) | – |
| single | 19 | 0.158 (3/19) | 0.812 (13/16) |

Cost: 92615 prompt + 12597 completion tokens ≈ $0.126 ($0.0032 per answer, list prices 0.75/4.5 USD per 1M, Azure unverified). Latency p50 1.6 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
