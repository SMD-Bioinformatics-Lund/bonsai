"""Verify report-derived summary values and the refresh tool against MongoDB."""

import json
import os
import runpy
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
import pytest_asyncio
from bonsai_api.crud.builder.summary_manifest import MANIFEST
from bonsai_api.crud.summary import get_samples_summary
from pymongo import AsyncMongoClient


AUREUS = "Staphylococcus aureus"
EPIDERMIDIS = "Staphylococcus epidermidis"


@pytest_asyncio.fixture
async def summary_db():
    uri = os.environ.get("BONSAI_TEST_MONGODB_URI")
    if not uri:
        pytest.skip("Set BONSAI_TEST_MONGODB_URI for MongoDB checks")

    async with AsyncMongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        database = client[f"bonsai_analysis_summary_test_{uuid4().hex}"]
        try:
            yield SimpleNamespace(sample_collection=database.samples)
        finally:
            await client.drop_database(database.name)


def report(software, analysis_type, result=None, *, status="parsed"):
    return {
        "software": software,
        "analysis_type": analysis_type,
        "status": status,
        "result": result,
    }


def markers(software, analysis_type, *symbols, status="parsed"):
    return report(
        software,
        analysis_type,
        {"genes": [{"gene_symbol": symbol} for symbol in symbols]},
        status=status,
    )


def sample(sample_id, *reports, species=AUREUS, tags=()):
    return {
        "sample_id": sample_id,
        "species_prediction": [
            report(
                "bracken",
                "species_prediction",
                [
                    {"scientific_name": species, "fraction_total_reads": 0.1},
                    {"scientific_name": AUREUS, "fraction_total_reads": 0.9},
                ],
            )
        ],
        "element_type_result": list(reports),
        "tags": [{"label": label} for label in tags],
    }


@pytest.mark.asyncio
async def test_staphylococcus_fields_reproduce_tool_priority(summary_db):
    virulencefinder = markers("virulencefinder", "virulence", "lukS-PV", "lukF-PV")
    empty_amrfinder = markers("amrfinder", "virulence", status="empty")
    resfinder = markers("resfinder", "amr", "mecC")
    await summary_db.sample_collection.insert_many(
        [
            sample("example-first-amrfinder", empty_amrfinder, virulencefinder, resfinder),
            sample(
                "example-first-virulencefinder",
                virulencefinder,
                empty_amrfinder,
                resfinder,
                tags=("PVL pos", "MSSA"),
            ),
            sample(
                "example-fallback",
                markers("amrfinder", "virulence", status="absent"),
                virulencefinder,
                markers("amrfinder", "amr", status="empty"),
            ),
            sample(
                "example-single",
                markers("amrfinder", "virulence", "lukF-I"),
                virulencefinder,
            ),
            sample(
                "example-other-markers",
                markers("amrfinder", "virulence", "lukD", "lukE"),
                markers("amrfinder", "amr", "mecI", "mecR1", None),
            ),
            sample("example-tags-only", tags=("PVL pos", "MRSA")),
            sample(
                "example-other-species",
                virulencefinder,
                resfinder,
                species=EPIDERMIDIS,
                tags=("PVL pos", "MRSA"),
            ),
        ]
    )
    summaries = await get_samples_summary(
        summary_db,
        MANIFEST,
        match={},
        fields=["sample_id", "bracken_scientific_name", "pvl", "mrsa"],
        sort="sample_id",
        limit=0,
    )
    assert {
        row["sample_id"]: (row["bracken_scientific_name"], row["pvl"], row["mrsa"])
        for row in summaries.data
    } == {
        "example-first-amrfinder": (AUREUS, "PVL neg", "MRSA"),
        "example-first-virulencefinder": (AUREUS, "PVL neg", "MRSA"),
        "example-fallback": (AUREUS, "PVL pos", "MSSA"),
        "example-single": (AUREUS, "LukF Pos", "-"),
        "example-other-markers": (AUREUS, "PVL neg", "MSSA"),
        "example-tags-only": (AUREUS, "-", "-"),
        "example-other-species": (EPIDERMIDIS, "-", "-"),
    }


@pytest.mark.asyncio
async def test_refresh_script_previews_and_updates_only_requested_samples(
    summary_db, monkeypatch, capsys
):
    # This synthetic record exercises all four values in one refresh.
    document = sample(
        "example-refresh",
        markers("amrfinder", "virulence", "lukS-PV", "lukF-PV"),
        markers("resfinder", "amr", "mecA"),
        tags=("PVL neg", "MSSA"),
    )
    document["typing_result"] = [
        report("virulencefinder", "stx", {"gene_symbol": "stx1, stx2"}),
        report("serotypefinder", "o_type", {"sequence_name": "O157"}),
        report("serotypefinder", "h_type", {"sequence_name": "H7"}),
    ]
    stale = {"pvl": "PVL neg", "mrsa": "MSSA", "stx": "-", "oh": "-:-"}
    document["analysis_summary"] = stale
    collection = summary_db.sample_collection
    await collection.insert_many([document, {**document, "sample_id": "example-untouched"}])

    script = Path(__file__).resolve().parents[3] / "scripts/refresh_sample_summary.py"
    run = runpy.run_path(str(script))["run"]

    @asynccontextmanager
    async def get_test_db():
        yield summary_db

    monkeypatch.setitem(run.__globals__, "get_db_connection", get_test_db)
    sample_ids = ["example-refresh", "example-missing"]
    expected = {"pvl": "PVL pos", "mrsa": "MRSA", "stx": "stx1, stx2", "oh": "O157:H7"}

    await run(sample_ids, apply=False)
    output = capsys.readouterr().out
    assert "example-refresh" not in output
    preview, missing, totals = map(json.loads, output.splitlines())
    assert preview["before"] == stale
    assert preview["after"] == expected
    assert preview["sources"]["pvl"] == {"software": "amrfinder", "status": "parsed"}
    assert preview["sources"]["amr"] == [{"software": "resfinder", "status": "parsed"}]
    assert missing == {"sample": 2, "status": "missing"}
    assert totals == {
        "mode": "preview",
        "matched": 1,
        "missing": 1,
        "would_update": 1,
        "updated": 0,
    }
    before = await collection.find_one({"sample_id": "example-refresh"})
    assert before["analysis_summary"] == stale

    await run(sample_ids, apply=True)
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["updated"] == 1
    after = await collection.find_one({"sample_id": "example-refresh"})
    assert after == {**before, "analysis_summary": expected}
    untouched = await collection.find_one({"sample_id": "example-untouched"})
    assert untouched["analysis_summary"] == stale

    summaries = await get_samples_summary(
        summary_db,
        MANIFEST,
        match={"sample_id": "example-refresh"},
        fields=list(expected),
        sort="sample_id",
        limit=0,
    )
    assert summaries.data == [expected]

    await run(sample_ids, apply=True)
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["updated"] == 0
