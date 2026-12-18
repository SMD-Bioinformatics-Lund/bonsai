"""Inspect and refresh the report-derived fields on selected samples."""

from typing import Any

from bonsai_api.db import Database
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.results import UpdateResult

from .builder.analysis_summary import ANALYSIS_SUMMARY_SOURCES, ANALYSIS_SUMMARY_VALUES

SUMMARY_ANALYSIS_TYPES = frozenset(
    {"species_prediction", "virulence", "amr", "stx", "o_type", "h_type"}
)


async def preview_analysis_summaries(
    db: Database, sample_ids: list[str]
) -> list[dict[str, Any]]:
    """Return stored and calculated summary values without writing."""
    cursor = await db.sample_collection.aggregate(
        [
            {"$match": {"sample_id": {"$in": sample_ids}}},
            {
                "$project": {
                    "_id": 0,
                    "sample_id": 1,
                    "before": {"$ifNull": ["$analysis_summary", None]},
                    "after": ANALYSIS_SUMMARY_VALUES,
                    "sources": ANALYSIS_SUMMARY_SOURCES,
                }
            },
        ]
    )
    return await cursor.to_list(None)


async def refresh_analysis_summaries(
    db: Database, sample_ids: list[str], *, session: AsyncClientSession | None = None
) -> UpdateResult:
    """Recalculate the summary from each document at the time of the write."""
    return await db.sample_collection.update_many(
        {"sample_id": {"$in": sample_ids}},
        [{"$set": {"analysis_summary": ANALYSIS_SUMMARY_VALUES}}],
        session=session,
    )
