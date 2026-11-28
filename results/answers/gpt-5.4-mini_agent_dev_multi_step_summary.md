# Answers: gpt-5.4-mini, agent, dev split, multi_step only

6 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | – | – | – | – | – | – |
| refusal accuracy (v1.1, hard in-domain) | – | – | – | – | – | – |
| false refusals (answerable questions) | 0.000 (0/6) | 0.000 (0/2) | 0.000 (0/2) | 0.000 (0/2) | 0.000 (0/3) | 0.000 (0/3) |
| … of which blocked by the Azure content filter | – | – | – | – | – | – |
| … of which gold was in the passages | – | – | – | – | – | – |
| gold cited (answered) | 0.667 (4/6) | 1.000 (2/2) | 0.500 (1/2) | 0.500 (1/2) | 0.333 (1/3) | 1.000 (3/3) |
| citation precision, gold ∪ support (answered) | 0.544 | 0.700 | 0.350 | 0.583 | 0.367 | 0.722 |
| answered without any citation | 0.000 (0/6) | 0.000 (0/2) | 0.000 (0/2) | 0.000 (0/2) | 0.000 (0/3) | 0.000 (0/3) |
| quotes found verbatim in the cited chunk | 0.750 (18/24) | 0.714 (5/7) | 0.667 (6/9) | 0.875 (7/8) | 0.583 (7/12) | 0.917 (11/12) |
| fabricated § (citations) | 0.000 (0/24) | 0.000 (0/7) | 0.000 (0/9) | 0.000 (0/8) | 0.000 (0/12) | 0.000 (0/12) |
| agent: tool calls per question (mean) | 2.667 | 3.000 | 3.000 | 2.000 | 3.667 | 1.667 |
| agent: stopped at the tool-call limit | 0.000 (0/6) | 0.000 (0/2) | 0.000 (0/2) | 0.000 (0/2) | 0.000 (0/3) | 0.000 (0/3) |
| agent: citations of chunks no tool returned | 0.000 (0/24) | 0.000 (0/7) | 0.000 (0/9) | 0.000 (0/8) | 0.000 (0/12) | 0.000 (0/12) |
| answer in the question's language (non-empty answers) | 1.000 (6/6) | 1.000 (2/2) | 1.000 (2/2) | 1.000 (2/2) | 1.000 (3/3) | 1.000 (3/3) |
| version questions: cite only the applicable PO (W5) | – | – | – | – | – | – |
| source conflicts: follow the binding PO (W5) | – | – | – | – | – | – |
| source conflicts: name the guide / outdated rule (W5, keywords) | – | – | – | – | – | – |
| German quotation inside the answer text (zh/en; rule 2) | – | – | – | – | – | – |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 6 | 0.000 (0/6) | 0.667 (4/6) |

Cost: 20919 prompt + 3415 completion tokens ≈ $0.031 ($0.0052 per answer, list prices 0.75/4.5 USD per 1M, Azure unverified). Latency p50 9.0 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
