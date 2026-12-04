"""Declaration of views for groups"""

import json
import logging
from typing import Any
from urllib.parse import urlparse

from bonsai_libs.api_client.bonsai.models import CreateGroupInput
from bonsai_libs.api_client.core.exceptions import ApiError
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from pydantic import ValidationError
from requests.exceptions import HTTPError

from bonsai_app.config import settings
from bonsai_app.bonsai_api import get_api_client
from bonsai_app.models import (
    BadSampleQualityAction,
    PhenotypeType,
    QualityControlResult,
)

from .controller import build_updated_presets, format_tablular_data

LOG = logging.getLogger(__name__)

# Keep the all-samples overview focused; detailed metrics belong in the QC view.
DEFAULT_OVERVIEW_COLUMN_IDS = (
    "sample_id",
    "sample_name",
    "lims_id",
    "assay",
    "sequencing_run",
    "bracken_scientific_name",
    "qc_status",
    "comments",
    "tags",
    "mlst_sequence_type",
    "stx",
    "oh",
    "created_at",
)

OPTIONAL_OVERVIEW_COLUMN_IDS = ("external_sample_id",)

DEFAULT_QC_COLUMN_IDS = (
    "sample_id",
    "sample_name",
    "sequencing_run",
    "created_at",
    "analysis_date",
    "qc_status",
    "quast_n50",
    "quast_n_contigs",
    "quast_total_length",
    "postalignqc_median_cov",
    "postalignqc_n_reads",
    "postalignqc_coverage_10",
    "postalignqc_coverage_30",
    "chewbacca_n_missing",
)


def get_qc_table_columns(client: Any) -> list[dict[str, Any]]:
    """Resolve the default QC view from the API's summary manifest."""
    columns = client.get_valid_summary_columns()["columns"]
    by_id = {column["id"]: column for column in columns}
    return [
        {**by_id[column_id], "default_visible": True}
        for column_id in DEFAULT_QC_COLUMN_IDS
    ]


groups_bp = Blueprint(
    "groups",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/groups/static",
)


def _get_group_table_columns(
    client: Any, group_info: Any, group_id: str
) -> list[dict[str, Any]]:
    """Resolve the effective column configuration for a group table."""
    if not group_info.table_columns:
        column_info = client.get_valid_summary_columns()
        columns = column_info.get("columns")
        if not isinstance(columns, list) or not columns:
            raise ValueError("Summary column configuration did not contain any columns")

        has_group_defaults = any(
            group_info.group_key in (column.get("default_group_keys") or ())
            for column in columns
        )
        if not has_group_defaults:
            return [column for column in columns if not column.get("default_group_keys")]

    columns = client.get_valid_group_columns(group_id=group_id, include_invisible=True)
    # Honor locked hidden columns and allow temporary toggles for visible columns.
    return [
        column.model_dump(mode="json")
        for column in columns
        if column.visible or not column.locked
    ]


def _api_error_status(error: ApiError) -> int:
    """Return an HTTP status suitable for a failed upstream API request."""
    if isinstance(error.status, int) and 400 <= error.status <= 599:
        return error.status
    return 502


@groups_bp.route("/groups")
@login_required
def groups() -> str:
    """Generate page that displays groups and all samples.

    :return: generated HTML page
    :rtype: str
    """
    # if not valid token
    if current_user.get_id() is None:
        LOG.info(
            "User not logged in: %s %s", current_user.first_name, current_user.last_name
        )
        return redirect(url_for("public.index"))

    client = get_api_client()
    manifest = client.get_valid_summary_columns()
    by_id = {column["id"]: column for column in manifest["columns"]}
    column_ids = [*DEFAULT_OVERVIEW_COLUMN_IDS, *OPTIONAL_OVERVIEW_COLUMN_IDS]
    columns = [
        {**by_id[column_id], "default_visible": column_id in DEFAULT_OVERVIEW_COLUMN_IDS}
        for column_id in column_ids
    ]
    response = client.request_json(
        "POST", "samples/summary",
        json={
            "fields": column_ids,
            "sort": "-created_at",
            "limit": 0,
            "offset": 0,
        },
        expected_status=(200,),
    )
    samples_info = response.data or {}

    bad_qc_actions = [member.value for member in BadSampleQualityAction]

    # generate table data
    table_data = format_tablular_data(samples_info["data"], columns)

    return render_template(
        "groups.html",
        title="Groups",
        table_data=table_data,
        token=current_user.token,
        bad_qc_actions=bad_qc_actions,
    )


@groups_bp.route("/groups/create", methods=["GET"])
@groups_bp.route("/groups/<group_id>/edit", methods=["GET"])
@login_required
def group_editor_view(group_id: str | None = None):
    client = get_api_client()
    groups = client.get_groups()

    return render_template(
        "edit_groups.html",
        mode="create" if group_id is None else "edit",
        group_id=group_id,
        groups=groups,
        api_base_url=settings.api_external_url,
        access_token=current_user.token,
        refresh_token="",
    )


@groups_bp.route("/groups/edit_old", methods=["GET", "POST"])
@groups_bp.route("/groups/edit_old/<group_id>", methods=["GET", "POST"])
@login_required
def edit_groups_old(group_id: str | None = None):
    """Generate edit groups view

    :param group_id: Group id, defaults to None
    :type group_id: str, optional
    :return: generated HTML page
    :rtype: str
    """
    # if not valid token or if user is not admin
    if current_user.get_id() is None or not current_user.is_admin:
        return redirect(url_for("public.index"))

    client = get_api_client()
    all_groups = client.get_groups()

    # remove group from database
    if request.method == "POST":
        # if a group should be removed
        if "input-remove-group" in request.form:
            try:
                client.delete_group(group_id=request.form.get("input-remove-group"))
                flash("Group updated", "success")
            except HTTPError as err:
                flash(f"An error occurred when updating group, {err}", "danger")
            return redirect(url_for("groups.group_editor_view"))
        elif "input-update-group" in request.form:
            updated_data = json.loads(request.form.get("input-update-group"))
            try:
                client.update_group_core_info(
                    group_id=group_id,
                    name=updated_data.get("display_name", None),
                    description=updated_data.get("description", None),
                )
                preset = build_updated_presets(updated_data)
                client.update_group_presets(
                    group_id=group_id, set_default=True, preset=preset
                )
                flash("Group updated", "success")
                return redirect(url_for("groups.group_editor_view", group_id=group_id))
            except HTTPError as err:
                flash(f"An error occurred when updating group, {err}", "danger")
        elif "input-create-group" in request.form:
            raw_data = json.loads(request.form.get("input-create-group", {}))
            try:
                # cast as input object
                input_data = CreateGroupInput.model_validate(raw_data)

                client.create_group(input_data)
                flash("Group updated", "success")
                return redirect(url_for("groups.group_editor_view", group_id=group_id))
            except HTTPError as err:
                flash(f"An error occurred when updating group, {err}", "danger")
            except ValidationError as err:
                LOG.error("Invalid group format: %s", err)
                flash(f"An error occurred when updating group, {err}", "danger")

    # get valid phenotypes
    valid_phenotypes = {
        entry.name.lower().capitalize().replace("_", " "): entry.value
        for entry in PhenotypeType.__members__.values()
    }

    # annotate if column previously have been selected
    if group_id is not None:
        columns = [
            column.model_dump(mode="json")
            for column in client.get_valid_group_columns(
                group_id=group_id, include_invisible=True
            )
        ]
    else:
        manifest_cols = client.get_valid_summary_columns()
        columns = manifest_cols["columns"]

    valid_cols_idx = {col["id"]: col for col in columns}
    return render_template(
        "edit_groups.html",
        title="Groups",
        selected_group=group_id,
        groups=all_groups["data"],
        valid_columns=list(valid_cols_idx.values()),
        valid_phenotypes=valid_phenotypes,
    )


@groups_bp.route("/groups/<group_id>")
@login_required
def group(group_id: str) -> str:
    """Group view.

    :param group_id: Group id
    :type group_id: str
    :return: html page
    :rtype: str
    """
    # check if qc metrics should be displayed
    display_qc: bool = request.args.get(
        "qc", False, type=lambda val: val.lower() == "true"
    )

    # query API for sample info
    client = get_api_client()
    try:
        # get column definition to use
        group_info = client.get_group(group_id=group_id)
    except ApiError as error:
        LOG.exception("Unable to load group %s from the API", group_id)
        abort(
            _api_error_status(error),
            description=f"Unable to load group {group_id}",
        )

    try:
        columns = (
            get_qc_table_columns(client) if display_qc
            else _get_group_table_columns(client, group_info, group_id)
        )
    except ApiError as error:
        LOG.exception("Unable to load column configuration for group %s", group_id)
        abort(
            _api_error_status(error),
            description=f"Unable to load column configuration for group {group_id}",
        )
    except (AttributeError, KeyError, TypeError, ValueError, ValidationError):
        LOG.exception("Invalid column configuration for group %s", group_id)
        abort(
            502,
            description=f"Invalid column configuration for group {group_id}",
        )

    try:
        if display_qc:
            response = client.request_json(
                "POST", "samples/summary",
                json={
                    "group_id": group_id,
                    "fields": [column["id"] for column in columns],
                    "sort": "-created_at",
                    "limit": 0,
                    "offset": 0,
                },
                expected_status=(200,),
            )
            samples_info = response.data or {}
        else:
            samples_info = client.get_sample_summaries(group_id=group_id, limit=None)
    except ApiError as error:
        LOG.exception("Unable to load samples for group %s", group_id)
        abort(_api_error_status(error), description=f"Unable to load group {group_id}")

    # Pre-select samples in sample table:
    selected_samples = request.args.getlist("samples")

    bad_qc_actions = [member.value for member in BadSampleQualityAction]

    # generate table data
    table_data = format_tablular_data(samples_info["data"], columns)

    title = f"Group - {group_info.display_name}"
    if display_qc:
        title += " - QC results"
    return render_template(
        "group.html",
        title=title,
        group_id=group_id,
        group_name=group_info.display_name,
        bad_qc_actions=bad_qc_actions,
        selected_samples=selected_samples,
        group_desc=group_info.description,
        table_data=table_data,
        table_definition=group_info.table_columns,
        modified=group_info.modified_at,
        display_qc=display_qc,
        token=current_user.token,
    )


@groups_bp.route("/groups/qc_status", methods=["POST"])
@login_required
def update_qc_classification():
    """Update the quality control report of one or more samples.

    Redirects back to groups.groups and preserves table selection
    """

    selected_samples = request.form.getlist("qc-selected-samples")

    LOG.debug("Processing request to set QC for %s", selected_samples)

    if not selected_samples:
        LOG.warning("Received request to set QC but no selected samples")
        flash(
            "No samples selected for QC status update. Please choose at least one sample.",
            "warning",
        )

    client = get_api_client()

    # build data to store in db
    result = request.form.get("qc-validation", None)
    if result in {QualityControlResult.PASSED.value, QualityControlResult.UNPROCESSED.value}:
        action = None
        comment = ""
    elif result == QualityControlResult.FAILED.value:
        comment = request.form.get("qc-comment", "")
        action = request.form.get("qc-action", "")
    else:
        raise ValueError(f"Unknown value of qc classification, {result}")

    for sample_id in selected_samples:
        try:
            client.update_sample_qc_classification(
                sample_id=sample_id,
                status=result,
                action=action,
                comment=comment,
            )
        except Exception as error:
            LOG.exception(
                "Encountered error when updating QC status for sample %s:", sample_id
            )
            flash(str(error), "danger")

    # add sample ids as params to referrer url
    url = urlparse(request.referrer)
    sample_id_param = "&".join([f"samples={sid}" for sid in selected_samples])
    upd_url = url._replace(query=sample_id_param).geturl()
    return redirect(upd_url)
