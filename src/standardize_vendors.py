
# ============================================================
#                  BATCH 16 - TASK 6
#       FUZZY STRING MATCHING & ENTITY STANDARDIZATION
# ============================================================
# Author       : Shiny Alina W
# Date         : 22-12-2026
# Language     : Python
# Database     : PostgreSQL
# Libraries    : Pandas, RapidFuzz, SQLAlchemy
# ============================================================


# ------------------------------------------------------------
# OBJECTIVE
# ------------------------------------------------------------
# To develop a configuration-driven Python application that
# standardizes inconsistent vendor names in pharmaceutical
# invoices using string normalization and fuzzy string matching.
#
# The application compares raw vendor names with master vendor
# records, calculates similarity scores using RapidFuzz, and
# automatically accepts matches scoring 85% or above.
#
# Low-confidence matches are exported for manual review, while
# standardized invoice records are stored in PostgreSQL.


# ------------------------------------------------------------
# PSEUDOCODE
# ------------------------------------------------------------
# START
#
# 1. Import the required Python libraries.
# 2. Read database credentials, file paths, and matching
#    threshold from the external configuration file.
# 3. Configure logging.
# 4. Define a function to normalize vendor names:
#       - Convert names to lowercase.
#       - Replace common abbreviations.
#       - Remove legal company suffixes.
#       - Remove punctuation and extra spaces.
# 5. Connect to PostgreSQL.
# 6. Read the master vendor CSV file.
# 7. Normalize master vendor names and store their IDs.
# 8. Read raw vendor invoice records.
# 9. FOR each invoice:
#       - Normalize the raw vendor name.
#       - Check for an exact match.
#       - If no exact match exists, use RapidFuzz.
#       - Calculate the similarity score.
#       - If score >= 85, accept the match.
#       - Otherwise, send it for manual review.
# 10. Export manual review records into a CSV file.
# 11. Execute the SQL script to create the staging table.
# 12. Clear previous staging records.
# 13. Insert standardized records into PostgreSQL.
# 14. Log processing statistics.
# 15. Close the database connection.
#
# END


# ============================================================
#                  PYTHON IMPLEMENTATION
# ============================================================


# ------------------------------------------------------------
# 1. IMPORT REQUIRED LIBRARIES
# ------------------------------------------------------------

import re
import sys
import logging
import configparser
from pathlib import Path

import pandas as pd
from rapidfuzz import process, fuzz
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


# ------------------------------------------------------------
# 2. PROJECT PATH AND CONFIGURATION
# ------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

config = configparser.ConfigParser()
config_file = BASE_DIR / "config" / "settings.ini"

if not config.read(config_file):
    raise FileNotFoundError(
        f"Configuration file not found: {config_file}"
    )

for section in ["database", "paths", "matching"]:
    if not config.has_section(section):
        raise ValueError(
            f"Missing [{section}] section in settings.ini"
        )

db_config = config["database"]
path_config = config["paths"]

master_file = BASE_DIR / path_config["master_vendors_csv"]
invoice_file = BASE_DIR / path_config["raw_invoices_csv"]
sql_file = BASE_DIR / path_config["sql_init_file"]
review_file = BASE_DIR / path_config["manual_review_csv"]
log_file = BASE_DIR / path_config["log_file"]

threshold = config.getfloat(
    "matching",
    "auto_match_threshold"
)

if not 0 <= threshold <= 100:
    raise ValueError("Matching threshold must be between 0 and 100.")


# ------------------------------------------------------------
# 3. CONFIGURE LOGGING
# ------------------------------------------------------------

log_file.parent.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ],
    force=True
)

logger = logging.getLogger(__name__)


# ------------------------------------------------------------
# 4. NORMALIZE VENDOR NAMES
# ------------------------------------------------------------

def normalize_vendor_name(name):

    name = str(name).lower().strip()

    # Replace common abbreviations
    name = re.sub(r"\bpharma\b", "pharmaceuticals", name)
    name = re.sub(r"\bres\b", "research", name)

    # Remove legal company suffixes
    legal_suffixes = (
        r"\b(pvt|private|ltd|limited|inc|incorporated|"
        r"llc|llp|corp|corporation|ag|gmbh)\b"
    )

    name = re.sub(legal_suffixes, "", name)

    # Remove punctuation and extra spaces
    name = re.sub(r"[^a-z0-9\s]", " ", name)
    name = re.sub(r"\s+", " ", name)

    return name.strip()


# ------------------------------------------------------------
# 5. CONNECT TO POSTGRESQL
# ------------------------------------------------------------

database_url = URL.create(
    drivername="postgresql+psycopg2",
    username=db_config["user"],
    password=db_config["password"],
    host=db_config["host"],
    port=db_config.getint("port"),
    database=db_config["dbname"]
)

engine = create_engine(database_url)


# ------------------------------------------------------------
# 6. LOAD MASTER VENDOR DATA
# ------------------------------------------------------------

master_df = pd.read_csv(master_file)

required_master_columns = [
    "vendor_id",
    "vendor_name"
]

if not all(
    column in master_df.columns
    for column in required_master_columns
):
    raise ValueError("Master vendor CSV has missing columns.")

master_vendors = {}

for _, row in master_df.iterrows():

    clean_name = normalize_vendor_name(row["vendor_name"])

    if clean_name:
        master_vendors[clean_name] = (
            row["vendor_id"],
            row["vendor_name"]
        )

if not master_vendors:
    raise ValueError("No master vendor records found.")

logger.info(
    "Master vendors loaded: %s",
    len(master_vendors)
)


# ------------------------------------------------------------
# 7. LOAD RAW INVOICE DATA
# ------------------------------------------------------------

invoice_df = pd.read_csv(invoice_file)

required_invoice_columns = [
    "invoice_id",
    "raw_vendor_name",
    "invoice_amount_usd",
    "invoice_date"
]

if not all(
    column in invoice_df.columns
    for column in required_invoice_columns
):
    raise ValueError("Raw invoice CSV has missing columns.")

standardized_records = []
manual_review_records = []


# ------------------------------------------------------------
# 8. PERFORM EXACT AND FUZZY MATCHING
# ------------------------------------------------------------

for _, invoice in invoice_df.iterrows():

    raw_name = invoice["raw_vendor_name"]
    clean_name = normalize_vendor_name(raw_name)

    if not clean_name:
        logger.warning(
            "Empty vendor name in invoice: %s",
            invoice["invoice_id"]
        )
        continue

    # Check for exact match
    if clean_name in master_vendors:

        vendor_id, vendor_name = master_vendors[clean_name]

        score = 100.0
        method = "EXACT"

    else:

        # Find the closest vendor using RapidFuzz
        result = process.extractOne(
            clean_name,
            list(master_vendors.keys()),
            scorer=fuzz.token_sort_ratio
        )

        if result is None:

            logger.warning(
                "No matching candidate for invoice: %s",
                invoice["invoice_id"]
            )
            continue

        closest_name, score, _ = result

        score = round(score, 2)

        vendor_id, vendor_name = master_vendors[closest_name]

        method = "FUZZY"

    # Accept matches meeting the threshold
    if score >= threshold:

        standardized_records.append({

            "invoice_id": invoice["invoice_id"],

            "raw_vendor_name": raw_name,

            "matched_vendor_id": vendor_id,

            "matched_vendor_name": vendor_name,

            "similarity_score": score,

            "match_method": method,

            "invoice_amount_usd": invoice["invoice_amount_usd"],

            "invoice_date": pd.to_datetime(
                invoice["invoice_date"],
                errors="raise"
            ).date()
        })

    # Send low-confidence matches for manual review
    else:

        manual_review_records.append({

            "invoice_id": invoice["invoice_id"],

            "raw_vendor_name": raw_name,

            "invoice_amount_usd": invoice["invoice_amount_usd"],

            "invoice_date": invoice["invoice_date"],

            "closest_vendor_id": vendor_id,

            "closest_vendor_name": vendor_name,

            "similarity_score": score,

            "match_method": "MANUAL_REVIEW"
        })


# ------------------------------------------------------------
# 9. EXPORT MANUAL REVIEW RECORDS
# ------------------------------------------------------------

review_file.parent.mkdir(parents=True, exist_ok=True)

review_columns = [
    "invoice_id",
    "raw_vendor_name",
    "invoice_amount_usd",
    "invoice_date",
    "closest_vendor_id",
    "closest_vendor_name",
    "similarity_score",
    "match_method"
]

review_df = pd.DataFrame(
    manual_review_records,
    columns=review_columns
)

review_df.to_csv(
    review_file,
    index=False
)

logger.info(
    "Manual review CSV created: %s",
    review_file
)


# ------------------------------------------------------------
# 10. CREATE TABLE AND LOAD STANDARDIZED DATA
# ------------------------------------------------------------

sql_script = sql_file.read_text(encoding="utf-8")

with engine.begin() as connection:

    # Create the PostgreSQL staging table
    connection.exec_driver_sql(sql_script)

    # Clear records from previous executions
    connection.execute(
        text(
            "DELETE FROM public.stg_standardized_vendor_invoices"
        )
    )

    # Insert newly standardized records
    if standardized_records:

        output_df = pd.DataFrame(standardized_records)

        output_df.to_sql(
            name="stg_standardized_vendor_invoices",
            con=connection,
            schema="public",
            if_exists="append",
            index=False
        )


# ------------------------------------------------------------
# 11. GENERATE PROCESSING SUMMARY
# ------------------------------------------------------------

exact_count = sum(
    1 for row in standardized_records
    if row["match_method"] == "EXACT"
)

fuzzy_count = sum(
    1 for row in standardized_records
    if row["match_method"] == "FUZZY"
)

manual_count = len(manual_review_records)

logger.info("========================================")
logger.info("VENDOR STANDARDIZATION SUMMARY")
logger.info("========================================")

logger.info(
    "Total invoices processed: %s",
    len(invoice_df)
)

logger.info(
    "Exact matches: %s",
    exact_count
)

logger.info(
    "Fuzzy matches: %s",
    fuzzy_count
)

logger.info(
    "Manual review records: %s",
    manual_count
)

logger.info(
    "Standardized records stored: %s",
    len(standardized_records)
)

logger.info(
    "Standardization completed successfully."
)

engine.dispose()


# ============================================================
#                    END OF TASK 6
# ============================================================
