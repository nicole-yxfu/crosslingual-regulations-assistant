# Answers: gpt-5.4-mini, agent, test split, multi_step only

63 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | – | – | – | – | – | – |
| refusal accuracy (v1.1, hard in-domain) | – | – | – | – | – | – |
| false refusals (answerable questions) | 0.048 (3/63) | 0.048 (1/21) | 0.095 (2/21) | 0.000 (0/21) | 0.077 (3/39) | 0.000 (0/24) |
| … of which blocked by the Azure content filter | 0.000 (0/3) | 0.000 (0/1) | 0.000 (0/2) | – | 0.000 (0/3) | – |
| … of which gold was in the passages | 1.000 (3/3) | 1.000 (1/1) | 1.000 (2/2) | – | 1.000 (3/3) | – |
| gold cited (answered) | 0.533 (32/60) | 0.550 (11/20) | 0.632 (12/19) | 0.429 (9/21) | 0.556 (20/36) | 0.500 (12/24) |
| citation precision, gold ∪ support (answered) | 0.781 | 0.825 | 0.768 | 0.752 | 0.868 | 0.651 |
| answered without any citation | 0.000 (0/60) | 0.000 (0/20) | 0.000 (0/19) | 0.000 (0/21) | 0.000 (0/36) | 0.000 (0/24) |
| quotes found verbatim in the cited chunk | 0.979 (141/144) | 0.977 (43/44) | 0.980 (49/50) | 0.980 (49/50) | 0.988 (79/80) | 0.969 (62/64) |
| fabricated § (citations) | 0.000 (0/144) | 0.000 (0/44) | 0.000 (0/50) | 0.000 (0/50) | 0.000 (0/80) | 0.000 (0/64) |
| agent: tool calls per question (mean) | 2.175 | 2.286 | 2.143 | 2.095 | 1.769 | 2.833 |
| agent: stopped at the tool-call limit | 0.000 (0/63) | 0.000 (0/21) | 0.000 (0/21) | 0.000 (0/21) | 0.000 (0/39) | 0.000 (0/24) |
| agent: citations of chunks no tool returned | 0.000 (0/152) | 0.000 (0/47) | 0.000 (0/55) | 0.000 (0/50) | 0.000 (0/88) | 0.000 (0/64) |
| answer in the question's language (non-empty answers) | 0.873 (55/63) | 1.000 (21/21) | 0.619 (13/21) | 1.000 (21/21) | 0.821 (32/39) | 0.958 (23/24) |
| version questions: cite only the applicable PO (W5) | – | – | – | – | – | – |
| source conflicts: follow the binding PO (W5) | – | – | – | – | – | – |
| source conflicts: name the guide / outdated rule (W5, keywords) | – | – | – | – | – | – |
| German quotation inside the answer text (zh/en; rule 2) | – | – | – | – | – | – |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 63 | 0.048 (3/63) | 0.533 (32/60) |

Cost: 229243 prompt + 32529 completion tokens ≈ $0.318 ($0.0051 per answer, list prices 0.75/4.5 USD per 1M, Azure unverified). Latency p50 9.1 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
