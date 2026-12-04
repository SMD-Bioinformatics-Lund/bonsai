"""Store compact PVL and methicillin-resistance evidence from completed analyses."""

from typing import Any

from bonsai_api.db import Database

STAPHYLOCOCCUS_ASSAYS = ("saureus", "staphylococcus")
STAPHYLOCOCCUS_COLUMNS = ("pvl", "mrsa")
STAPHYLOCOCCUS_SUMMARY_KEY = "staphylococcus"
ANALYSIS_TYPES = ("amr", "virulence")


def summarize_staphylococcus(entry: dict[str, Any]) -> dict[str, bool] | None:
    """Return marker flags only for a completed AMR or virulence report."""
    analysis_type = entry.get("analysis_type")
    status = entry.get("status")
    if analysis_type not in ANALYSIS_TYPES or status not in ("parsed", "empty"):
        return None

    result = entry.get("result")
    genes = result.get("genes") if isinstance(result, dict) else None
    if not isinstance(genes, list):
        if status != "empty":
            return None
        genes = []

    symbols = [
        gene["gene_symbol"]
        for gene in genes
        if isinstance(gene, dict) and isinstance(gene.get("gene_symbol"), str)
    ]
    if analysis_type == "amr":
        return {
            "mec_detected": any(
                symbol.startswith(("mecA", "mecB", "mecC")) for symbol in symbols
            )
        }
    return {
        "luk_s_detected": any(symbol.startswith("lukS") for symbol in symbols),
        "luk_f_detected": any(symbol.startswith("lukF") for symbol in symbols),
    }


async def backfill_staphylococcus_summaries(
    db: Database, *, dry_run: bool = False
) -> dict[str, int]:
    """Populate missing evidence flags from results already stored on samples."""
    counts = {"pending": 0, "updated": 0, "conflicts": 0}
    collection = db.sample_collection
    cursor = collection.find(
        {
            "pipeline_runs.assay": {"$in": list(STAPHYLOCOCCUS_ASSAYS)},
            "element_type_result": {
                "$elemMatch": {
                    "analysis_type": {"$in": list(ANALYSIS_TYPES)},
                    f"summary.{STAPHYLOCOCCUS_SUMMARY_KEY}": None,
                    "$or": [
                        {"status": "empty"},
                        {"status": "parsed", "result.genes": {"$type": "array"}},
                    ],
                }
            },
        },
        {"element_type_result": 1},
    )
    async for sample in cursor:
        expected = {"_id": sample["_id"]}
        updates = {}
        for index, entry in enumerate(sample["element_type_result"]):
            if not isinstance(entry, dict):
                continue
            summary = entry.get("summary")
            if not isinstance(summary, dict):
                summary = {}
            if summary.get(STAPHYLOCOCCUS_SUMMARY_KEY) is not None:
                continue
            evidence = summarize_staphylococcus(entry)
            if evidence is not None:
                path = f"element_type_result.{index}"
                expected[path] = entry
                updates[f"{path}.summary"] = {
                    **summary,
                    STAPHYLOCOCCUS_SUMMARY_KEY: evidence,
                }
        if updates:
            counts["pending"] += 1
            if not dry_run:
                result = await collection.update_one(expected, {"$set": updates})
                counts["updated" if result.matched_count else "conflicts"] += 1
    return counts
