# Task 6 – Fuzzy String Matching and Vendor Entity Standardization

## Project Overview
This project standardizes pharmaceutical vendor names from invoice records by matching them against a master vendor dataset.

It uses Python, RapidFuzz, Pandas, SQLAlchemy and PostgreSQL to identify exact and fuzzy matches and separate unmatched records for manual review.

## Technologies Used
- Python
- RapidFuzz
- Pandas
- PostgreSQL
- SQLAlchemy
- CSV

## Project Workflow
1. Load master vendor and raw invoice CSV files.
2. Normalize vendor names by removing unnecessary differences.
3. Perform exact and fuzzy string matching using RapidFuzz.
4. Store matched vendor records in PostgreSQL.
5. Export unmatched records for manual review.
6. Generate execution logs and a processing summary.

## Execution Summary
- Total invoices processed: 8
- Exact matches: 3
- Fuzzy matches: 3
- Manual review records: 2
- Standardized records stored: 6

## Project Outputs
- Standardized vendor invoice records in PostgreSQL.
- Manual review records in `output/manual_review_vendors.csv`.
- Execution logs in the logs folder.

## How to Run
1. Install dependencies using `pip install -r requirements.txt`.
2. Configure database credentials in `config/settings.ini`.
3. Execute:

```bash
python src/standardize_vendors.py
```

## Repository
GitHub: https://github.com/127010122-cyber/batch16-fuzzy-entity-matching