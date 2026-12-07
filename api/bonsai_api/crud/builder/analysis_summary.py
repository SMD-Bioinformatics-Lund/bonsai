"""Build sample summary values from normalized analysis reports."""

from typing import Any

from bonsai_api.models.tags import ResistanceTag, VirulenceTag


def _entries(path: str) -> dict[str, Any]:
    # Older views can contain one report object in place of an array.
    return {"$cond": [{"$isArray": path}, path, [path]]}


def _first_report(entries: Any, **selector: str) -> dict[str, Any]:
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
    return {
        "$let": {
            "vars": {"name": {"$ifNull": [_result_field(report, "sequence_name"), ""]}},
            "in": {"$cond": [{"$eq": ["$$name", ""]}, "-", "$$name"]},
        }
    }


ANALYSIS_SUMMARY_VALUES = {
    "pvl": {"$cond": [_IS_AUREUS, _pvl_value(), "-"]},
    "mrsa": {"$cond": [_IS_AUREUS, _mrsa_value(), "-"]},
    "stx": {"$ifNull": [_result_field(_STX_REPORT, "gene_symbol"), "-"]},
    "oh": {"$concat": [_serotype_value(_O_REPORT), ":", _serotype_value(_H_REPORT)]},
}


def analysis_summary_field(field: str) -> dict[str, Any]:
    """Project the saved value or calculate it for an older sample."""
    return {"$ifNull": [f"$analysis_summary.{field}", ANALYSIS_SUMMARY_VALUES[field]]}


_REPORT_SOURCE = {
    "software": "$$report.software",
    "status": {"$ifNull": ["$$report.status", "parsed"]},
}


def _report_source(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "$let": {
            "vars": {"report": {"$ifNull": [report, None]}},
            "in": {"$cond": [{"$ne": ["$$report", None]}, _REPORT_SOURCE, None]},
        }
    }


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
