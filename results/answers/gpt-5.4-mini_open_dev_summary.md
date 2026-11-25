# Answers: gpt-5.4-mini, open book, dev split

54 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | 1.000 (3/3) | 1.000 (1/1) | 1.000 (1/1) | 1.000 (1/1) | – | 1.000 (3/3) |
| refusal accuracy (v1.1, hard in-domain) | 1.000 (18/18) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (18/18) | – |
| false refusals (answerable questions) | 0.152 (5/33) | 0.182 (2/11) | 0.091 (1/11) | 0.182 (2/11) | 0.083 (2/24) | 0.333 (3/9) |
| … of which gold was in the passages | 0.200 (1/5) | 0.500 (1/2) | 0.000 (0/1) | 0.000 (0/2) | 0.500 (1/2) | 0.000 (0/3) |
| gold cited (answered) | 0.571 (16/28) | 0.556 (5/9) | 0.600 (6/10) | 0.556 (5/9) | 0.727 (16/22) | 0.000 (0/6) |
| citation precision, gold ∪ support (answered) | 0.592 | 0.656 | 0.583 | 0.537 | 0.705 | 0.178 |
| answered without any citation | 0.000 (0/28) | 0.000 (0/9) | 0.000 (0/10) | 0.000 (0/9) | 0.000 (0/22) | 0.000 (0/6) |
| quotes found verbatim in the cited chunk | 0.980 (49/50) | 1.000 (18/18) | 0.938 (15/16) | 1.000 (16/16) | 0.970 (32/33) | 1.000 (17/17) |
| fabricated § (citations) | 0.000 (0/50) | 0.000 (0/18) | 0.000 (0/16) | 0.000 (0/16) | 0.000 (0/33) | 0.000 (0/17) |
| answer in the question's language | 1.000 (54/54) | 1.000 (18/18) | 1.000 (18/18) | 1.000 (18/18) | 1.000 (42/42) | 1.000 (12/12) |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 6 | 0.000 (0/6) | 0.000 (0/6) |
| refusal | 21 | 1.000 (21/21) | – |
| single | 18 | 0.222 (4/18) | 0.571 (8/14) |
| version | 9 | 0.111 (1/9) | 1.000 (8/8) |

Cost: 82698 prompt + 15868 completion tokens ≈ $0.133 ($0.0025 per answer, prices 0.75/4.5 USD per 1M, unverified). Latency p50 2.0 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
