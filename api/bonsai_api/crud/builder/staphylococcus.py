"""Render Staphylococcus column values from stored per-analysis evidence."""

from typing import Any, Literal

from bonsai_api.models.tags import ResistanceTag, VirulenceTag

from ..staphylococcus import STAPHYLOCOCCUS_ASSAYS, STAPHYLOCOCCUS_SUMMARY_KEY


SELECTED_RUN_ID = "$latest_pipeline_run.pipeline_run_id"


def staphylococcus_bracken_species_expression() -> dict[str, Any]:
    """Find the most abundant species in the selected run's Bracken report."""
    bracken_reports = {
        "$filter": {
            "input": {
                "$cond": [
                    {"$isArray": "$species_prediction"},
                    "$species_prediction",
                    ["$species_prediction"],
                ]
            },
            "as": "report",
            "cond": {
                "$and": [
                    {"$eq": ["$$report.software", "bracken"]},
                    {"$eq": ["$$report.pipeline_run_id", SELECTED_RUN_ID]},
                    {"$eq": [{"$ifNull": ["$$report.status", "parsed"]}, "parsed"]},
                    {"$isArray": "$$report.result"},
                ]
            },
        }
    }
    top_prediction = {
        "$reduce": {
            "input": {"$ifNull": ["$$bracken.result", []]},
            "initialValue": None,
            "in": {
                "$cond": [
                    {
                        "$and": [
                            {"$isNumber": "$$this.fraction_total_reads"},
                            {
                                "$or": [
                                    {"$eq": ["$$value", None]},
                                    {
                                        "$gt": [
                                            "$$this.fraction_total_reads",
                                            "$$value.fraction_total_reads",
                                        ]
                                    },
                                ]
                            },
                        ]
                    },
                    "$$this",
                    "$$value",
                ]
            },
        }
    }
    return {
        "$cond": [
            {
                "$and": [
                    {"$in": ["$latest_pipeline_run.assay", list(STAPHYLOCOCCUS_ASSAYS)]},
                    {"$ne": [{"$ifNull": [SELECTED_RUN_ID, ""]}, ""]},
                ]
            },
            {
                "$let": {
                    "vars": {"bracken": {"$first": bracken_reports}},
                    "in": {
                        "$let": {
                            "vars": {"top_prediction": top_prediction},
                            "in": {"$ifNull": ["$$top_prediction.scientific_name", None]},
                        }
                    },
                }
            },
            None,
        ]
    }


def staphylococcus_summary_expression(
    analysis_type: Literal["amr", "virulence"],
) -> dict[str, Any]:
    """Project the legacy display labels for applicable, summarized reports."""
    if analysis_type == "amr":
        call = {
            "$cond": [
                {"$in": [True, "$$summaries.mec_detected"]},
                ResistanceTag.MRSA.value,
                ResistanceTag.MSSA.value,
            ]
        }
    else:
        has_luk_s = {"$in": [True, "$$summaries.luk_s_detected"]}
        has_luk_f = {"$in": [True, "$$summaries.luk_f_detected"]}
        call = {
            "$cond": [
                has_luk_s,
                {
                    "$cond": [
                        has_luk_f, VirulenceTag.PVL_ALL_POS.value, VirulenceTag.PVL_LUKS_POS.value
                    ]
                },
                {
                    "$cond": [
                        has_luk_f, VirulenceTag.PVL_LUKF_POS.value, VirulenceTag.PVL_ALL_NEG.value
                    ]
                },
            ]
        }

    reports = {
        "$filter": {
            "input": {
                "$cond": [{"$isArray": "$element_type_result"}, "$element_type_result", []]
            },
            "as": "report",
            "cond": {
                "$and": [
                    {"$eq": ["$$report.analysis_type", analysis_type]},
                    {"$eq": ["$$report.pipeline_run_id", SELECTED_RUN_ID]},
                    {
                        "$or": [
                            {"$eq": ["$$report.status", "empty"]},
                            {
                                "$and": [
                                    {"$eq": ["$$report.status", "parsed"]},
                                    {"$isArray": "$$report.result.genes"},
                                ]
                            },
                        ]
                    },
                ]
            },
        }
    }
    summaries = {
        "$map": {
            "input": reports,
            "as": "report",
            "in": {"$ifNull": [f"$$report.summary.{STAPHYLOCOCCUS_SUMMARY_KEY}", None]},
        }
    }
    return {
        "$cond": [
            {"$eq": ["$staphylococcus_bracken_species", "Staphylococcus aureus"]},
            {
                "$let": {
                    "vars": {"summaries": summaries},
                    "in": {
                        "$cond": [
                            {
                                "$or": [
                                    {"$eq": [{"$size": "$$summaries"}, 0]},
                                    {"$in": [None, "$$summaries"]},
                                ]
                            },
                            "-",
                            call,
                        ]
                    },
                }
            },
            "-",
        ]
    }
