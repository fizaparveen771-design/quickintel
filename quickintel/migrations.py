"""Apply numbered PostgreSQL migrations and verify their checksums."""

import hashlib
import re
from pathlib import Path

from sqlalchemy import text

from .prepare import require


MIGRATION_DIRECTORY = Path(__file__).resolve().parents[1] / "sql" / "migrations"
MIGRATION_LOCK = 844930251


def apply_migrations(connection):
    connection.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": MIGRATION_LOCK})
    connection.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS quickintel")
    connection.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS quickintel.schema_migrations (
            version integer PRIMARY KEY,
            filename text NOT NULL,
            checksum text NOT NULL,
            applied_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    files = {}
    for path in sorted(MIGRATION_DIRECTORY.glob("*.sql")):
        match = re.fullmatch(r"(\d{3,})_[a-z0-9_]+\.sql", path.name)
        require(match is not None, f"Invalid migration filename: {path.name}")
        version = int(match[1])
        require(version > 0 and version not in files, f"Invalid or repeated migration version: {version}")
        files[version] = path
    require(files, "No SQL migrations found")
    recorded = {row.version: (row.filename, row.checksum) for row in connection.exec_driver_sql(
        "SELECT version, filename, checksum FROM quickintel.schema_migrations"
    )}
    versions = sorted(files)
    require(sorted(recorded) == versions[:len(recorded)],
            "The database migration history does not match the local version sequence.")
    applied = []
    for version in versions:
        path = files[version]
        # Normalize line endings so the hash also works for Windows Git checkouts.
        sql = path.read_text(encoding="utf-8")
        checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        if version in recorded:
            require(recorded[version] == (path.name, checksum), f"Applied migration {version} has changed.")
            continue
        connection.exec_driver_sql(sql)
        connection.execute(text("""
            INSERT INTO quickintel.schema_migrations (version, filename, checksum)
            VALUES (:version, :filename, :checksum)
        """), {"version": version, "filename": path.name, "checksum": checksum})
        applied.append(path.name)
    return applied
