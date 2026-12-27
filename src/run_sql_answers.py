"""Execute all 12 SQL queries in sql/12_questions.sql against zippto.db."""

import sqlite3
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "zippto.db"
SQL_PATH = BASE_DIR / "sql" / "12_questions.sql"


def run_all_queries():
    sql_text = SQL_PATH.read_text(encoding="utf-8")
    # Split on semicolon followed by newline
    blocks = [b.strip() for b in sql_text.split(";") if b.strip()]
    with sqlite3.connect(DB_PATH) as conn:
        for i, block in enumerate(blocks, 1):
            lines = [ln for ln in block.splitlines() if ln.strip()]
            header = next((ln for ln in lines if ln.startswith("-- Q")), f"-- Query {i}")
            print(f"\n{header}")
            df = pd.read_sql_query(block, conn)
            print(df.to_string(index=False))


if __name__ == "__main__":
    run_all_queries()
