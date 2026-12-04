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


def test_manifest_exposes_group_specific_defaults():
    public = ManifestOutput.from_internals(MANIFEST).model_dump(mode="json", exclude_none=True)
    columns = {column["id"]: column for column in public["columns"]}

    assert columns["pvl"]["default_group_keys"] == ["saureus", "staphylococcus"]
    assert columns["mrsa"]["default_group_keys"] == ["saureus", "staphylococcus"]
    assert "default_group_keys" not in columns["stx"]
    assert "default_group_keys" not in columns["oh"]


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
    assert columns[-1].visible is False

    visible_columns = await build_column_overrides(group, MANIFEST, preset="default")
    assert [column.id for column in visible_columns] == ["sample_id", "sample_name"]

    group.allowed_columns.column_ids.remove("quast_n50")
    columns = await build_column_overrides(
        group, MANIFEST, preset="default", include_invisible=True
    )
    assert [column.id for column in columns] == ["sample_id", "sample_name"]


@pytest.mark.asyncio
async def test_explicit_preset_visibility_takes_precedence():
    group = GroupRecordDb(
        core=GroupCore(group_id="test-group", group_key="test", display_name="Test"),
        allowed_columns=GroupAllowed(column_ids=["sample_id", "quast_n50"]),
    )
    group.presets.items.append(
        GroupPreset(
            preset_id="default",
            label="Default",
            overrides=[ColumnOverride(id="quast_n50", visible=True)],
        )
    )

    columns = await build_column_overrides(group, MANIFEST, preset="default")
    assert [column.id for column in columns] == ["sample_id", "quast_n50"]
    assert columns[-1].visible is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("group_key", "expected"),
    [("saureus", ["pvl", "mrsa"]), ("staphylococcus", ["pvl", "mrsa"]), ("ecoli", [])],
)
async def test_staphylococcus_summary_column_defaults(group_key, expected):
    group = GroupRecordDb(
        core=GroupCore(group_id="test-group", group_key=group_key, display_name="Test"),
    )
    columns = await build_column_overrides(group, MANIFEST)
    assert [column.id for column in columns if column.id in ("pvl", "mrsa")] == expected

    group.allowed_columns.column_ids = ["sample_id", "pvl"]
    group.presets.items.append(
        GroupPreset(
            preset_id="default",
            label="Default",
            overrides=[ColumnOverride(id="pvl", visible=False)],
        )
    )
    columns = await build_column_overrides(group, MANIFEST, include_invisible=True)
    assert [column.id for column in columns] == ["sample_id", "pvl"]
    assert columns[-1].visible is False
