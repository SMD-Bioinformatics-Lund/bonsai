"""Store compact PVL and methicillin-resistance evidence from completed analyses."""

from typing import Any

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
