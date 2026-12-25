"""TbProfiler drug interpretation and resistance levels are shown on the cards."""

import pytest
from bs4 import BeautifulSoup

V7_RESULT = {
    "phenotypes": {"susceptible": ["bedaquiline"], "resistant": ["isoniazid"]},
    "genes": [],
    "variants": [
        {
            "id": 1,
            "reference_sequence": "katG",
            "accession": "transcript:Rv1908c",
            "start": 2155168,
            "depth": 40,
            "frequency": 1,
            "variant_effect": "missense_variant",
            "hgvs_nt_change": "c.944G>C",
            "hgvs_aa_change": "p.Ser315Thr",
            "curation": None,
            "phenotypes": [
                {
                    "name": "isoniazid",
                    "resistance_level": "high",
                    "annotation_type": "tool",
                    "note": "Assoc w R",
                    "source": "WHOv3",
                    "reference": ["High-level resistance"],
                }
            ],
        }
    ],
    "drug_interpretations": [
        {
            "drug": "isoniazid",
            "interpretation": "R (high)",
            "resistance_level": "high",
            "mechanisms": ["katG:p.Ser315Thr"],
            "comments": ["High-level resistance"],
            "intrinsic": False,
        },
        {
            "drug": "cycloserine",
            "interpretation": "R",
            "resistance_level": None,
            "mechanisms": ["intrinsic_resistance", "cycA:p.Gly122Ser"],
            "comments": ["M. bovis BCG is intrinsically resistant to cycloserine"],
            "intrinsic": True,
        },
    ],
    "notes": ["M. bovis BCG is intrinsically resistant to cycloserine"],
    "resistance_type": "Pre-XDR-TB",
}

V6_RESULT = {
    "phenotypes": {"susceptible": [], "resistant": ["isoniazid"]},
    "genes": [],
    "variants": V7_RESULT["variants"],
    "drug_interpretations": [],
    "notes": [],
    "resistance_type": None,
}


def render_card(app, result, extended=False):
    template = app.jinja_env.from_string(
        '{% from "cards.html" import tbprofiler_amr_prediction with context %}'
        "{{ tbprofiler_amr_prediction(analysis, extended=extended) }}"
    )
    analysis = {
        "software": "tbprofiler",
        "analysis_type": "amr",
        "analysis_id": "analysis-1",
        "result": result,
    }
    with app.test_request_context():
        page = template.render(
            analysis=analysis,
            extended=extended,
            sample={"sample_id": "sample-1"},
            display_igv=False,
        )
    return BeautifulSoup(page, "html.parser")


def test_drug_interpretation_is_shown_with_level_and_mechanism(app):
    page = render_card(app, V7_RESULT)
    text = page.get_text(" ", strip=True)

    assert "Drug interpretation" in text
    assert "Pre-XDR-TB" in text
    assert "R (high)" in text
    assert "katG:p.Ser315Thr" in text
    assert "Intrinsic" in text
    assert "intrinsic_resistance" not in text
    assert "M. bovis BCG is intrinsically resistant to cycloserine" in text


def test_v6_result_shows_no_drug_interpretation(app):
    page = render_card(app, V6_RESULT)
    text = page.get_text(" ", strip=True)

    assert "Drug interpretation" not in text
    assert "Variants" in text


@pytest.mark.parametrize("level,tag", [("high", "HI"), ("low", "LO")])
def test_variant_row_tags_the_resistance_level(app, level, tag):
    result = {**V7_RESULT, "variants": [{**V7_RESULT["variants"][0]}]}
    result["variants"][0]["phenotypes"] = [
        {**V7_RESULT["variants"][0]["phenotypes"][0], "resistance_level": level}
    ]

    page = render_card(app, result)
    badges = [badge.get_text(strip=True) for badge in page.select("span.badge")]

    assert tag in badges


def test_variant_row_shows_the_catalogue_comment(app):
    page = render_card(app, V7_RESULT)
    titles = [element.get("data-bs-title") for element in page.select("i[data-bs-title]")]

    assert "High-level resistance" in titles


def test_selected_variant_carries_the_drug_resistance_level(app):
    page = render_card(app, V7_RESULT, extended=True)
    checkbox = page.select_one("input[data-variant-id]")

    assert checkbox["data-resistance-level"] == "high"
