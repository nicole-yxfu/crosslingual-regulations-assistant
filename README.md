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
| `po_msc_cl_2017` | regulation | old version | PO M.Sc. Computational Linguistics, 03.08.2017 (56/2017), 2017-10-01 – 2024-09-30 |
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

## Evaluation set (in progress)

Format, rules and validator: [`src/eval_questions.py`](src/eval_questions.py);
five annotated examples in [`data/eval/examples.jsonl`](data/eval/examples.jsonl).
Each question exists in zh / en / de (same `qid`), has gold chunk IDs, a
`gold_match` rule (`any`, or `all` for multi-step questions), an optional
`enrollment_date` for version-dependent questions, and a `source`
(`synthetic` = drafted by Claude and reviewed by hand, or `whatsapp_group` = asked
by students in the program's WhatsApp group, anonymised) that is reported
separately in every result. The raw chat export stays local and is never committed.

```bash
python src/eval_questions.py find Wahlmodul gewechselt         # look up gold chunk ids
python src/eval_questions.py validate data/eval/questions_v0.jsonl
python src/eval_questions.py overlap data/eval/questions_v0.jsonl   # words shared with the gold text
```

The German questions are colloquial paraphrases, not translations: statute terms
(Wahlmodul, Prüfungsausschuss, Rücktritt, Wiederholungsprüfung, …) are avoided so
that German retrieval is not made artificially easy. `overlap` reports, per
language, how many of a question's content words also occur in its gold chunks.

Glossary: [`data/glossary.csv`](data/glossary.csv) — 55 de / en / zh terms. The
`en_official` column is copied from the university's English translation (a test
checks every entry really occurs there); `en_student` / `zh_student` hold the words
students actually use ("drop a failed module", "挂科").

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

See the project plan. W1 (this week): sources ✅ · guide + exam-office parsing ✅ ·
question format + validator ✅ · glossary draft ✅ (needs review) · BGE-M3 ✅ ·
evaluation set v0 (~60 questions) — next.
