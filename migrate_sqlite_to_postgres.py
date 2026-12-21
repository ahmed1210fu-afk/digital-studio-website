"""One-time migration of the local DIGITAL STUDIO SQLite database to Neon."""
import os
import sqlite3
import sys
import psycopg
import deploy_app  # initializes the Neon schema using DATABASE_URL

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
SQLITE_PATH = os.environ.get("SQLITE_PATH", "data/company.db")

TABLES = [
    "admins",
    "requests",
    "messages",
    "audit",
    "admin_sessions",
    "security_events",
]

def main():
    if not DATABASE_URL:
        raise SystemExit("DATABASE_URL is not set in this terminal.")
    if not os.path.isfile(SQLITE_PATH):
        raise SystemExit(f"SQLite database not found: {SQLITE_PATH}")

    source = sqlite3.connect(SQLITE_PATH)
    source.row_factory = sqlite3.Row
    try:
        with psycopg.connect(DATABASE_URL) as target:
            with target.cursor() as cur:
                for table in TABLES:
                    cur.execute(f"SELECT COUNT(*) FROM {table}")
                    if cur.fetchone()[0] != 0:
                        raise SystemExit(
                            f"Destination table '{table}' is not empty. "
                            "Migration stopped to avoid overwriting data."
                        )

                for table in TABLES:
                    rows = source.execute(f"SELECT * FROM {table}").fetchall()
                    if not rows:
                        continue
                    columns = list(rows[0].keys())
                    col_sql = ", ".join(f'"{c}"' for c in columns)
                    placeholders = ", ".join(["%s"] * len(columns))
                    sql = f'INSERT INTO "{table}" ({col_sql}) VALUES ({placeholders})'
                    for row in rows:
                        cur.execute(sql, tuple(row[c] for c in columns))

                    if "id" in columns:
                        cur.execute(
                            "SELECT pg_get_serial_sequence(%s, 'id')",
                            (table,)
                        )
                        sequence = cur.fetchone()[0]
                        if sequence:
                            cur.execute(
                                "SELECT setval(%s, COALESCE((SELECT MAX(id) FROM "
                                f'"{table}"), 1), EXISTS(SELECT 1 FROM "{table}"))',
                                (sequence,)
                            )
            target.commit()
    finally:
        source.close()

    print("Migration completed. Keep your local SQLite backup unchanged.")

if __name__ == "__main__":
    main()
