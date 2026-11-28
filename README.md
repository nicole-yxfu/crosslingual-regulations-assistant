# Cross-lingual Regulations Assistant

Students ask in Chinese, English or German; the binding answer sits in a German
examination regulation (Prüfungsordnung). *"挂科了能补考几次？"* ("How often can I
retake a failed exam?") is answered by `§ 19 Abs. 2 PO M.Sc. CL 2024`, in legal
German, in one of two PO versions, next to near-identical POs of other programs
and an outdated student guide.

**v0.1** measured retrieval: which method finds the right § / Absatz across that
language gap. **W4** adds cited answers with refusal, measured by script plus an LLM
judge checked against hand labels. An agent comes next.

## At a glance

| | |
|---|---|
| Data | 104 questions × zh / en / de, each labelled with the Absatz IDs that answer it: 78 synthetic (public) + 26 real questions from the program's WhatsApp groups (private, aggregate numbers only). Frozen and tagged before any retrieval result |
| Best result | Retrieval: **Recall@5 0.789** (BGE-M3 + bge-reranker-v2-m3 scoring with the German translation, after rule-based version and program filters; translate + BM25: 0.363). Answers: **83 % of answerable questions get a cited answer with the right main conclusion**, refusals 97–100 %, closed-book control refuses 95 % and cites wrongly |
| Findings | Dense retrieval shows no cross-lingual gap (zh / en / de 0.66 / 0.68 / 0.66) · equal-weight RRF fusion with BM25 *hurts* (0.574 vs 0.667) · the top error was the same § of the wrong program (42 % of top-5 slots), fixed by a rule-based program filter with no losses · remaining errors: multi-step questions and the unofficial guide outranking the statute |
| Holdout | 40 real questions never used before, frozen (hash committed) and run once: 75 % right main conclusions (n = 20, CI 53–89 %), 90 % of real refusal questions refused |
| Method | Gold labels frozen first; dev / test split with no shared evidence; comparisons fixed in advance, exact McNemar per language; post-hoc decisions labelled as such; per-type error analysis |
| Engineering | Hand-written BM25; sentence-transformers (BGE-M3, bge-reranker-v2-m3) with self-tests against silent NaN; Azure OpenAI gpt-5.4-mini translations, cached and committed (≈ $0.16 total); rule-based version selection (§ 30 transition rules, never the LLM); GitHub Actions CI; a test that keeps private data out of git |

## Quick start

```bash
pip install -r requirements.txt
python scripts/download_sources.py && python src/parse_po.py && python src/parse_extra.py
python -m unittest discover -s tests
python scripts/run_baselines.py --program msc_cl     # uses the committed translations, no API key needed
```

The run downloads BGE-M3 and the reranker (≈ 4.5 GB) on first use. A public clone
has neither the WhatsApp questions nor the student guide, so its numbers differ
from the ones below; compare its `synthetic` column, and expect it to be *higher*:
without the guide, one of the main distractors is gone (BGE-M3 0.736 → 0.799,
reranker 0.793 → 0.833 on the synthetic test questions, checked in a clean clone).

## Corpus

Documents of the University of Stuttgart, listed with metadata in
[`data/sources.json`](data/sources.json). Nothing downloaded is committed; fetch it
with the download script. Every document carries a **source tier**:
`regulation` (the legally binding PO) > `procedure` (official but non-binding:
exam-office pages, module handbook) > `guide` (unofficial).

| doc_id | tier | role | |
|---|---|---|---|
| `po_msc_cl_2024` | regulation | current version | PO M.Sc. Computational Linguistics, 18.07.2024 (Amtl. Bek. 41/2024), in force 2024-10-01 |
| `po_msc_cl_2017` | regulation | old version | PO M.Sc. Computational Linguistics, 03.08.2017 (56/2017), in force 2017-10-01 – 2024-09-30; students who started earlier and did not switch may finish under it until 2028-03-31 (§ 30 Abs. 3 PO 2024) |
| `po_msc_cl_2017_en` | regulation | reference only | English indicative translation of the 2017 PO (source of the glossary's official English) |
| `mhb_msc_cl_2017_sose2018` | procedure | tables | Modulhandbuch 976-2017, SoSe 2018 |
| `procedure_exam_organization_en` | procedure | how-to | Exam office page "Exam organization" (withdrawal via C@MPUS, forms, sick notes) |
| `po_bsc_cl_2025` | regulation | distractor | PO B.Sc. Computerlinguistik, 15.07.2025 (29/2025) |
| `po_msc_inf_se_2022` | regulation | distractor | PO M.Sc. Informatik / Software Engineering, 01.07.2022 (37/2022) |
| `guide_how_to_master_cl_2020` | guide | unofficial | Student representatives' guide (2020, written for PO 2017). **Local only**: not public, contains personal contact details, never committed |

The distractors share the same § template as the target PO, so the retriever
can find the right § of the *wrong* program — a realistic failure mode. The
guide is kept because it is what students actually read, and it is out of date
in exactly the ways a real company wiki is.

## Pipeline

```bash
pip install -r requirements.txt
python scripts/download_sources.py   # -> data/raw/ (+ checksums.json); checks local_only files
python src/parse_po.py               # -> data/processed/po_chunks.jsonl       (492 chunks)
python src/parse_extra.py            # -> procedure_chunks.jsonl (9), guide_chunks.jsonl (60)
python scripts/check_bge_m3.py       # BGE-M3 smoke test: finite, normalised, cross-lingual sanity
python -m unittest discover -s tests -v
```

**Chunking = one Absatz per chunk** (or one § without numbered Absätze), so every
chunk has a legal citation. Headings are only accepted in sequence (§ 1, § 2, …),
which keeps in-text references like "§ 10 Abs. 5 entsprechend." from being split
on. The guide is split by its numbered sections, accepted only in table-of-contents
order; the exam-office page by its accordion panels.

## Evaluation set v1 (frozen 2026-11-24)

Format, rules and validator: [`src/eval_questions.py`](src/eval_questions.py);
five annotated examples in [`data/eval/examples.jsonl`](data/eval/examples.jsonl).
Each question exists in zh / en / de (same `qid`), has gold chunk IDs, a
`gold_match` rule (`any`, or `all` for multi-step questions), an optional
`enrollment_date` for version-dependent questions, and a `source`
(`synthetic` = drafted by Claude and reviewed by hand, or `whatsapp_group` = asked
by students in the program's WhatsApp group, anonymised) that is reported
separately in every result.

**The WhatsApp questions are not published.** They come from private group chats,
so they live in `data/local/eval/` (gitignored) together with their translations;
this repo contains only the synthetic questions, and results report the WhatsApp
subset as aggregate numbers only (per-question result files carry no question
text for them). The validator refuses a WhatsApp question in a public file.

```bash
python src/eval_questions.py find Wahlmodul gewechselt         # look up gold chunk ids
python src/eval_questions.py validate          # public file + private file if present
python src/eval_questions.py overlap           # words shared with the gold text
python scripts/review_sheet.py export        # review in Excel/Numbers: one row per question, gold text shown
python scripts/review_sheet.py import --dry-run && python scripts/review_sheet.py import
```

The German questions are colloquial paraphrases, not translations: statute terms
(Wahlmodul, Prüfungsausschuss, Rücktritt, Wiederholungsprüfung, …) are avoided so
that German retrieval is not made artificially easy. `overlap` reports, per
language, how many of a question's content words also occur in its gold chunks.

Glossary: [`data/glossary.csv`](data/glossary.csv) — 55 de / en / zh terms. The
`en_official` column is copied from the university's English translation (a test
checks every entry really occurs there); `en_student` / `zh_student` hold the words
students actually use ("drop a failed module", "挂科").

### Data card

| | |
|---|---|
| Size | 104 questions × zh / en / de = 312 rows; 12 dev questions (tuning only), 92 test |
| v1.1 addendum | 12 hard in-domain refusal questions (q105–q116, [`questions_v1_1_refusal.jsonl`](data/eval/questions_v1_1_refusal.jsonl)): they sound like regulation questions but the M.Sc. CL corpus does not answer them (admission, fees, part-time study, visa, …); two are distractor traps answered only by the B.Sc. PO, four are near misses with a related passage. Added 2026-11-25 before any answer was generated, because the v1 refusals are all out-of-domain and the dev split had one; 6 dev / 6 test (seed 20261125); each checked against the corpus, reviewed by the author. Reported separately |
| Types | single 47 · multi_step 23 · version 14 · refusal 14 · source_conflict 6 |
| Sources | 78 synthetic (public, `data/eval/questions_v1.jsonl`) · 26 from the program's WhatsApp groups (private, aggregate numbers only) |
| Review | LLM-drafted; reviewed in batches by four other LLMs; final check by the drafting model against the full PO / guide / exam-office text; the author decided disputed cases. Human spot-check: the author (German B1) checked the gold of 10 random test questions (seed 20261125, every type) via DeepL translations, assisted by Claude: no errors; the same 10 German questions passed DeepL Write with no grammar errors |
| German questions | colloquial, no statute terms (named distinctions and course names excepted); checked sentence by sentence against zh/en for meaning (13 wording fixes); question↔gold word overlap 0.104 (en 0.143) |

Conventions the numbers depend on:

- **No enrollment date → PO 2024.** An enrollment date with `switched_to_new_po` unset counts as *not switched*.
- **Version questions**: § 30 is applied by the rule-based version filter, so their gold is the content Absatz of the applicable version, not § 30 itself.
- **gold_match**: `all` only when every gold chunk is needed for an essential part of the question (multi-step); `any` when each one answers it. A mix ("A and (B or C)") cannot be expressed and is avoided.
- **Evaluation date** is fixed at 2026-11-24 (`EVAL_AS_OF`): after 2028-03-31 the version answers change.
- **Dev split** (`data/eval/dev_split.json`): whole clusters of questions that share a gold chunk go to dev or test, so dev and test share no evidence. Redrawn once on 2026-11-24 before any result existed (the first draw was ungrouped).
- **gold vs. support**: `gold_chunk_ids` is what retrieval must find. `support_chunk_ids` lists the other corpus text the expected_answer cites (§ 30 for version questions, PO 2017 or the guide for source conflicts, exceptions such as § 17 Abs. 4); it is not scored for retrieval, it makes every claim traceable, and in the answer evaluation (W4) a citation counts as correct if it is in gold or support. **chat_answer** is the group's real answer, kept as is and never scored.
- **Vocabulary gap on purpose**: some questions use words the corpus never contains, e.g. q079 asks about "FÜSQ" in all three languages, while the corpus only says "Schlüsselqualifikation" (and "fachübergreifende Schlüsselqualifikationen" on the exam-office page and in a distractor PO).
- **The student guide is local-only.** Official numbers are computed with it in the corpus (it is a distractor and the gold of one question, q028); a public clone without it gets slightly different numbers.

Dev-split side effects (accepted, not redrawn a second time): both § 30 transition questions (q050, q051) fell into dev, so the test set has no question about the transition rules themselves (version questions still test their effect); the only dev refusal is a WhatsApp question, so the public synthetic subset has no refusal in dev.

Known gaps: gold chunks are concentrated (withdrawal and elective rules dominate), so results are also reported per distinct gold chunk; few questions on § 12, § 15, § 16 Abs. 3, § 21 or final failure; refusals are mostly out-of-domain (hard in-domain refusals and distractor-PO traps are planned for the answer evaluation in W4); expected answers are in Chinese for synthetic and English for WhatsApp questions.

## Retrieval evaluation

```bash
cd src
python versions.py 2023-10                                   # which PO applies (§ 30 PO 2024)
python evaluate.py run ../data/eval/examples.jsonl --retriever bm25
python evaluate.py run ../data/eval/examples.jsonl --retriever bge_m3
python evaluate.py compare ../results/A.jsonl ../results/B.jsonl   # exact McNemar per language

python translate.py ../data/eval/examples.jsonl --variant glossary   # zh/en -> de, cached
python evaluate.py run ../data/eval/examples.jsonl --retriever bm25 --query glossary
python evaluate.py run ../data/eval/examples.jsonl --retriever rrf --query glossary
```

- **Version filter first** ([`src/versions.py`](src/versions.py)): rule-based
  `get_applicable_po(enrollment_date, switched_to_new_po, as_of)`, never the LLM.
  The CL PO version that does not apply is removed before ranking; PO 2024 § 30
  stays for everyone, distractor POs and the guide always stay.
  PO 2017 still matters until **2028-03-31**: students enrolled before winter
  semester 2024/25 who did not switch may finish under it (§ 30 Abs. 3), and the
  student guide is written for it. After that date `get_applicable_po` returns
  PO 2024 for everyone (tested), and PO 2017 is kept only to explain where the
  guide's outdated numbers come from.
- **Retrievers** ([`src/retrieval.py`](src/retrieval.py)): BM25 written out by hand
  (no stemming: the floor), BGE-M3 dense retrieval (embeddings cached), and a
  `Reranker` (bge-reranker-v2-m3 over BGE-M3's top 20, float16 on MPS, scores
  cached). Both neural models self-test on load (finite scores, easy cross-lingual
  pairs ranked right) after a cross-encoder silently returned NaN in an earlier
  project. On an 8 GB machine the two models do not fit together: BGE-M3 is
  unloaded once all queries are encoded (it swapped for 3 hours otherwise).
- **Metric** ([`src/evaluate.py`](src/evaluate.py)): Recall@5, gold_match any/all,
  broken down by question language, source and type; refusals are excluded.
  Per-question hits go to `results/` for McNemar tests.
- **Translate, then BM25** ([`src/translate.py`](src/translate.py)): questions are
  translated into German by an LLM (Azure OpenAI `gpt-5.4-mini`, reasoning effort
  low, via [`src/llm.py`](src/llm.py), which logs tokens and cost per run). Two
  variants: `plain`, and `glossary`, where the glossary entries found in the question
  (选修课 → Wahlmodul) are given to the model so it uses the statute's term.
  Translations are cached in `data/translations/` and committed, so results can be
  reproduced without the API. Credentials go in `.env` (see `.env.example`).
- **RRF**: BM25 on the translated question and BGE-M3 on the original question,
  fused by Reciprocal Rank Fusion (k = 60, not tuned).
- **Gold before results:** `run` refuses a question file that still contains
  unreviewed drafts.

## Retrieval results (test split)

92 test questions, 79 of them with gold (refusals are scored on answers in W4)
× zh / en / de = 237 question-language pairs. Recall@5; full tables, per-gold-set
recall and McNemar tests in [`results/`](results/).

```bash
python scripts/run_baselines.py --translate       # open corpus; translations cached in data/translations/
python scripts/run_baselines.py --program msc_cl  # program filter: other programs' POs removed
python scripts/error_analysis.py --name questions_v1_test_msc_cl
```

Main setting: version filter + program filter (see below why). Recall@5:

| | all | zh | en | de | synthetic | WhatsApp¹ |
|---|---|---|---|---|---|---|
| BM25, question as asked (floor) | 0.156 | 0.127 | 0.063 | 0.278 | 0.144 | 0.190 |
| BM25, plain translation → de | 0.316 | 0.354 | 0.316 | 0.278 | 0.345 | 0.238 |
| BM25, glossary translation → de | 0.363 | 0.481 | 0.329 | 0.278 | 0.397 | 0.270 |
| BGE-M3 (multilingual dense) | 0.667 | 0.658 | 0.684 | 0.658 | 0.736 | 0.476 |
| RRF (BM25 glossary + BGE-M3) | 0.574 | 0.633 | 0.582 | 0.506 | 0.655 | 0.349 |
| **BGE-M3 top 20 → bge-reranker-v2-m3** | **0.717** | **0.772** | 0.646 | **0.734** | **0.793** | **0.508** |

¹ 26 real questions from the program's WhatsApp groups; kept private, aggregate numbers only.
German questions need no translation, so the three BM25 rows share one de value.

What the numbers say:

- **Multilingual dense retrieval wins clearly.** BGE-M3 on the original question
  beats translate-then-BM25 in every language (all p < 0.05, exact McNemar per
  language), with almost no cross-lingual gap: zh / en / de 0.66 / 0.68 / 0.66.
  Difficulty is in the question, not the language: of 79 questions, 47 are found
  in all three languages and 20 in none.
- **Translation helps BM25, and the glossary helps Chinese.** Without translation
  BM25 can only match shared tokens (zh 0.13). The glossary variant adds the
  statute's term (选修课 → Wahlmodul): zh 0.35 → 0.48 (p = 0.02); for English it
  makes no difference.
- **Translated Chinese questions beat native German ones on BM25** (0.48 vs 0.28):
  the German questions avoid statute terms on purpose, while the glossary puts
  them back in. The German set does what it was built for.
- **Fusion hurts.** RRF (k = 60, equal weights) of BM25 and BGE-M3 is *worse*
  than BGE-M3 alone (0.574 vs 0.667; de 0.506 vs 0.658, p = 0.02). When one
  retriever is much weaker, chunks it ranks in the middle outvote the strong
  retriever's first hit.
- **A cross-encoder reranker helps, modestly.** bge-reranker-v2-m3 over BGE-M3's
  top 20 (depth fixed in advance, nothing tuned): 0.667 → 0.717; significant for
  Chinese (0.658 → 0.772, p = 0.04), not for German (p = 0.15), and English is
  flat (0.684 → 0.646, p = 0.51). The gain is in version questions (0.64 → 0.85);
  multi-step questions do not move (0.41), because reranking cannot add the second
  Absatz when it is not in the top 20. Questions found in no language: 20 → 13.
- **Real questions are harder.** The 26 WhatsApp questions score clearly lower
  than the synthetic ones (BGE-M3 0.48 vs 0.74).

### Open corpus vs program filter

The first run used the whole corpus. Error analysis showed the distractor POs
(B.Sc. CL, M.Sc. Informatik: same § template) filling **42 % of BGE-M3's top-5
slots**, and the same § of the wrong program pushing out gold in a quarter of the
misses. A real assistant knows its user's program, so a rule-based **program
filter** (`--program msc_cl`, like the version filter: no parameters) removes
other programs' documents before ranking. It was added *after* seeing test
results, so both settings are reported:

| Recall@5 | open corpus | program filter |
|---|---|---|
| BM25 + glossary translation | 0.257 | 0.363 |
| BGE-M3 | 0.578 | 0.667 |
| RRF + glossary | 0.388 | 0.574 |
| BGE-M3 → reranker | 0.612 | 0.717 |

With the filter BGE-M3 gains 21 pairs and loses none (p < 0.001). In the open
corpus the reranker's gain is not significant (0.578 → 0.612, p = 0.28): it has to
tell the right program's § apart from the same § of another program.

The best system still misses 67 of 237 pairs
([`results/questions_v1_test_msc_cl_errors.md`](results/questions_v1_test_msc_cl_errors.md)):
**multi-step questions** where only one of the needed Absätze is found (46 % of
misses), and the **student guide and the exam-office FAQ** ranked first (43 %:
their informal English is closer to students' questions than the statute is; the
guide is in the top 5 for 176 of 237 pairs). Removing the guide from the corpus
raises the synthetic subset from 0.793 to 0.833 (reranker) and from 0.736 to
0.799 (BGE-M3), which is what a public clone sees.
Version questions add a specific trap: "I started in 2022" pulls in Corona-era
FAQ entries about students "enrolled in summer semester 2020". Source tiers (W5)
and multi-query retrieval for multi-step questions target these.

Caveats: the three language versions of a question are not independent, so only
the per-language McNemar rows are valid tests (the pooled "all" row overstates
significance). The dev split (33 pairs) is too small to tune on and was used only
as a go / no-go check.

## Cited answers and refusal (W4)

```bash
python src/answer.py run --split test                  # retrieve + answer (Azure gpt-5.4-mini), cached
python src/eval_answer.py --split test                 # automatic metrics
python src/answer.py run --split test --closed-book    # control: no passages
python src/judge.py run --split test --judge gpt-5.4   # LLM judge (validated on 20 hand labels, see below)
```

[`src/answer.py`](src/answer.py): the applicable PO comes from the rules and is given
to the model as a fact; retrieval returns German passages; gpt-5.4-mini answers with
structured output (strict JSON schema): `answerable` (false = refusal), `answer` in
the question's language, `citations` (passage number + verbatim German quote),
`missing`. The prompt was tuned on the dev split (three rounds) and then frozen.
Answers to the WhatsApp questions stay in `data/local/`.

Two retrieval settings, test split (294 answers, 237 answerable, 57 refusal questions):

- **r1**: the v0.1 best setting (reranker scored with the question as asked, 5 passages).
- **r2**: the reranker scores with the German glossary translation of the question,
  and the model gets 10 passages. Found in a check *after* the r1 results
  ([`retrieval_checks_test.md`](results/retrieval_checks_test.md): Recall@5 0.717 →
  0.789, English 0.646 → 0.810), dev split unchanged, then fixed and run once.

| metric (test) | r1 | r2 | how |
|---|---|---|---|
| refusal accuracy, v1 refusals (out-of-domain) | 97% | 97% | script |
| refusal accuracy, v1.1 hard in-domain refusals | 100% (18/18) | 100% (18/18) | script |
| false refusals on answerable questions | 15.2% | **8.9%** | script |
| … of which the gold passage *was* retrieved | 13 of 36 | 15 of 21 | script |
| gold passage cited (answered questions) | 76% | **84%** | script |
| — multi-step questions (all gold cited) | 32% | 55% | script |
| quotes found verbatim in the cited passage | 94% | 92% | script |
| answer in the question's language | 99.7% | 98.6% | langdetect, quotes removed |
| German quotation copied into the answer text | 9% | 9% | script (prompt rule broken) |
| answered with a wrong main conclusion | 9.0% | 8.8% | judge, see below |
| **questions that get an answer with the right main conclusion** | 77.2% | **83.1%** | judge; refusals count as not answered |
| — WhatsApp questions | 54% | 67% | |
| cost per answer | $0.0026 | $0.0034 | gpt-5.4-mini, OpenAI list prices; Azure unverified |

r1 → r2 end-to-end: 20 questions better, 6 worse; per language zh 0.77 → 0.81, en
0.77 → 0.85, de 0.77 → 0.84, each not significant on its own (exact McNemar). The gain
comes from answering more (fewer false refusals, more multi-step questions), not
from more accurate answers: the share of wrong answers stays at 9%.

**Closed-book control** (same model, no passages): it refuses 95% of the answerable
questions; the 13 it answers cite no correct paragraph, and 3 of 18 cited paragraphs
do not exist. Its first run had copied the one § in the prompt (§ 30 Abs. 1, from the
version note) into 37 of 43 citations; the closed-book prompt now names no §, and the
anchored run is kept in `results/answers/`. Without retrieval the model knows that
it does not know — and when it answers anyway, the citations are wrong.

**The LLM judge and how far it can be trusted.** gpt-5.4 rates each answer as
correct (key points agree with the reviewed reference answer) yes / partial / no.
The author labelled 20 answers to Chinese questions blind, all as correct; the
judge disagreed on 12. After reading the judge's reasons the author changed three
labels (q034 and q068 have a wrong main conclusion, q054 turns a deadline around),
so these three are not blind. Result:

- *wrong main conclusion* (no vs. yes / partial): judge v1 and author agree on 20 of 20
  — partly circular, because two of the author's "no" came from reading the judge;
- *fully correct vs. incomplete*: agreement 0.55 (κ 0.28); the judge counts more
  of the reference's context as essential than the author does. A second prompt
  (v2) that defines "key points" reached 0.60 (κ 0.31) on the same 20 labels
  (in-sample), so no "fully correct" rate is reported. Reported numbers use judge
  v1, written before any label was seen.

**Model size** (same r2 retrieval and frozen prompt, test split; `answer.py run --model`):

| | gpt-5.4-nano | gpt-5.4-mini | gpt-5.4 |
|---|---|---|---|
| questions with a right main conclusion | 72.2% | 83.1% | 89.0%¹ |
| — synthetic | 81.6% | 89.1% | 89.7% |
| — WhatsApp (real) | 46.0% | 66.7% | 87.3% |
| answered with a wrong main conclusion | 4.5% | 8.8% | 6.2% |
| false refusals | 24.5% | 8.9% | 5.1% |
| hard in-domain refusals refused | 94% | 100% | 83% |
| quotes verbatim | 95% | 92% | 98% |
| cost per answer (list prices) | $0.0008 | $0.0034 | $0.0125 |
| latency p50 | 1.8 s | 2.4 s | 3.8 s |

¹ judged by gpt-5.4 itself (the judge model), so possibly optimistic.

nano → mini: better in every language (en p = 0.02, de p = 0.008, zh n.s.); nano mostly
fails by refusing. mini → gpt-5.4: +6 points, significant only for German (p = 0.03),
at 3.7× the cost, and it answers 3 of 18 hard refusal questions. **Model size barely
matters on the synthetic questions (89% vs. 90%) but a lot on the real ones (67% →
87%)**: an evaluation on synthetic questions alone would undersell the larger model.
The default stays gpt-5.4-mini.

Caveats: one run per configuration (on dev, rewording one sentence moved false
refusals by one question); the three language versions of a question are not
independent; the human check covers 20 Chinese answers only.

## Version and source tiers (W5)

**Vector store with metadata filters.** [`src/vector_store.py`](src/vector_store.py) puts the
BGE-M3 vectors into Qdrant (embedded: a local folder, no server) with the document,
program and "transition rule" flag as payload. The rule-based filters become payload
filters: *program is msc_cl or all*, and *not the other CL PO version, except PO 2024
§ 30*. Checks: on the real corpus the payload filter selects exactly the chunks the
rules allow (20 combinations of enrollment, switch, program and evaluation date,
[`tests/test_vector_store.py`](tests/test_vector_store.py), runs in CI); with real
vectors, Qdrant returns the same top 20 in the same order as brute force for all
348 question rows ([`scripts/check_qdrant.py`](scripts/check_qdrant.py); scores differ
by < 1e-6). At 561 chunks numpy is faster (0.25 ms vs. 8 ms per query); the embedded
mode searches exhaustively and ignores payload indexes, so nothing here says how a
Qdrant server's HNSW index would do. Qdrant is here for filters as data and for
growth, not for speed.

**Source tiers: a null result.** The error analysis had the student guide and the
exam-office FAQ ranked first for 43 % of the misses. A rule fixed before running it
(at most 1 non-regulation passage in the top 5, at most 2 in the top 10,
`retrieval.tier_cap`) changes little: Recall@5 0.789 → 0.802, Recall@10 0.865 → 0.857
(dev: 0.515 → 0.545 / unchanged). The answer model reads 10 passages, so the cap is
not used. The crowding had mostly been fixed by r2 already — the guide is English,
and English questions matched it; scored against the German translation, the
statute moves up:

| retrieval (test) | share of top-5 slots not binding regulation | ranked first |
|---|---|---|
| r1: reranker scores with the question as asked | 42 % | 39 % |
| r2: reranker scores with the German translation | 21 % | 17 % |
| r2 + tier cap | 12 % | 17 % |

How answers handle tiers is left to the prompt (binding regulation > exam-office page
> guide; follow the regulation and point out the contradiction). Test split, r2:

| answers (test, r2) | nano | mini | gpt-5.4 |
|---|---|---|---|
| version questions: cite only the applicable PO (refusals count as failures) | 61 % | 82 % | 88 % |
| — among answered version questions | 100 % | 100 % | 100 % |
| source conflicts: answer follows the binding PO | 83 % | 100 % | 100 % |
| source conflicts: names the guide / outdated rule (keywords, spot-read) | 78 % | 89 % | 100 % |

The 100 % for answered version questions is by construction: the version filter
removes the other PO before retrieval, so the model never sees it. The plan's target
(≥ 80 % for version and source-conflict questions) is met by mini and gpt-5.4.

## Holdout: real questions the system had never seen

Several design choices above were made after looking at test results (program
filter, r2). To check the final system on questions that influenced nothing, a
second set of real questions was taken from the program's WhatsApp groups: 436
messages never used before were screened, **20 answerable and 20 refusal
questions** kept (original wording, names replaced), gold labelled from the corpus
without running the system, reviewed by the author as a whole, and frozen before
any answer existed — the questions stay private; their SHA-256 is committed in
[`data/eval/holdout_v1.sha256.json`](data/eval/holdout_v1.sha256.json) (tag
`holdout-v1`). The frozen system (r2, gpt-5.4-mini) was then run once.

| | holdout (real, unseen) | test: synthetic | test: WhatsApp |
|---|---|---|---|
| right main conclusion (judge v1) | **75 %** (15/20; 95 % CI 53–89 %) | 89 % | 67 % |
| gold passage cited (answered) | 82 % | — | — |
| real refusal questions refused | 90 % (18/20) | — | — |
| false refusals | 3/20, all with the gold passage not retrieved | — | — |

The holdout lands between the synthetic and the WhatsApp test questions, so the
test numbers do not look badly inflated — but 20 questions leave a wide interval.

Two things only real questions showed:

- **Azure's content filter** refused to translate two questions as "self-harm,
  medium" — a student asking whether one can hand in a blank exam when it feels
  overwhelming, and one asking for an extension after weeks of illness. The first
  run crashed on them. Filtered calls now raise `ContentFiltered`; a filtered
  translation falls back to the question as asked, a filtered answer is recorded as
  not answered and reported separately (only the error path changed; the frozen
  questions did not). Here the answers themselves were not filtered.
- **Two refusal labels were wrong.** For two "refusal" questions (auditing a course
  without an exam; re-registering for an exam) the student guide partly answers
  them ("course registration is not binding"); the labelling had searched the PO and
  the exam-office page but missed the guide. The frozen labels stay as they are;
  without these two, real refusals were refused 18 of 18.

## Agent and MCP server (W6–W7)

```bash
python src/modules.py 2017                       # module table of PO 2017 (SQLite)
python src/agent.py ask "Ich habe 2023 angefangen. Welche Pflichtmodule muss ich machen?" --enrolled 2023-10
python src/agent.py run --split test --type multi_step
python src/eval_answer.py --split test --agent --type multi_step
python scripts/check_mcp.py                      # start the MCP server as a client would, call all tools
```

**Tools.** The PDF text of the Anlage loses the semester columns, so the module
tables of both PO versions were copied by hand into [`data/modules.csv`](data/modules.csv)
(PDF page in every row; a test checks the totals against § 5 Abs. 2: 36 / 27 ECTS
compulsory, 51 / 60 elective, 120 overall) and loaded into SQLite. Three tools, the
LLM never writes SQL:

| tool | what it does |
|---|---|
| `search_regulations(query, po_version)` | version + program filter as in the pipeline, BGE-M3 top 20 → reranker, 5 passages; the agent writes German queries, so the reranker scores German against German (as in r2) |
| `get_applicable_po(enrollment_date, switched_to_new_po)` | the § 30 rules from `src/versions.py`, no LLM |
| `get_modules(po_version, module, category)` | module table: compulsory / elective, semesters, assessment, ECTS, totals (parameterised SQL) |

**Agent** ([`src/agent.py`](src/agent.py)): LangGraph's prebuilt ReAct agent with
gpt-5.4-mini, these three tools and nothing else, at most 5 rounds of tool calls,
and a final structured answer whose citations name chunk ids (a citation must be a
chunk a tool returned in that run). Every question writes a JSONL trace: each tool
call with its arguments, the chunk ids it returned, tokens, cost and seconds per
step. Instead of Langfuse (planned, but its server stack does not fit next to two
models on an 8 GB machine), these traces are the observability layer.

**Agent vs. one-shot** on the 21 multi-step test questions × zh / en / de (63 rows;
one-shot = r2 retrieval with 10 passages; same model; judge v1):

| | one-shot (r2) | agent |
|---|---|---|
| right main conclusion (end to end) | 84.1 % | 84.1 % |
| every needed Absatz cited | 54 % | 56 % |
| answered with a wrong main conclusion | 9 of 62 | **3 of 56** |
| refused | 1 | 7 |
| tool calls per question | — | 2.1 (never hit the limit) |
| citations of chunks no tool returned | — | 0 |
| cost per question | $0.0040 | $0.0050 |
| latency p50 (local, 8 GB Mac) | 3 s | 19 s |

**The agent does not win.** Same end-to-end accuracy (5 questions each way), but a
different behaviour: it refuses more and answers wrongly less often, at +25 % cost
and about 6× the latency. 63 rows support a case study, not a significance claim
(exact McNemar per language: all p ≥ 0.5).

**Where it fails, from the traces.** Of the 63 runs, 35 cite every needed Absatz; 12
find only part of the evidence (31 of all runs searched only once); 9 retrieve
everything but leave one Absatz uncited; 7 refuse although the evidence was
returned. Example q010 ("I'm sick on the day of the exam and can't go. What do I
need to do?"): one German search found § 17 Abs. 1–3, the agent answered, and the
second piece — how to withdraw in C@MPUS — sits on the *English* exam-office page,
which a German statute-style query does not reach. The instruction that helps the
reranker on statutes hides the procedural page.

**A bug the first run exposed:** LangGraph produces the structured final answer in a
separate LLM call that does not see the agent's system prompt, so 8 of 21 English
questions were answered in German (the tool results are German). The fix passes the
full instructions to that step (`response_format=(prompt, schema)`); the first run
is kept in `results/answers/` (language 87 % → 95 % after the fix).

**On an 8 GB Mac**: BGE-M3 and the reranker must be loaded in the main thread
(loading inside LangGraph's tool threads fails), BGE-M3 runs in float16 for queries
(same top-20 set as float32 for 86 of 90 queries), and the warm-up must bypass the
reranker's score cache — a cached warm-up computed nothing, so the first real search
ran cold for 17–24 s. About 6–9 s per question after a 40 s start.

**MCP server** ([`src/mcp_server.py`](src/mcp_server.py)): the same three functions as
read-only MCP tools (official Python SDK, stdio), so Claude Desktop or any MCP client
can query the regulations with the evaluated filters and data.
[`scripts/check_mcp.py`](scripts/check_mcp.py) starts it as a client would and calls
every tool. Claude Desktop entry:

```json
"mcpServers": {"stuttgart-cl-regulations": {
  "command": "/path/to/python3", "args": ["/path/to/repo/src/mcp_server.py"]}}
```

## Findings so far

- **The table of contents is not reliable.** The 2024 PO's TOC still lists
  "§ 23 Praktikum [entfällt]", but the body has a new "§ 23 Optional Research
  Project CL" (same pattern in the B.Sc. PO, § 9). Titles are taken from the body;
  the parser reports every TOC/body mismatch.
- **2017 → 2024 differences**: compulsory modules 27 → 36 ECTS (new compulsory
  "Introduction to Deep Learning for Speech and Text Processing"), electives
  60 → 51 ECTS with a cap of 12 ECTS from "Linguistics" (§ 5), thesis supervisors
  must belong to the CL teaching unit (§ 24 Abs. 2), new § 23, transition rules
  (§ 30). 100 of the 114 shared Absätze are identical, so retrieval filters by the
  applicable version first.
- **Vocabulary gap.** The guide says "Two failed modules can be dropped!"; the PO
  says "noch nicht bestandenes Wahlmodul … gewechselt werden" (§ 5 Abs. 5).
- **Outdated unofficial source.** The guide says exams can be dropped until the day
  before (a WiSe 2020/21 Corona rule) and omits that the 7-day no-reason withdrawal
  does not apply to resits (§ 17 Abs. 1 Satz 4).

## Roadmap

- **v0.1** (this release): corpus, evaluation set v1, retrieval comparison, error
  analysis, program filter, reranker.
- **W4** (done): cited answers with refusal, closed-book control, LLM judge with a
  human check, retrieval r2, model-size comparison (nano / mini / full).
- **W5** (done): Qdrant with payload filters (identical to brute force), source-tier
  rule (null result, reported), version / source-conflict answer metrics.
- **W6–W7** (done): module table in SQLite, three tools, LangGraph agent with JSONL
  traces, agent vs. one-shot on multi-step questions (a tie, with fewer wrong
  answers and more refusals), MCP server.
- **Next**: FastAPI + Docker, German introduction, demo; Azure deployment.

## License

Code: MIT (see [LICENSE](LICENSE)). The regulations are documents of the University
of Stuttgart; they are not redistributed here, `scripts/download_sources.py`
fetches them from the official URLs.
