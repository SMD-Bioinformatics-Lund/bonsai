"""Verify Bonsai 2.1 tag values in the sample summary on MongoDB."""

import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
import pytest_asyncio
from bonsai_api.crud.builder.summary_manifest import MANIFEST
from bonsai_api.crud.sample import upsert_analysis_results
from bonsai_api.crud.summary import get_samples_summary
from pymongo import AsyncMongoClient


AUREUS = "Staphylococcus aureus"
EPIDERMIDIS = "Staphylococcus epidermidis"
CURRENT_RUN = "example-run"


@pytest_asyncio.fixture
async def summary_db():
    uri = os.environ.get("BONSAI_TEST_MONGODB_URI")
    if not uri:
        pytest.skip("Set BONSAI_TEST_MONGODB_URI for MongoDB checks")

    async with AsyncMongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        database = client[f"bonsai_staphylococcus_test_{uuid4().hex}"]
        try:
            yield SimpleNamespace(sample_collection=database.samples)
        finally:
            await client.drop_database(database.name)


def report(analysis_type, *symbols, status="parsed", **extra):
    entry = {
        "analysis_type": analysis_type,
        "pipeline_run_id": CURRENT_RUN,
        "status": status,
        **extra,
    }
    if status == "parsed":
        entry["result"] = {"genes": [{"gene_symbol": symbol} for symbol in symbols]}
    return entry


def bracken_report(*predictions, run_id=CURRENT_RUN):
    return {
        "software": "bracken",
        "analysis_type": "species_prediction",
        "status": "parsed",
        **({"pipeline_run_id": run_id} if run_id else {}),
        "result": [
            {"scientific_name": species, "fraction_total_reads": fraction}
            for species, fraction in predictions
        ],
    }


def sample(sample_id, reports, *, bracken=None, tags=()):
    if bracken is None:
        bracken = bracken_report((AUREUS, 1.0))
    return {
        "sample_id": sample_id,
        "element_type_result": reports,
        "species_prediction": [bracken],
        "last_pipeline_run_id": CURRENT_RUN,
        "pipeline_runs": [{"pipeline_run_id": CURRENT_RUN, "assay": "staphylococcus"}],
        "tags": [{"label": label} for label in tags],
    }


async def get_rows(db, *extra_fields):
    summary = await get_samples_summary(
        db,
        MANIFEST,
        match={},
        fields=["sample_id", "pvl", "mrsa", *extra_fields],
        sort="sample_id",
        limit=0,
    )
    return {row["sample_id"]: row for row in summary.data}


@pytest.mark.asyncio
@pytest.mark.parametrize("extra_fields", [(), ("bracken_scientific_name", "tags")])
async def test_columns_match_bonsai_21_tag_values(summary_db, extra_fields):
    await summary_db.sample_collection.insert_many(
        [
            sample(
                "example-saved-tags",
                [report("virulence", "lukS-PV"), report("amr")],
                tags=("Unrelated tag", "LukF Pos", "MRSA"),
            ),
            sample(
                "example-both-markers",
                [report("virulence", "lukS-PV", "lukF-PV"), report("amr", "mecC")],
            ),
            sample(
                "example-first-virulence-report",
                [
                    report("virulence", "lukS-PV"),
                    report("virulence", "lukF-PV"),
                    report("amr", "unrelated"),
                    report("amr", None, "mecB-allele"),
                ],
            ),
            sample(
                "example-legacy-prefix",
                [
                    report(
                        "virulence", "lukF-I",
                        summary={"staphylococcus": {"luk_f_detected": False}},
                    )
                ],
            ),
            sample(
                "example-empty",
                [report("virulence", status="empty"), report("amr")],
            ),
            sample(
                "example-absent",
                [report("virulence", status="absent"), report("amr", status="absent")],
            ),
            sample(
                "example-legacy-report",
                [{"type": "AMR", "result": {"genes": [{"gene_symbol": "mecA"}]}}],
            ),
            sample(
                "example-legacy-tags-only",
                [],
                bracken=bracken_report(),
                tags=("PVL neg", "MSSA"),
            ),
            sample(
                "example-unsorted-bracken",
                [report("virulence", "lukS-PV"), report("amr", "mecA")],
                bracken=bracken_report((EPIDERMIDIS, 0.1), (AUREUS, 0.9)),
            ),
        ]
    )
    rows = await get_rows(summary_db, *extra_fields)
    expected = {
        "example-saved-tags": (AUREUS, "LukF Pos", "MRSA"),
        "example-both-markers": (AUREUS, "PVL pos", "MRSA"),
        "example-first-virulence-report": (AUREUS, "LukS Pos", "MRSA"),
        "example-legacy-prefix": (AUREUS, "LukF Pos", "-"),
        "example-empty": (AUREUS, "PVL neg", "MSSA"),
        "example-absent": (AUREUS, "-", "-"),
        "example-legacy-report": (AUREUS, "-", "MRSA"),
        "example-legacy-tags-only": (None, "PVL neg", "MSSA"),
        "example-unsorted-bracken": (EPIDERMIDIS, "-", "-"),
    }
    assert rows.keys() == expected.keys()
    for sample_id, (species, pvl, mrsa) in expected.items():
        row = rows[sample_id]
        assert (row["pvl"], row["mrsa"]) == (pvl, mrsa)
        if extra_fields:
            assert row.get("bracken_scientific_name") == species


@pytest.mark.asyncio
async def test_standalone_bracken_upload_keeps_calls_for_displayed_species(summary_db):
    await summary_db.sample_collection.insert_one(
        sample(
            "example-standalone", [report("virulence", "lukS-PV"), report("amr", "mecA")]
        )
    )
    await upsert_analysis_results(
        summary_db,
        sample_id="example-standalone",
        field_name="species_prediction",
        item=bracken_report((AUREUS, 0.1), (EPIDERMIDIS, 0.9), run_id=None),
        session=None,
    )

    row = (await get_rows(summary_db, "bracken_scientific_name"))["example-standalone"]
    assert (row["bracken_scientific_name"], row["pvl"], row["mrsa"]) == (
        AUREUS, "LukS Pos", "MRSA"
    )
