import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import sys


def backup_sqlite_wal(source_db: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest_path = backup_dir / f"telemetry_{stamp}.db"

    src = sqlite3.connect(str(source_db))
    dst = sqlite3.connect(str(dest_path))
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()
    return dest_path


if __name__ == "__main__":
    src_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/state/telemetry.db")
    out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("data/backups")
    created = backup_sqlite_wal(src_path, out_dir)
    print(f"Backup created: {created}")