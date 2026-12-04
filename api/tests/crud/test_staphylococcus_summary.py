"""Verify the stored Staphylococcus summaries and backfill on MongoDB."""

import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from bonsai_api.crud.builder.summary import compile_summary_pipeline
from bonsai_api.crud.builder.summary_manifest import MANIFEST
from bonsai_api.crud.staphylococcus import backfill_staphylococcus_summaries
from pymongo import AsyncMongoClient


def report(analysis_type, *symbols, status="parsed"):
    entry = {
        "analysis_type": analysis_type,
        "status": status,
        "summary": {"existing": True},
    }
    if status == "parsed":
        entry["result"] = {"genes": [{"gene_symbol": symbol} for symbol in symbols]}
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
async def test_backfill_reuses_saved_results_and_keeps_unavailable_calls_distinct():
    uri = os.environ.get("BONSAI_TEST_MONGODB_URI")
    if not uri:
        pytest.skip("Set BONSAI_TEST_MONGODB_URI for MongoDB checks")

    completed_amr = report("amr")
    completed_amr["summary"]["staphylococcus"] = {"mec_detected": False}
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
                            completed_amr,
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
                        "example-other-species",
                        [report("amr", "mecA")],
                        assay="staphylococcus",
                        species="Staphylococcus epidermidis",
                    ),
                    sample("example-other-assay", [report("amr", "mecA")], assay="ecoli"),
                ]
            )
            pipeline = compile_summary_pipeline(db, MANIFEST, ["sample_id", "pvl", "mrsa"])

            async def calls():
                cursor = await collection.aggregate(pipeline)
                return {row["sample_id"]: (row["pvl"], row["mrsa"]) async for row in cursor}

            assert (await calls())["example-both"] == ("-", "-")
            original = await collection.find_one({"sample_id": "example-both"})
            assert await backfill_staphylococcus_summaries(db, dry_run=True) == {
                "pending": 4,
                "updated": 0,
                "conflicts": 0,
            }
            assert await collection.find_one({"sample_id": "example-both"}) == original

            assert await backfill_staphylococcus_summaries(db) == {
                "pending": 4,
                "updated": 4,
                "conflicts": 0,
            }
            assert await calls() == {
                "example-both": ("PVL pos", "MRSA"),
                "example-empty": ("PVL neg", "MSSA"),
                "example-partial": ("LukF Pos", "-"),
                "example-other-species": ("-", "-"),
                "example-other-assay": ("-", "-"),
            }
            updated = await collection.find_one({"sample_id": "example-both"})
            for entry in updated["element_type_result"]:
                entry["summary"].pop("staphylococcus")
            original["element_type_result"][2]["summary"].pop("staphylococcus")
            assert updated == original
            assert (await backfill_staphylococcus_summaries(db))["pending"] == 0
        finally:
            await client.drop_database(database.name)
