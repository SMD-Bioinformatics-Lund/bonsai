"""Column relevance is based on sample values rather than rendered placeholders."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from bs4 import BeautifulSoup

from bonsai_app.blueprints.groups.controller import format_tablular_data
from bonsai_app.blueprints.groups.views import _get_group_table_columns
from bonsai_app.summary_columns import has_value


@pytest.mark.parametrize("value", [None, "", "  ", "-", "-:-", [], {}, {"x": None}, [""]])
def test_empty_values_are_not_relevant(value):
    assert not has_value(value)


@pytest.mark.parametrize("value", [0, False, "unknown", [0], {"x": False}])
def test_falsy_measurements_are_relevant(value):
    assert has_value(value)


@pytest.mark.parametrize(
    ("value", "display", "original"),
    [
        (98.12345678901234, "98.12", "98.12345678901234"),
        (91.98765432109876, "91.99", "91.98765432109876"),
        (0, "0", "0"),
        (1234567, "1,234,567", "1,234,567"),
        ("-", "-", "-"),
    ],
)
def test_group_number_cell_limits_display_precision(app, value, display, original):
    template = app.jinja_env.from_string(
        '{% from "cell_fmt.html" import number_renderer %}{{ number_renderer(value) }}'
    )
    cell = BeautifulSoup(template.render(value=value), "html.parser").find("td")

    assert cell.get_text(strip=True) == display
    assert cell["data-order"] == original
    expected_search = original if display == original else f"{original} {display}"
    assert cell["data-search"] == expected_search


def test_group_number_column_uses_original_values_in_search_builder(app):
    template = app.jinja_env.from_string(
        '{% from "shared.html" import sample_table %}{{ sample_table(table_data) }}'
    )
    table_data = format_tablular_data(
        [{"sample_id": "sample-1", "coverage": 91.987}],
        [{"id": "coverage", "label": "Coverage", "type": "number", "sortable": True}],
    )
    header = BeautifulSoup(template.render(table_data=table_data), "html.parser").find("th")
    sources = json.loads(header["data-data"])

    assert sources["filter"] == "0.@data-search"
    assert sources["sort"] == "0.@data-order"
    assert json.loads(header["data-search-builder"])["orthogonal"] == "sort"


def test_group_filters_keep_populated_columns_without_changing_layout():
    columns = [
        {
            "id": column_id, "label": column_id, "type": "number",
            "sortable": True, "default_visible": False,
        }
        for column_id in ("sample_id", "absent", "zero", "partial", "disabled")
    ]
    columns[-1]["filterable"] = False
    table = format_tablular_data(
        [
            {"sample_id": "a", "zero": 0, "partial": None, "disabled": 5},
            {"sample_id": "b", "partial": 3},
        ],
        columns,
    )
    assert [col.id for col in table.columns if col.filterable] == ["zero", "partial"]
    assert [col.id for col in table.columns] == [col["id"] for col in columns]
    assert all(not col.visible for col in table.columns)


@pytest.mark.parametrize("visible", [True, False])
def test_group_column_uses_effective_visibility(visible):
    table = format_tablular_data(
        [{"sample_id": "sample-1", "quast_n50": 1000}],
        [{
            "id": "quast_n50", "label": "N50", "type": "number", "sortable": True,
            "default_visible": not visible, "visible": visible,
        }],
    )
    assert table.columns[0].visible is visible


@pytest.mark.parametrize(
    ("visible", "locked", "included"),
    [(False, False, True), (False, True, False), (True, True, True)],
)
def test_group_table_includes_columns_available_to_toggle(visible, locked, included):
    column = {
        "id": "quast_n50", "default_visible": False, "visible": visible, "locked": locked,
    }
    api = Mock()
    api.get_valid_group_columns.return_value = [
        SimpleNamespace(**column, model_dump=lambda **_: column),
    ]

    columns = _get_group_table_columns(api, SimpleNamespace(table_columns=["quast_n50"]), "group-1")

    api.get_valid_group_columns.assert_called_once_with(group_id="group-1", include_invisible=True)
    assert columns == ([column] if included else [])
