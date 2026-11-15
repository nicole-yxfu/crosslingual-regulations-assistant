# Cross-lingual Regulations Assistant

> Work in progress. Questions in Chinese or English, answers grounded in German
> university examination regulations (Prüfungsordnungen), with § / Abs. citations.

Example: *"挂科了能补考几次？"* → answer in Chinese, citing
`§ 19 Abs. 2 PO M.Sc. CL 2024` with the German original text.

## Corpus

Public documents of the University of Stuttgart, listed with metadata in
[`data/sources.json`](data/sources.json). The PDFs are not committed; fetch them with
the download script.

| doc_id | role | |
|---|---|---|
| `po_msc_cl_2024` | current version | PO M.Sc. Computational Linguistics, 18.07.2024 (Amtl. Bek. 41/2024) |
| `po_msc_cl_2017` | old version | PO M.Sc. Computational Linguistics, 03.08.2017 (56/2017); repealed 2024-10-01 |
| `po_msc_cl_2017_en` | reference only | English indicative translation of the 2017 PO |
| `mhb_msc_cl_2017_sose2018` | tables | Modulhandbuch 976-2017, SoSe 2018 |
| `po_bsc_cl_2025` | distractor | PO B.Sc. Computerlinguistik, 15.07.2025 (29/2025) |
| `po_msc_inf_se_2022` | distractor | PO M.Sc. Informatik / Software Engineering, 01.07.2022 (37/2022) |

The distractors share the same § template as the target PO, so the retriever
can find the right § of the *wrong* program — a realistic failure mode.

## Pipeline so far

```bash
pip install -r requirements.txt
python scripts/download_sources.py   # -> data/raw/*.pdf (+ checksums.json)
python src/parse_po.py               # -> data/processed/po_chunks.jsonl
python -m unittest discover -s tests -v
```

**Chunking = one Absatz per chunk** (or one § without numbered Absätze), so every
chunk has a legal citation. Headings are only accepted in sequence (§ 1, § 2, …),
which keeps in-text references like "§ 10 Abs. 5 entsprechend." from being split
on. Current output: 492 chunks from 4 POs, every § found.

Findings from parsing:

- **The table of contents is not reliable.** The 2024 PO's TOC still lists
  "§ 23 Praktikum [entfällt]", but the body has a new "§ 23 Optional Research
  Project CL" (same pattern in the B.Sc. PO, § 9). Titles are taken from the body;
  the parser reports every TOC/body mismatch.
- **2017 → 2024 differences** (14 of 114 shared Absätze changed, most trivially):
  elective credits 60 → 51 ECTS plus a new cap of 12 ECTS from the "Linguistics"
  catalogue (§ 5 Abs. 3), thesis supervisors must belong to the CL teaching unit
  (§ 24 Abs. 2), new § 23, new transition rules (§ 30). These are the test cases
  for version handling.

## Roadmap

1. ✅ Corpus + § / Abs. chunking
2. Evaluation set (zh / en / de versions of each question, gold = chunk IDs) and
   retrieval comparison: BM25 floor · BGE-M3 cross-lingual · translate→BM25 ·
   glossary-aware translation · RRF fusion — Recall@5 per question language
3. Generation with citations, language consistency, terminology accuracy, refusal
4. Version / permission filtering, table QA, feedback log, FastAPI + Docker
5. Demo, results, optional agent (RAG + read-only SQL over the module table)
