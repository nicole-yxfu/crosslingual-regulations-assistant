# Answers: gpt-5.4-mini, open book, retrieval r2, dev split

54 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | 1.000 (3/3) | 1.000 (1/1) | 1.000 (1/1) | 1.000 (1/1) | – | 1.000 (3/3) |
| refusal accuracy (v1.1, hard in-domain) | 0.889 (16/18) | 0.833 (5/6) | 0.833 (5/6) | 1.000 (6/6) | 0.889 (16/18) | – |
| false refusals (answerable questions) | 0.152 (5/33) | 0.182 (2/11) | 0.091 (1/11) | 0.182 (2/11) | 0.083 (2/24) | 0.333 (3/9) |
| … of which gold was in the passages | 0.400 (2/5) | 0.500 (1/2) | 0.000 (0/1) | 0.500 (1/2) | 1.000 (2/2) | 0.000 (0/3) |
| gold cited (answered) | 0.643 (18/28) | 0.667 (6/9) | 0.600 (6/10) | 0.667 (6/9) | 0.773 (17/22) | 0.167 (1/6) |
| citation precision, gold ∪ support (answered) | 0.544 | 0.608 | 0.475 | 0.556 | 0.644 | 0.177 |
| answered without any citation | 0.000 (0/28) | 0.000 (0/9) | 0.000 (0/10) | 0.000 (0/9) | 0.000 (0/22) | 0.000 (0/6) |
| quotes found verbatim in the cited chunk | 0.983 (57/58) | 1.000 (20/20) | 1.000 (21/21) | 0.941 (16/17) | 0.973 (36/37) | 1.000 (21/21) |
| fabricated § (citations) | 0.000 (0/58) | 0.000 (0/20) | 0.000 (0/21) | 0.000 (0/17) | 0.000 (0/37) | 0.000 (0/21) |
| answer in the question's language (non-empty answers) | 1.000 (54/54) | 1.000 (18/18) | 1.000 (18/18) | 1.000 (18/18) | 1.000 (42/42) | 1.000 (12/12) |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 6 | 0.000 (0/6) | 0.167 (1/6) |
| refusal | 21 | 0.905 (19/21) | – |
| single | 18 | 0.167 (3/18) | 0.667 (10/15) |
| version | 9 | 0.222 (2/9) | 1.000 (7/7) |

Cost: 131893 prompt + 17936 completion tokens ≈ $0.180 ($0.0033 per answer, prices 0.75/4.5 USD per 1M, unverified). Latency p50 2.1 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
