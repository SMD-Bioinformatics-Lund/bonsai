"""Build MongoDB expressions for summaries from normalized analysis reports."""

from typing import Any

from bonsai_api.models.tags import ResistanceTag, VirulenceTag


def _entries(path: str) -> dict[str, Any]:
    """Read reports as an array, wrapping single reports from older sample views."""
    return {"$cond": [{"$isArray": path}, path, [path]]}


def _first_report(entries: Any, **selector: str) -> dict[str, Any]:
    """Select the first report that matches all selector values."""
    return {
        "$first": {
            "$filter": {
                "input": entries,
                "as": "report",
                "cond": {
                    "$and": [
                        {"$eq": [f"$$report.{key}", value]}
                        for key, value in selector.items()
                    ]
                },
            }
        }
    }


def _result_field(report: dict[str, Any], field: str) -> dict[str, Any]:
    """Read a field from the result object or the first item in a result array."""
    return {
        "$let": {
            "vars": {"report": report},
            "in": {
                "$let": {
                    "vars": {
                        "result": {
                            "$cond": [
                                {"$isArray": "$$report.result"},
                                {"$first": "$$report.result"},
                                "$$report.result",
                            ]
                        }
                    },
                    "in": f"$$result.{field}",
                }
            },
        }
    }


def _completed_marker_reports(analysis_type: str) -> dict[str, Any]:
    """Select empty reports and parsed reports with gene arrays for this type.

    Treat a missing status as parsed for older reports.
    """
    return {
        "$filter": {
            "input": _entries("$element_type_result"),
            "as": "report",
            "cond": {
                "$and": [
                    {"$eq": ["$$report.analysis_type", analysis_type]},
                    {
                        "$or": [
                            {"$eq": ["$$report.status", "empty"]},
                            {
                                "$and": [
                                    {
                                        "$eq": [
                                            {"$ifNull": ["$$report.status", "parsed"]},
                                            "parsed",
                                        ]
                                    },
                                    {"$isArray": "$$report.result.genes"},
                                ]
                            },
                        ]
                    },
                ]
            },
        }
    }


def _has_marker(report: str, pattern: str) -> dict[str, Any]:
    """Check gene symbols in the referenced report for a regex match.

    Treat empty reports as having zero genes. Use an empty string for missing
    or non-string symbols.
    """
    genes = {
        "$cond": [{"$eq": [f"{report}.status", "empty"]}, [], f"{report}.result.genes"]
    }
    symbol = {
        "$cond": [
            {"$eq": [{"$type": "$$gene.gene_symbol"}, "string"]},
            "$$gene.gene_symbol",
            "",
        ]
    }
    return {
        "$anyElementTrue": [
            {
                "$map": {
                    "input": genes,
                    "as": "gene",
                    "in": {"$regexMatch": {"input": symbol, "regex": pattern}},
                }
            }
        ]
    }


BRACKEN_SPECIES = _result_field(
    _first_report(_entries("$species_prediction"), software="bracken"), "scientific_name"
)
_IS_AUREUS = {"$eq": [BRACKEN_SPECIES, "Staphylococcus aureus"]}

# The 2.1 formatter placed AMRFinderPlus first, including its empty reports.
_PVL_REPORT = {
    "$let": {
        "vars": {"reports": _completed_marker_reports("virulence")},
        "in": {
            "$ifNull": [
                _first_report("$$reports", software="amrfinder"),
                _first_report("$$reports", software="virulencefinder"),
            ]
        },
    }
}
_AMR_REPORTS = _completed_marker_reports("amr")
_STX_REPORT = _first_report(
    _entries("$typing_result"), software="virulencefinder", analysis_type="stx"
)
_O_REPORT = _first_report(
    _entries("$typing_result"), software="serotypefinder", analysis_type="o_type"
)
_H_REPORT = _first_report(
    _entries("$typing_result"), software="serotypefinder", analysis_type="h_type"
)


def _pvl_value() -> dict[str, Any]:
    """Summarize lukS and lukF prefixes in the preferred virulence report."""
    has_luk_f = _has_marker("$$report", "^lukF")
    call = {
        "$cond": [
            _has_marker("$$report", "^lukS"),
            {"$cond": [has_luk_f, VirulenceTag.PVL_ALL_POS, VirulenceTag.PVL_LUKS_POS]},
            {"$cond": [has_luk_f, VirulenceTag.PVL_LUKF_POS, VirulenceTag.PVL_ALL_NEG]},
        ]
    }
    return {
        "$let": {
            "vars": {"report": {"$ifNull": [_PVL_REPORT, None]}},
            "in": {"$cond": [{"$ne": ["$$report", None]}, call, "-"]},
        }
    }


def _mrsa_value() -> dict[str, Any]:
    """Summarize mecA, mecB, or mecC prefixes across completed AMR reports."""
    any_mec = {
        "$anyElementTrue": [
            {
                "$map": {
                    "input": "$$reports",
                    "as": "report",
                    "in": _has_marker("$$report", "^mec[ABC]"),
                }
            }
        ]
    }
    return {
        "$let": {
            "vars": {"reports": _AMR_REPORTS},
            "in": {
                "$cond": [
                    {"$gt": [{"$size": "$$reports"}, 0]},
                    {"$cond": [any_mec, ResistanceTag.MRSA, ResistanceTag.MSSA]},
                    "-",
                ]
            },
        }
    }


def _serotype_value(report: dict[str, Any]) -> dict[str, Any]:
    """Read one O or H label, using '-' for a missing or empty sequence name."""
    return {
        "$let": {
            "vars": {"name": {"$ifNull": [_result_field(report, "sequence_name"), ""]}},
            "in": {"$cond": [{"$eq": ["$$name", ""]}, "-", "$$name"]},
        }
    }


# Calculate analysis_summary from the sample's stored reports. The refresh
# preview and table fallback also use these expressions.
ANALYSIS_SUMMARY_VALUES = {
    "pvl": {"$cond": [_IS_AUREUS, _pvl_value(), "-"]},
    "mrsa": {"$cond": [_IS_AUREUS, _mrsa_value(), "-"]},
    "stx": {"$ifNull": [_result_field(_STX_REPORT, "gene_symbol"), "-"]},
    # SerotypeFinder stores O and H separately. Join them for the OH column.
    "oh": {"$concat": [_serotype_value(_O_REPORT), ":", _serotype_value(_H_REPORT)]},
}


def analysis_summary_field(field: str) -> dict[str, Any]:
    """Use the saved summary field or calculate it from reports if missing."""
    return {"$ifNull": [f"$analysis_summary.{field}", ANALYSIS_SUMMARY_VALUES[field]]}


_REPORT_SOURCE = {
    "software": "$$report.software",
    "status": {"$ifNull": ["$$report.status", "parsed"]},
}


def _report_source(report: dict[str, Any]) -> dict[str, Any]:
    """Show a contributing report's tool and parse status in the preview."""
    return {
        "$let": {
            "vars": {"report": {"$ifNull": [report, None]}},
            "in": {"$cond": [{"$ne": ["$$report", None]}, _REPORT_SOURCE, None]},
        }
    }


# Show the Bracken species and each report's tool and parse status alongside
# the recalculated values in the refresh preview.
ANALYSIS_SUMMARY_SOURCES = {
    "bracken": {"$ifNull": [BRACKEN_SPECIES, None]},
    "pvl": {"$cond": [_IS_AUREUS, _report_source(_PVL_REPORT), None]},
    "amr": {
        "$cond": [
            _IS_AUREUS,
            {"$map": {"input": _AMR_REPORTS, "as": "report", "in": _REPORT_SOURCE}},
            [],
        ]
    },
    "stx": _report_source(_STX_REPORT),
    "o_type": _report_source(_O_REPORT),
    "h_type": _report_source(_H_REPORT),
}
