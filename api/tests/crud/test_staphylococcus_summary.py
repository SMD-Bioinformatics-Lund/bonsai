"""Verify the stored Staphylococcus summaries on MongoDB."""

import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from bonsai_api.crud.builder.summary import compile_summary_pipeline
from bonsai_api.crud.builder.summary_manifest import MANIFEST
from bonsai_api.crud.staphylococcus import STAPHYLOCOCCUS_SUMMARY_KEY, summarize_staphylococcus
from pymongo import AsyncMongoClient


CURRENT_RUN = "example-run"
PREVIOUS_RUN = "previous-run"


def report(analysis_type, *symbols, status="parsed", summarized=True, run_id=CURRENT_RUN):
    entry = {
        "analysis_type": analysis_type,
        "pipeline_run_id": run_id,
        "status": status,
        "summary": {},
    }
    if status == "parsed":
        entry["result"] = {"genes": [{"gene_symbol": symbol} for symbol in symbols]}
    if summarized and (evidence := summarize_staphylococcus(entry)):
        entry["summary"][STAPHYLOCOCCUS_SUMMARY_KEY] = evidence
    return entry


def bracken_report(*predictions, run_id=CURRENT_RUN):
    return {
        "software": "bracken",
        "status": "parsed",
        "pipeline_run_id": run_id,
        "result": [
            {"scientific_name": species, "fraction_total_reads": fraction}
            for species, fraction in predictions
        ],
    }


def sample(
    sample_id, reports, assay="saureus", species="Staphylococcus aureus", bracken_reports=None
):
    return {
        "sample_id": sample_id,
        "element_type_result": reports,
        "species_prediction": (
            bracken_reports if bracken_reports is not None else [bracken_report((species, 1.0))]
        ),
        "last_pipeline_run_id": CURRENT_RUN,
        "pipeline_runs": [
            {"pipeline_run_id": run_id, "assay": assay}
            for run_id in (PREVIOUS_RUN, CURRENT_RUN)
        ],
        "tags": [{"label": "MSSA"}],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("extra_fields", [[], ["bracken_scientific_name"]])
async def test_sample_columns_use_current_run_evidence_and_rank_bracken(extra_fields):
    uri = os.environ.get("BONSAI_TEST_MONGODB_URI")
    if not uri:
        pytest.skip("Set BONSAI_TEST_MONGODB_URI for MongoDB checks")

    async with AsyncMongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        database = client[f"bonsai_staphylococcus_test_{uuid4().hex}"]
        collection = database.samples
        db = SimpleNamespace(sample_collection=collection)
        try:
            await collection.insert_many(
                [
                    sample(
                        "example-both",
                        [
                            report("virulence", "lukS-PV"),
                            report("virulence", "lukF-PV"),
                            report("amr"),
                            report("amr", "mecB"),
                        ],
                    ),
                    sample(
                        "example-empty",
                        [report("virulence", status="empty"), report("amr")],
                        assay="staphylococcus",
                    ),
                    sample(
                        "example-partial",
                        [report("virulence", "lukF-PV"), report("amr", status="absent")],
                    ),
                    sample("example-non-pvl", [report("virulence", "lukS-other", "lukF-I")]),
                    sample(
                        "example-without-summary",
                        [report("amr"), report("amr", "mecB", summarized=False)],
                    ),
                    sample(
                        "example-other-species",
                        [report("amr", "mecA")],
                        assay="staphylococcus",
                        species="Staphylococcus epidermidis",
                    ),
                    sample("example-other-assay", [report("amr", "mecA")], assay="ecoli"),
                    sample(
                        "example-rerun-with-negative-reports",
                        [
                            report("virulence", "lukS-PV", "lukF-PV", run_id=PREVIOUS_RUN),
                            report("amr", "mecA", run_id=PREVIOUS_RUN),
                            report("virulence", status="empty"),
                            report("amr", status="empty"),
                        ],
                    ),
                    sample(
                        "example-rerun-without-marker-reports",
                        [
                            report("virulence", "lukS-PV", "lukF-PV", run_id=PREVIOUS_RUN),
                            report("amr", "mecA", run_id=PREVIOUS_RUN),
                        ],
                    ),
                    sample(
                        "example-rerun-without-bracken",
                        [report("virulence", "lukS-PV"), report("amr", "mecA")],
                        bracken_reports=[
                            bracken_report(("Staphylococcus aureus", 1.0), run_id=PREVIOUS_RUN)
                        ],
                    ),
                    sample(
                        "example-dominant-aureus",
                        [report("virulence", "lukS-PV"), report("amr", "mecA")],
                        bracken_reports=[
                            bracken_report(("Staphylococcus epidermidis", 1.0), run_id=PREVIOUS_RUN),
                            bracken_report(
                                ("Staphylococcus epidermidis", 0.1),
                                ("Staphylococcus aureus", 0.9),
                            ),
                        ],
                    ),
                    sample(
                        "example-minor-aureus",
                        [report("virulence", "lukS-PV"), report("amr", "mecA")],
                        bracken_reports=[
                            bracken_report(
                                ("Staphylococcus aureus", 0.1),
                                ("Staphylococcus epidermidis", 0.9),
                            )
                        ],
                    ),
                ]
            )
            pipeline = compile_summary_pipeline(
                db, MANIFEST, ["sample_id", "pvl", "mrsa", *extra_fields]
            )
            cursor = await collection.aggregate(pipeline)
            calls = {row["sample_id"]: (row["pvl"], row["mrsa"]) async for row in cursor}
            assert calls == {
                "example-both": ("PVL pos", "MRSA"),
                "example-empty": ("PVL neg", "MSSA"),
                "example-partial": ("LukF Pos", "-"),
                "example-non-pvl": ("PVL neg", "-"),
                "example-without-summary": ("-", "-"),
                "example-other-species": ("-", "-"),
                "example-other-assay": ("-", "-"),
                "example-rerun-with-negative-reports": ("PVL neg", "MSSA"),
                "example-rerun-without-marker-reports": ("-", "-"),
                "example-rerun-without-bracken": ("-", "-"),
                "example-dominant-aureus": ("LukS Pos", "MRSA"),
                "example-minor-aureus": ("-", "-"),
            }
        finally:
            await client.drop_database(database.name)
