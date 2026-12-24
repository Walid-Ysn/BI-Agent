from __future__ import annotations

import os
from pathlib import Path

from app.local_data import DEFAULT_DATA_DIR, DEFAULT_MART_PATH, build_local_mart


def main() -> int:
    data_dir = Path(os.getenv("LOCAL_DATA_DIR", DEFAULT_DATA_DIR))
    mart_path = Path(os.getenv("LOCAL_MART_PATH", DEFAULT_MART_PATH))
    try:
        row_count = build_local_mart(data_dir, mart_path)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Import local impossible : {exc}")
        return 1

    print(f"Datamart local créé : {mart_path.resolve()}")
    print(f"{row_count} lignes d'articles importées depuis les CSV Olist.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
