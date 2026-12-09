# Asking questions of public health data in plain English: how far can an LLM be trusted?

> **Status: work in progress.** The data pipeline and semantic layer are complete. The question set and the model evaluation are being built.

## The question

Can a free large language model answer business questions about Queensland's public dental waiting lists correctly, by writing SQL? And how much does a documented semantic layer improve its accuracy compared with giving it the database schema alone?

The evaluation will compare two models (Gemini and an open-weight model served by Groq) against a hand-written set of questions with known correct answers, including trap questions and questions the data cannot answer.

## Done so far

**Data pipeline (medallion architecture, DuckDB)**
- `01_download.py` downloads all Queensland Health public dental waiting list releases from the open data portal (36 files, July 2021 to June 2026). New releases are picked up automatically.
- `02_load_bronze.py` loads every file into a bronze table, handling a schema change introduced in the 2026 files, and keeps the source file for every row.
- `03_build_silver.py` types, standardises and flags the data using reference tables in `ref/`.
- `04_build_gold.py` builds a star schema: two dimensions and two fact tables, with the business measures calculated once.
- `05_test_data.py` runs 15 data quality tests (errors stop the pipeline, warnings are reported).

**Semantic layer**
- `semantic/dictionary.yml` documents every gold table and column, the business rules (for example, waiting counts are snapshots and must not be added across dates) and what the data cannot answer.
- `06_build_context.py` generates the two contexts the models will receive: schema only (`context/schema_v1.md`) and schema plus documentation (`context/schema_v2.md`). It fails if any column is undocumented.

## Issues found in the source data

Documented in [notes_data_exploration.md](notes_data_exploration.md). The main ones:
- The 2026 files changed format: renamed columns, a new column and a renamed data sheet.
- General anaesthetic waiting lists are absent from the 2026 files.
- The published "% within recommended time" is wrong in most rows of two releases (April and May 2022). The pipeline recalculates it from the underlying counts instead of using the published figure.

## Next

1. Golden set of about 50 questions with their correct SQL.
2. Run both models with each context and log every attempt.
3. Measure execution accuracy, refusals on unanswerable questions and the effect of the semantic layer.

## Run it

Requires Python 3.11+.

    python -m pip install duckdb pandas openpyxl pyyaml
    python 01_download.py
    python 02_load_bronze.py
    python 03_build_silver.py
    python 04_build_gold.py
    python 05_test_data.py
    python 06_build_context.py

Data: Queensland Health, public dental waiting lists, data.qld.gov.au.
