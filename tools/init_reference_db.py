"""Create a fresh local SQLite reference database; never open an existing file."""
import argparse
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = (
    ROOT / "migrations/0001_reference_baseline.sql",
    ROOT / "migrations/0032_public_launch.sql",
    ROOT / "weekly_summary.sql",
)


def initialize(path: Path, gaming36: bool = False) -> None:
    # Read all migration inputs before creating any file.
    script = "\n".join(p.read_text(encoding="utf-8") for p in MIGRATIONS)
    # Exclusive creation: existing database, symlink or directory is refused.
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        conn = sqlite3.connect(path)
        try:
            conn.executescript("BEGIN IMMEDIATE;\n" + script + "\nCOMMIT;")
            if gaming36:
                conn.executescript((ROOT / "migrations/0036_gaming_hub.sql").read_text(encoding="utf-8"))
            if conn.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise RuntimeError("SQLite integrity check failed")
        finally:
            conn.close()
    except BaseException:
        path.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="New local SQLite file (must not exist)")
    parser.add_argument("--gaming36", action="store_true", help="Include the additive 3.6 schema in a new reference file")
    args = parser.parse_args()
    try:
        initialize(args.path, gaming36=args.gaming36)
    except FileExistsError:
        parser.error("Refusing to overwrite an existing path")
    print(f"Created reference database: {args.path}")


if __name__ == "__main__":
    main()
