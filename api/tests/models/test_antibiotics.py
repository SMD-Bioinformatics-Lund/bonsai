"""Antibiotics called by TB-Profiler are in the antibiotic list."""

import pytest

from bonsai_api.models.antibiotics import ANTIBIOTICS


@pytest.mark.parametrize(
    "name,family",
    [
        ("cycloserine", "analog of d-alanine"),
        ("terizidone", "analog of d-alanine"),
        ("prothionamide", "thioamide"),
        ("pretomanid", "nitroimidazole"),
        ("rifapentine", "rifamycin"),
    ],
)
def test_tbprofiler_drugs_are_listed(name, family):
    antibiotic = next(ant for ant in ANTIBIOTICS if ant.name == name)

    assert antibiotic.family.value == family


def test_cycloserine_is_not_listed_with_the_d_prefix():
    assert all(ant.name != "d-cycloserine" for ant in ANTIBIOTICS)
