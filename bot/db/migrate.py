import sqlite3
from pathlib import Path


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Open (and create) the database. Rows behave like dicts, foreign keys are on."""
    path = Path(db_path)
    if path.parent and str(path.parent) not in ("", "."):
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# CREATE TABLE IF NOT EXISTS leaves an existing table as it is, so columns added after the first release
# are applied here with ALTER TABLE: (table, column, definition). New tables go to schema.sql.
ADDED_COLUMNS = (
    ("products", "photo_file_id", "TEXT"),
    ("orders", "delivery_type", "TEXT NOT NULL DEFAULT 'pickup'"),
    ("orders", "address", "TEXT NOT NULL DEFAULT ''"),
    ("orders", "delivery_fee_kop", "INTEGER NOT NULL DEFAULT 0"),
)


def migrate(conn: sqlite3.Connection) -> None:
    """Apply schema.sql, then add the missing columns. Safe to run on every start, data is kept."""
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema)
    for table, column, definition in ADDED_COLUMNS:
        if column not in {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    conn.commit()
