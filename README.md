# Cross-lingual Regulations Assistant

> Work in progress. Questions in Chinese or English, answers grounded in German
> university examination regulations (Prüfungsordnungen), with § / Abs. citations.

Example: *"挂科了能补考几次？"* → answer in Chinese, citing
`§ 19 Abs. 2 PO M.Sc. CL 2024` with the German original text.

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

## Pipeline so far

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
  (no stemming: the floor) and BGE-M3 dense retrieval (embeddings cached).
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
  unreviewed drafts. Until the set is frozen, only the five examples are run.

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

See the project plan. W1: sources ✅ · guide + exam-office parsing ✅ · question
format + validator ✅ · evaluation set v0, 92 questions × zh/en/de ✅ (needs review)
· glossary draft ✅ (needs review) · BGE-M3 ✅. W2: freeze the evaluation set, then
BM25 and BGE-M3 baselines (harness ✅, run on the examples only so far).
