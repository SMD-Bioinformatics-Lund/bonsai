"""Group Summary resolves the editor's saved column selection."""

import pytest
from bonsai_api.crud.builder.summary_manifest import MANIFEST
from bonsai_api.crud.builder.types import ManifestOutput
from bonsai_api.models.group import (
    ColumnOverride,
    GroupAllowed,
    GroupCore,
    GroupPreset,
    GroupRecordDb,
)
from bonsai_api.services.group_service import build_column_overrides


@pytest.mark.asyncio
async def test_staphylococcus_columns_are_optional_without_a_group_selection():
    public = ManifestOutput.from_internals(MANIFEST).model_dump(mode="json", exclude_none=True)
    columns = {column["id"]: column for column in public["columns"]}

    assert columns["pvl"]["default_visible"] is False
    assert columns["mrsa"]["default_visible"] is False

    group = GroupRecordDb(
        core=GroupCore(group_id="test-group", group_key="test", display_name="Test"),
    )
    visible_columns = await build_column_overrides(group, MANIFEST)
    assert {column.id for column in visible_columns}.isdisjoint({"pvl", "mrsa"})


@pytest.mark.asyncio
async def test_adding_and_removing_a_default_hidden_column():
    group = GroupRecordDb(
        core=GroupCore(group_id="test-group", group_key="test", display_name="Test"),
        allowed_columns=GroupAllowed(column_ids=["sample_id", "sample_name"]),
    )

    group.allowed_columns.column_ids.append("quast_n50")
    columns = await build_column_overrides(
        group, MANIFEST, preset="default", include_invisible=True
    )
    assert [column.id for column in columns] == ["sample_id", "sample_name", "quast_n50"]
    assert columns[-1].visible is True

    visible_columns = await build_column_overrides(group, MANIFEST, preset="default")
    assert [column.id for column in visible_columns] == [
        "sample_id",
        "sample_name",
        "quast_n50",
    ]

    group.allowed_columns.column_ids.remove("quast_n50")
    columns = await build_column_overrides(
        group, MANIFEST, preset="default", include_invisible=True
    )
    assert [column.id for column in columns] == ["sample_id", "sample_name"]


@pytest.mark.asyncio
async def test_explicit_preset_visibility_takes_precedence():
    group = GroupRecordDb(
        core=GroupCore(group_id="test-group", group_key="test", display_name="Test"),
        allowed_columns=GroupAllowed(
            column_ids=["sample_id", "external_sample_id", "quast_n50"]
        ),
    )
    group.presets.items.append(
        GroupPreset(
            preset_id="default",
            label="Default",
            overrides=[
                ColumnOverride(id="external_sample_id", visible=True),
                ColumnOverride(id="quast_n50", visible=False),
            ],
        )
    )

    columns = await build_column_overrides(group, MANIFEST, preset="default")
    assert [column.id for column in columns] == ["sample_id", "external_sample_id"]


@pytest.mark.asyncio
async def test_group_selection_shows_staphylococcus_columns_and_keeps_lab_id_optional():
    group = GroupRecordDb(
        core=GroupCore(group_id="test-group", group_key="saureus", display_name="Test"),
        allowed_columns=GroupAllowed(
            column_ids=["sample_id", "external_sample_id", "pvl", "mrsa"]
        ),
    )
    columns = await build_column_overrides(group, MANIFEST, include_invisible=True)
    assert {column.id: column.visible for column in columns} == {
        "sample_id": True,
        "external_sample_id": False,
        "pvl": True,
        "mrsa": True,
    }
