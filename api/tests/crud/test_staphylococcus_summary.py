"""Verify the stored Staphylococcus summaries on MongoDB."""

import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from bonsai_api.crud.builder.summary import compile_summary_pipeline
from bonsai_api.crud.builder.summary_manifest import MANIFEST
from bonsai_api.crud.staphylococcus import STAPHYLOCOCCUS_SUMMARY_KEY, summarize_staphylococcus
from pymongo import AsyncMongoClient


def report(analysis_type, *symbols, status="parsed", summarized=True):
    entry = {
        "analysis_type": analysis_type,
        "status": status,
        "summary": {},
    }
    if status == "parsed":
        entry["result"] = {"genes": [{"gene_symbol": symbol} for symbol in symbols]}
    if summarized and (evidence := summarize_staphylococcus(entry)):
        entry["summary"][STAPHYLOCOCCUS_SUMMARY_KEY] = evidence
    return entry


def sample(sample_id, reports, assay="saureus", species="Staphylococcus aureus"):
    return {
        "sample_id": sample_id,
        "element_type_result": reports,
        "species_prediction": [
            {"software": "bracken", "result": [{"scientific_name": species}]}
        ],
        "last_pipeline_run_id": "example-run",
        "pipeline_runs": [{"pipeline_run_id": "example-run", "assay": assay}],
        "tags": [{"label": "MSSA"}],
    }


@pytest.mark.asyncio
async def test_sample_columns_use_saved_summaries_and_distinguish_missing_results():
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
                ]
            )
            pipeline = compile_summary_pipeline(db, MANIFEST, ["sample_id", "pvl", "mrsa"])
            cursor = await collection.aggregate(pipeline)
            calls = {row["sample_id"]: (row["pvl"], row["mrsa"]) async for row in cursor}
            assert calls == {
                "example-both": ("PVL pos", "MRSA"),
                "example-empty": ("PVL neg", "MSSA"),
                "example-partial": ("LukF Pos", "-"),
                "example-without-summary": ("-", "-"),
                "example-other-species": ("-", "-"),
                "example-other-assay": ("-", "-"),
            }
        finally:
            await client.drop_database(database.name)
