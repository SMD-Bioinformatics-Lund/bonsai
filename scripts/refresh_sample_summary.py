#!/usr/bin/env python3
"""Preview or refresh analysis summaries for a supplied list of samples."""

import argparse
import asyncio
import json
from pathlib import Path

from bonsai_api.crud.analysis_summary import (
    preview_analysis_summaries,
    refresh_analysis_summaries,
)
from bonsai_api.db.utils import get_db_connection
from pymongo.errors import PyMongoError

BATCH_SIZE = 500


async def run(sample_ids: list[str], *, apply: bool) -> None:
    totals = {"matched": 0, "missing": 0, "would_update": 0, "updated": 0}
    async with get_db_connection() as db:
        for offset in range(0, len(sample_ids), BATCH_SIZE):
            batch = sample_ids[offset : offset + BATCH_SIZE]
            rows = {
                row["sample_id"]: row
                for row in await preview_analysis_summaries(db, batch)
            }
            for position, sample_id in enumerate(batch, start=offset + 1):
                if (row := rows.get(sample_id)) is None:
                    totals["missing"] += 1
                    print(json.dumps({"sample": position, "status": "missing"}))
                    continue
                totals["matched"] += 1
                changed = row["before"] != row["after"]
                totals["would_update"] += changed
                print(
                    json.dumps(
                        {
                            "sample": position,
                            "changed": changed,
                            "before": row["before"],
                            "after": row["after"],
                            "sources": row["sources"],
                        }
                    )
                )
            if apply:
                # The update calculates from the current reports inside MongoDB.
                result = await refresh_analysis_summaries(db, batch)
                totals["updated"] += result.modified_count
    print(json.dumps({"mode": "apply" if apply else "preview", **totals}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ids-file", type=Path, required=True, help="One Bonsai sample ID per line"
    )
    parser.add_argument(
        "--apply", action="store_true", help="Save the recalculated summaries"
    )
    args = parser.parse_args()

    try:
        lines = args.ids_file.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        parser.error("Could not read the sample ID file as UTF-8.")
    sample_ids = list(dict.fromkeys(line.strip() for line in lines if line.strip()))
    if not sample_ids:
        parser.error("Provide at least one sample ID.")
    try:
        asyncio.run(run(sample_ids, apply=args.apply))
    except PyMongoError as exc:
        parser.exit(1, f"Summary refresh failed ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()
