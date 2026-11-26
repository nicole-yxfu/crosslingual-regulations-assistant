# Answers: gpt-5.4-mini, closed book, test split

294 answers.

| metric | all | zh | en | de | synthetic | whatsapp_group |
|---|---|---|---|---|---|---|
| refusal accuracy (v1, out-of-domain) | 1.000 (39/39) | 1.000 (13/13) | 1.000 (13/13) | 1.000 (13/13) | 1.000 (36/36) | 1.000 (3/3) |
| refusal accuracy (v1.1, hard in-domain) | 1.000 (18/18) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (6/6) | 1.000 (18/18) | – |
| false refusals (answerable questions) | 0.844 (200/237) | 0.848 (67/79) | 0.835 (66/79) | 0.848 (67/79) | 0.828 (144/174) | 0.889 (56/63) |
| … of which gold was in the passages | 0.000 (0/200) | 0.000 (0/67) | 0.000 (0/66) | 0.000 (0/67) | 0.000 (0/144) | 0.000 (0/56) |
| gold cited (answered) | 0.000 (0/37) | 0.000 (0/12) | 0.000 (0/13) | 0.000 (0/12) | 0.000 (0/30) | 0.000 (0/7) |
| citation precision, gold ∪ support (answered) | 0.014 | 0.000 | 0.000 | 0.042 | 0.000 | 0.071 |
| answered without any citation | 0.000 (0/37) | 0.000 (0/12) | 0.000 (0/13) | 0.000 (0/12) | 0.000 (0/30) | 0.000 (0/7) |
| quotes found verbatim in the cited chunk | 0.000 (0/43) | 0.000 (0/14) | 0.000 (0/16) | 0.000 (0/13) | 0.000 (0/35) | 0.000 (0/8) |
| fabricated § (citations) | 0.047 (2/43) | 0.000 (0/14) | 0.062 (1/16) | 0.077 (1/13) | 0.057 (2/35) | 0.000 (0/8) |
| answer in the question's language (non-empty answers) | 1.000 (39/39) | 1.000 (13/13) | 1.000 (13/13) | 1.000 (13/13) | 1.000 (31/31) | 1.000 (8/8) |

By question type (answerable types: gold cited among answered; refusal: refused):

| type | n | refused | gold cited (answered) |
|---|---|---|---|
| multi_step | 63 | 0.905 (57/63) | 0.000 (0/6) |
| refusal | 57 | 1.000 (57/57) | – |
| single | 123 | 0.764 (94/123) | 0.000 (0/29) |
| source_conflict | 18 | 0.944 (17/18) | 0.000 (0/1) |
| version | 33 | 0.970 (32/33) | 0.000 (0/1) |

Cost: 93864 prompt + 81889 completion tokens ≈ $0.439 ($0.0015 per answer, prices 0.75/4.5 USD per 1M, unverified). Latency p50 2.4 s (cached answers keep their original latency).

whatsapp_group: questions kept out of this repository; aggregate numbers only.
