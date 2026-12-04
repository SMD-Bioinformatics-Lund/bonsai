"""Project the PVL and methicillin-resistance labels used in Bonsai 2.1."""

import re
from typing import Any, Literal

from bonsai_api.models.tags import (
    MRSA_GENE_PREFIXES,
    PVL_LUKF_PREFIX,
    PVL_LUKS_PREFIX,
    ResistanceTag,
    VirulenceTag,
)


def _array_or_empty(path: str) -> dict[str, Any]:
    return {"$cond": [{"$isArray": path}, path, []]}


def _completed_gene_lists(analysis_type: str) -> dict[str, Any]:
    """Return the gene list of each completed report in display order."""
    status = {"$ifNull": ["$$report.status", "parsed"]}
    report_type = {"$ifNull": ["$$report.analysis_type", {"$toLower": "$$report.type"}]}
    empty = {"$eq": [status, "empty"]}
    reports = {
        "$filter": {
            "input": _array_or_empty("$element_type_result"),
            "as": "report",
            "cond": {
                "$and": [
                    {"$eq": [report_type, analysis_type]},
                    {
                        "$or": [
                            empty,
                            {
                                "$and": [
                                    {"$eq": [status, "parsed"]},
                                    {"$isArray": "$$report.result.genes"},
                                ]
                            },
                        ]
                    },
                ]
            },
        }
    }
    return {
        "$map": {
            "input": reports,
            "as": "report",
            "in": {"$cond": [empty, [], "$$report.result.genes"]},
        }
    }


def _has_gene(genes: Any, *prefixes: str) -> dict[str, Any]:
    """Match the case-sensitive prefix check used by the tag functions."""
    pattern = "^(?:" + "|".join(re.escape(prefix) for prefix in prefixes) + ")"
    return {
        "$anyElementTrue": [
            {
                "$map": {
                    "input": genes,
                    "in": {
                        "$regexMatch": {
                            "input": {
                                "$cond": [
                                    {"$eq": [{"$type": "$$this.gene_symbol"}, "string"]},
                                    "$$this.gene_symbol",
                                    "",
                                ]
                            },
                            "regex": pattern,
                        }
                    },
                }
            }
        ]
    }


def staphylococcus_tag_label_expression(
    analysis_type: Literal["amr", "virulence"],
) -> dict[str, Any]:
    """Display a saved tag, with a fallback for samples without the tag."""
    if analysis_type == "virulence":
        labels = [tag.value for tag in VirulenceTag]
        # Bonsai 2.1 used the first virulence report.
        genes = {"$first": "$$gene_lists"}
        has_luk_s = _has_gene(genes, PVL_LUKS_PREFIX)
        has_luk_f = _has_gene(genes, PVL_LUKF_PREFIX)
        call = {
            "$cond": [
                has_luk_s,
                {
                    "$cond": [
                        has_luk_f, VirulenceTag.PVL_ALL_POS, VirulenceTag.PVL_LUKS_POS
                    ]
                },
                {
                    "$cond": [
                        has_luk_f, VirulenceTag.PVL_LUKF_POS, VirulenceTag.PVL_ALL_NEG
                    ]
                },
            ]
        }
    else:
        labels = [ResistanceTag.MRSA.value, ResistanceTag.MSSA.value]
        genes = {
            "$reduce": {
                "input": "$$gene_lists",
                "initialValue": [],
                "in": {"$concatArrays": ["$$value", "$$this"]},
            }
        }
        call = {
            "$cond": [
                _has_gene(genes, *MRSA_GENE_PREFIXES),
                ResistanceTag.MRSA,
                ResistanceTag.MSSA,
            ]
        }

    saved_label = {
        "$first": {
            "$filter": {
                "input": _array_or_empty("$tags.label"),
                "cond": {"$in": ["$$this", labels]},
            }
        }
    }
    return {
        "$ifNull": [
            saved_label,
            {
                "$cond": [
                    {"$eq": ["$bracken.scientific_name", "Staphylococcus aureus"]},
                    {
                        "$let": {
                            "vars": {"gene_lists": _completed_gene_lists(analysis_type)},
                            "in": {
                                "$cond": [
                                    {"$gt": [{"$size": "$$gene_lists"}, 0]}, call, "-"
                                ]
                            },
                        }
                    },
                    "-",
                ]
            },
        ]
    }
