"""The all-samples overview requests and renders a bounded column set."""

import re
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from bonsai_app.blueprints.groups import views
from bonsai_app.extensions import login_manager


OVERVIEW_IDS = [
    "sample_id", "sample_name", "lims_id", "assay",
    "sequencing_run", "bracken_scientific_name", "qc_status", "comments",
    "mlst_sequence_type", "groups", "created_at", "sequencing_date", "analysis_date",
    "external_sample_id",
]


def sample_table_html(response):
    return response.get_data(as_text=True).split('<table id="sample-table"', 1)[1].split("</table>", 1)[0]


@pytest.fixture
def overview_client(app, user_obj, monkeypatch):
    column_types = {"qc_status": "object", "comments": "object", "tags": "object",
                    "created_at": "date", "sequencing_date": "date", "analysis_date": "date",
                    "postalignqc_pct_above_x": "object", "groups": "object",
                    "quast_n50": "number"}
    # A visible extra column must not automatically expand the overview either.
    ids = OVERVIEW_IDS + [
        "tags", "stx", "oh", "pvl", "mrsa", "postalignqc_pct_above_x", "quast_n50",
    ]
    columns = [
        {"id": key, "label": key, "type": column_types.get(key, "string"),
         "sortable": True, "default_visible": key not in OVERVIEW_IDS or key == "external_sample_id"}
        for key in reversed(ids)
    ]
    sample = {
        "sample_id": "sample-1", "sample_name": "Example sample", "lims_id": "lab-123",
        "external_sample_id": "EXTERNAL-456",
        "qc_status": {"status": "passed"}, "tags": [], "comments": [],
        "pvl": "PVL pos", "mrsa": "MRSA",
        "created_at": "2026-10-15T12:34:56", "mlst_sequence_type": 0,
        "sequencing_date": "2026-10-11T08:13:52", "analysis_date": "2026-10-14T16:21:03",
        "stx": "stx1, stx2", "oh": "O157:H7",
        "groups": [
            {"id": "group-1", "display_name": "Example group"},
            {"id": "group-2", "display_name": "Second group"},
        ],
        "postalignqc_pct_above_x": {"10": "excluded-coverage-value"},
        "quast_n50": 123456789,
    }
    response = SimpleNamespace(data={"data": [sample]})
    api = SimpleNamespace(
        get_valid_summary_columns=Mock(return_value={"columns": columns}),
        request_json=Mock(return_value=response),
        get_sample_summaries=Mock(),
    )
    monkeypatch.setattr(views, "get_api_client", lambda: api)
    monkeypatch.setitem(login_manager.__dict__, "_user_callback", lambda _id: user_obj)
    app.jinja_env.globals["asset_url"] = lambda name: f"/static/{name}"
    with app.test_client(user=user_obj) as client:
        yield client, api, response, sample


def test_overview_requests_only_selected_fields_and_renders_all_of_them(overview_client):
    client, api, _, _ = overview_client
    response = client.get("/groups")
    assert response.status_code == 200
    api.request_json.assert_called_once_with(
        "POST", "samples/summary",
        json={"fields": OVERVIEW_IDS, "sort": "-created_at", "limit": 0, "offset": 0},
        expected_status=(200,),
    )
    api.get_sample_summaries.assert_not_called()
    table = sample_table_html(response)
    assert re.findall(r'data-column-id="([^"]+)"', table) == OVERVIEW_IDS
    assert table.count('data-visible="true"') == len(OVERVIEW_IDS) - 1
    assert table.count("<td") == len(OVERVIEW_IDS)
    for column_id in ("external_sample_id",):
        header = re.search(rf'<th\s+data-column-id="{column_id}"[^>]*>', table).group()
        assert 'data-visible="false"' in header
        assert 'data-searchable="true"' in header
        assert 'data-filterable="true"' in header
    qc_header = re.search(r'<th\s+data-column-id="qc_status"[^>]*>', table).group()
    assert 'data-searchable="true"' in qc_header
    assert "EXTERNAL-456" in table
    assert "Example group" in table
    assert "Second group" in table
    for date in ("2026-10-11", "2026-10-14", "2026-10-15"):
        assert f">{date}</td>" in table
    assert "PVL pos" not in table
    assert "MRSA" not in table
    assert "stx1, stx2" not in table
    assert "O157:H7" not in table
    assert '<a href="/sample/sample-1">Open</a>' in table
    assert b"excluded-coverage-value" not in response.data
    assert b"123,456,789" not in response.data


def test_overview_keeps_all_samples_and_existing_cell_formatting(overview_client):
    client, _, response, sample = overview_client
    response.data = {"data": [
        {**sample, "sample_id": f"sample-{i}", "sample_name": "<script>unsafe</script>"}
        for i in range(5000)
    ]}
    result = client.get("/groups")
    assert result.status_code == 200
    table = sample_table_html(result)
    rows = re.findall(r'<tr id="([^"]+)"[^>]*>(.*?)</tr>', table, re.DOTALL)
    assert len(rows) == 5000
    assert rows[-1][0] == "sample-4999"
    cells = re.findall(r'<td\b([^>]*)>(.*?)</td>', rows[0][1], re.DOTALL)
    assert len(cells) == len(OVERVIEW_IDS)
    assert 'data-search="sample-0"' in cells[0][0]
    assert "sample-0" not in re.sub(r"<[^>]+>", "", cells[0][1])
    assert cells[OVERVIEW_IDS.index("mlst_sequence_type")][1].strip() == "0"
    assert 'data-order="2026-10-15T12:34:56"' in cells[OVERVIEW_IDS.index("created_at")][0]
    assert b"&lt;script&gt;unsafe&lt;/script&gt;" in result.data
    assert b"<script>unsafe</script>" not in result.data


def test_empty_overview_still_renders_headers(overview_client):
    client, _, response, _ = overview_client
    response.data = {"data": []}
    result = client.get("/groups")
    assert result.status_code == 200
    table = sample_table_html(result)
    assert re.findall(r'data-column-id="([^"]+)"', table) == OVERVIEW_IDS
    assert '<tr id=' not in table


def test_overview_requires_login(app):
    assert app.test_client().get("/groups").status_code == 302


def test_group_renders_configured_staphylococcus_columns(overview_client):
    client, api, api_response, sample = overview_client
    api.get_group = Mock(
        return_value=SimpleNamespace(
            display_name="Staphylococcus",
            table_columns=["sample_name", "pvl", "mrsa"],
            description=None,
            modified_at=sample["created_at"],
        )
    )
    columns = [
        {
            "id": column_id,
            "label": label,
            "type": "string",
            "sortable": True,
            "visible": True,
        }
        for column_id, label in [
            ("sample_name", "Name"),
            ("pvl", "PVL"),
            ("mrsa", "MRSA/MSSA"),
        ]
    ]
    api.get_valid_group_columns = Mock(
        return_value=[
            SimpleNamespace(visible=True, locked=False, model_dump=Mock(return_value=column))
            for column in columns
        ]
    )
    api_response.data = {"data": [{**sample, "pvl": "PVL pos", "mrsa": "MRSA"}]}
    api.get_sample_summaries.return_value = api_response.data

    response = client.get("/groups/group-1")

    assert response.status_code == 200
    api.get_valid_group_columns.assert_called_once_with(group_id="group-1", include_invisible=True)
    api.get_valid_summary_columns.assert_not_called()
    api.get_sample_summaries.assert_called_once_with(group_id="group-1", limit=None)
    api.request_json.assert_not_called()
    table = sample_table_html(response)
    assert 'data-column-id="pvl"' in table
    assert 'data-column-id="mrsa"' in table
    assert "PVL pos" in table
    assert "MRSA" in table
