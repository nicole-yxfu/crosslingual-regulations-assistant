# Answers: gpt-5.4-mini, agent, test split, multi_step only

63 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | – | – | – | – | – | – |
| refusal accuracy (v1.1, hard in-domain) | – | – | – | – | – | – |
| false refusals (answerable questions) | 0.111 (7/63) | 0.143 (3/21) | 0.000 (0/21) | 0.190 (4/21) | 0.077 (3/39) | 0.167 (4/24) |
| … of which blocked by the Azure content filter | 0.000 (0/7) | 0.000 (0/3) | – | 0.000 (0/4) | 0.000 (0/3) | 0.000 (0/4) |
| … of which gold was in the passages | 1.000 (7/7) | 1.000 (3/3) | – | 1.000 (4/4) | 1.000 (3/3) | 1.000 (4/4) |
| gold cited (answered) | 0.625 (35/56) | 0.667 (12/18) | 0.571 (12/21) | 0.647 (11/17) | 0.667 (24/36) | 0.550 (11/20) |
| citation precision, gold ∪ support (answered) | 0.803 | 0.749 | 0.817 | 0.841 | 0.879 | 0.665 |
| answered without any citation | 0.000 (0/56) | 0.000 (0/18) | 0.000 (0/21) | 0.000 (0/17) | 0.000 (0/36) | 0.000 (0/20) |
| quotes found verbatim in the cited chunk | 0.941 (144/153) | 0.963 (52/54) | 0.961 (49/51) | 0.896 (43/48) | 0.968 (90/93) | 0.900 (54/60) |
| fabricated § (citations) | 0.000 (0/153) | 0.000 (0/54) | 0.000 (0/51) | 0.000 (0/48) | 0.000 (0/93) | 0.000 (0/60) |
| agent: tool calls per question (mean) | 2.111 | 2.048 | 2.143 | 2.143 | 1.821 | 2.583 |
| agent: stopped at the tool-call limit | 0.000 (0/63) | 0.000 (0/21) | 0.000 (0/21) | 0.000 (0/21) | 0.000 (0/39) | 0.000 (0/24) |
| agent: citations of chunks no tool returned | 0.000 (0/167) | 0.000 (0/60) | 0.000 (0/51) | 0.000 (0/56) | 0.000 (0/102) | 0.000 (0/65) |
| answer in the question's language (non-empty answers) | 0.952 (60/63) | 0.857 (18/21) | 1.000 (21/21) | 1.000 (21/21) | 0.974 (38/39) | 0.917 (22/24) |
| version questions: cite only the applicable PO (W5) | – | – | – | – | – | – |
| source conflicts: follow the binding PO (W5) | – | – | – | – | – | – |
| source conflicts: name the guide / outdated rule (W5, keywords) | – | – | – | – | – | – |
| German quotation inside the answer text (zh/en; rule 2) | – | – | – | – | – | – |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 63 | 0.111 (7/63) | 0.625 (35/56) |

Cost: 228249 prompt + 31488 completion tokens ≈ $0.313 ($0.0050 per answer, list prices 0.75/4.5 USD per 1M, Azure unverified). Latency p50 19.3 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
