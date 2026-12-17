"""Export a capture or tutor database to CSV files, one per table (P1).

    python scripts/export_logs.py <db> <folder> [--full]

`--full` also writes the prompts and raw outputs in `llm_calls`. Embeddings are never written.
See core/export.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.export import INDEX_FILE, export_db


def main(argv: list[str]) -> int:
    args = [a for a in argv if a != "--full"]
    if len(args) != 2 or any(a.startswith("-") for a in args):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        tables = export_db(args[0], args[1], full="--full" in argv)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"Wrote {len(tables)} tables to {args[1]} ({sum(t.rows for t in tables)} rows; index in {INDEX_FILE}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
