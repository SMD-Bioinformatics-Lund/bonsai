"""Doctor checks all samples and never reports a partial check as clean."""

import csv
import importlib
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from click.testing import CliRunner
from mongomock_motor import AsyncMongoMockClient
from rq.job import JobStatus

from bonsai_api import doctor
from bonsai_api.cli.cli import cli

doctor_cli = importlib.import_module("bonsai_api.cli.doctor")


@pytest.fixture
def database(monkeypatch):
    collection = AsyncMongoMockClient().db.samples

    @asynccontextmanager
    async def connect():
        yield SimpleNamespace(sample_collection=collection)

    monkeypatch.setattr(doctor, "get_db_connection", connect)
    monkeypatch.setattr(
        doctor, "check_worker", AsyncMock(return_value={"findings": [], "errors": []})
    )
    return collection


def sample(sid, assay="wgs"):
    return {
        "sample_id": sid,
        "external_sample_id": f"lab-{sid}",
        "lims_id": f"lims-{sid}",
        "last_pipeline_run_id": "current",
        "pipeline_runs": [
            {"pipeline_run_id": "old", "assay": "old-assay"},
            {"pipeline_run_id": "current", "assay": assay},
        ],
    }


@pytest.mark.asyncio
async def test_all_records_are_checked_without_pagination(database):
    await database.insert_many([sample(str(i)) for i in range(125)])
    progress = []
    report = await doctor.run_check(progress=progress.append)
    assert report.checked_samples == report.affected_samples == 125
    assert report.exit_code == 1
    assert await database.count_documents({}) == 125
    assert "Scanned 100 samples..." in progress
    assert progress[-1] == "Sample scan complete: 125 samples."


@pytest.mark.asyncio
@pytest.mark.parametrize("include_alignments", [False, True])
async def test_all_assays_and_samples_are_checked(database, include_alignments):
    await database.insert_many([sample("one"), sample("two", "other")])
    report = await doctor.run_check(include_alignments=include_alignments)
    assert report.checked_samples == 2
    assert {f.sample_id for f in report.findings} == {"one", "two"}
    assert {f.assay for f in report.findings} == {"wgs", "other"}
    expected = {"ska", "minhash"}
    if include_alignments:
        expected.add("alignment")
    for sid in ("one", "two"):
        assert {f.file_type for f in report.findings if f.sample_id == sid} == expected
    assert report.exit_code == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ska_timeout,minhash_timeout", [(60, 60), (300, 60), (60, 180)]
)
async def test_report_uses_parameters_from_minhash_worker(
    database, monkeypatch, ska_timeout, minhash_timeout
):
    await database.insert_one(sample("one") | {"ska_index": "one.skf"})
    worker = AsyncMock(
        side_effect=[
            {"findings": [], "errors": []},
            {
                "findings": [],
                "errors": [],
                "parameters": {"kmer_size": 51, "index_format": "SBT"},
            },
        ]
    )
    monkeypatch.setattr(doctor, "check_worker", worker)

    report = await doctor.run_check(
        ska_timeout=ska_timeout, minhash_timeout=minhash_timeout
    )

    assert report.minhash_parameters == doctor.MinHashParameters(
        kmer_size=51, index_format="SBT"
    )
    timeouts = {call.args[0]: call.kwargs["timeout"] for call in worker.await_args_list}
    assert timeouts == {"ska": ska_timeout, "minhash": minhash_timeout}


def test_alignment_uses_current_resources_and_checks_index(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor.settings, "annotations_dir", str(tmp_path))
    (tmp_path / "reads.bam").write_bytes(b"nonempty")
    doc = {"genomic_resources": [{"type": "alignment", "path": "reads.bam"}]}
    assert [f["file_type"] for f in doctor.check_alignment(doc)] == ["alignment-index"]
    (tmp_path / "reads.bam.bai").touch()
    doc["genomic_resources"][0]["index_path"] = "reads.bam.bai"
    assert doctor.check_alignment(doc)[0]["message"] == "File is empty"
    (tmp_path / "reads.bam.bai").write_bytes(b"index")
    assert doctor.check_alignment(doc) == []
    (tmp_path / "reads.bam").unlink()
    assert [f["file_type"] for f in doctor.check_alignment(doc)] == ["alignment"]


@pytest.mark.asyncio
async def test_worker_errors_leave_local_findings_visible(database, monkeypatch):
    doc = sample("one")
    doc.update(
        ska_index="one.skf",
        genome_signature="signature.sig",
        qc_status={"status": "failed"},
    )
    await database.insert_one(doc)
    worker = AsyncMock(return_value={"findings": [], "errors": ["worker unavailable"]})
    monkeypatch.setattr(doctor, "check_worker", worker)
    report = await doctor.run_check(include_alignments=True)
    assert report.exit_code == 2
    assert report.affected_samples == 1  # Missing alignment is still reported.
    assert worker.await_count == 2
    assert worker.await_args_list[1].args[1][0]["qc_failed"] is True


@pytest.mark.asyncio
async def test_worker_findings_keep_sample_labels_and_assay(database, monkeypatch):
    doc = sample("one")
    doc["ska_index"] = "one.skf"
    await database.insert_one(doc)
    monkeypatch.setattr(
        doctor,
        "check_worker",
        AsyncMock(
            return_value={
                "findings": [
                    {
                        "sample_id": "one",
                        "file_type": "ska",
                        "message": "File is missing",
                        "path": "one.skf",
                    }
                ],
                "errors": [],
            }
        ),
    )
    report = await doctor.run_check()
    assert report.exit_code == 1
    finding = next(f for f in report.findings if f.file_type == "ska")
    assert finding.external_sample_id == "lab-one"
    assert finding.assay == "wgs"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "queue_name,entrypoint,task_kwargs,label",
    [
        ("ska", "ska_service.doctor.check_samples", {}, "SKA"),
        (
            "minhash",
            "minhash_service.tasks.dispatch_job",
            {"task": "doctor_check_samples"},
            "MinHash",
        ),
    ],
)
async def test_finished_worker_returns_serializable_report(
    monkeypatch, queue_name, entrypoint, task_kwargs, label
):
    result = {"findings": [], "errors": []}
    statuses = iter([JobStatus.QUEUED, JobStatus.STARTED, JobStatus.FINISHED])
    job = SimpleNamespace(
        get_status=lambda **kw: next(statuses), return_value=lambda: result
    )
    enqueue = SimpleNamespace(enqueue=Mock(return_value=job))
    monkeypatch.setattr(doctor, "Queue", lambda *a, **kw: enqueue)
    monkeypatch.setattr(doctor.asyncio, "sleep", AsyncMock())
    progress = []
    samples = [{"sample_id": "one"}]
    assert (
        await doctor.check_worker(queue_name, samples, 10, progress.append)
        == result
    )
    enqueue.enqueue.assert_called_once_with(
        entrypoint,
        samples=samples,
        job_timeout=10,
        ttl=10,
        result_ttl=60,
        **task_kwargs,
    )
    assert progress[0] == f"Submitting {label} check for 1 sample..."
    assert any(f"{label} check: queued" in message for message in progress)
    assert any(f"{label} check: running" in message for message in progress)
    assert progress[-1] == f"{label} check complete."


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["failed", "canceled", "stopped", "queued"])
async def test_worker_failure_and_timeout_are_incomplete(monkeypatch, status):
    job = SimpleNamespace(id="job", get_status=lambda **kw: status)
    monkeypatch.setattr(
        doctor, "Queue", lambda *a, **kw: SimpleNamespace(enqueue=lambda *a, **kw: job)
    )
    result = await doctor.check_worker("ska", [{"sample_id": "one"}], timeout=0.01)
    assert result["errors"]
    assert not result["findings"]


@pytest.mark.parametrize(
    "errors,findings,expected",
    [
        ([], [], 0),
        ([], [True], 1),
        (["unavailable"], [True], 2),
        (["unavailable"], [], 2),
    ],
)
def test_report_and_exit_status(monkeypatch, tmp_path, errors, findings, expected):
    report = doctor.DoctorReport(
        checked_samples=1,
        errors=errors,
        findings=[
            doctor.Finding(
                sample_id="one",
                external_sample_id="lab-one",
                assay="wgs",
                file_type="ska",
                message="Missing\nindex",
                path="reads\tone.skf",
            )
            for _ in findings
        ],
    )

    async def fake_check(progress, *, include_alignments, ska_timeout, minhash_timeout):
        assert not include_alignments
        assert ska_timeout == minhash_timeout == 60
        progress("Scanning samples and checking alignment files...")
        return report

    check = AsyncMock(side_effect=fake_check)
    monkeypatch.setattr(doctor_cli, "run_check", check)
    output = tmp_path / "doctor.tsv"
    result = CliRunner(mix_stderr=False).invoke(
        cli, ["doctor", "--output", str(output)]
    )
    assert result.exit_code == expected, result.output
    check.assert_awaited_once()
    assert "Scanning samples" in result.stderr
    assert "Samples checked: 1" in result.output
    assert f"Samples with potential issues: {len(findings)}" in result.output
    assert f"Findings: {len(findings)}" in result.output
    assert f"Incomplete checks: {len(errors)}" in result.output
    assert f"Report written to: {output}" in result.output
    with output.open(newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        rows = list(reader)
        assert "sample_id" in reader.fieldnames  # Also present in a clean report.
    assert len(rows) == len(findings) + len(errors)
    if expected == 0:
        assert "No issues found\n" in result.output
    else:
        assert "No issues found" not in result.output
        if findings:
            assert "  ska: 1" in result.output
            assert "lab-one" not in result.output
            assert rows[0]["sample_id"] == "one"
            assert rows[0]["external_sample_id"] == "lab-one"
            assert rows[0]["assay"] == "wgs"
            assert rows[0]["file_type"] == "ska"
            assert rows[0]["message"] == "Missing\nindex"
            assert rows[0]["path"] == "reads\tone.skf"
            assert rows[0]["status"] == "issue"
        if errors:
            assert "Check incomplete" in result.output
            assert rows[-1]["status"] == "incomplete"
            assert rows[-1]["message"] == "unavailable"
            assert rows[-1]["sample_id"] == ""


@pytest.mark.parametrize(("errors", "exit_code"), [([], 0), (["Worker timed out"], 2)])
def test_alert_always_prints_summary_to_stderr(monkeypatch, errors, exit_code):
    report = doctor.DoctorReport(
        checked_samples=1,
        errors=errors,
        minhash_parameters=doctor.MinHashParameters(kmer_size=51, index_format="SBT"),
    )
    check = AsyncMock(return_value=report)
    monkeypatch.setattr(doctor_cli, "run_check", check)

    result = CliRunner(mix_stderr=False).invoke(
        cli,
        [
            "doctor",
            "--format",
            "alert",
            "--include-alignments",
            "--ska-timeout",
            "300",
            "--minhash-timeout",
            "180",
        ],
    )

    check.assert_awaited_once_with(
        progress=None, include_alignments=True, ska_timeout=300, minhash_timeout=180
    )
    assert result.exit_code == exit_code
    assert result.stdout == ""
    summary, _, details = result.stderr.partition("\n\n")
    assert summary.startswith("Doctor check summary\nSamples checked: 1 (all assays)")
    assert "SKA index files" in summary
    assert "MinHash signature files and search-index membership" in summary
    assert "k-mer size 51, index format SBT" in summary
    assert "Alignment files and indexes (enabled)" in summary
    assert "Samples with potential issues: 0" in summary
    assert "Findings: 0" in summary
    assert f"Incomplete checks: {len(errors)}" in summary
    if errors:
        assert "No issues found" not in summary
        assert details == "Doctor check incomplete\n  Worker timed out\n"
    else:
        assert summary.endswith("No issues found\n")
        assert details == ""


@pytest.mark.parametrize(
    "output",
    [
        "missing/report.tsv",
        pytest.param(
            "/dev/full",
            marks=pytest.mark.skipif(
                not Path("/dev/full").is_char_device(), reason="requires /dev/full"
            ),
        ),
    ],
)
def test_alert_survives_tsv_output_failure(monkeypatch, tmp_path, output):
    report = doctor.DoctorReport(
        findings=[
            doctor.Finding(
                sample_id="one", file_type="ska", message="SKA index file is missing"
            )
        ],
        errors=["MinHash worker timed out"],
    )
    monkeypatch.setattr(doctor_cli, "run_check", AsyncMock(return_value=report))

    result = CliRunner(mix_stderr=False).invoke(
        cli, ["doctor", "--format", "alert", "--output", str(tmp_path / output)]
    )

    assert result.exit_code == 2
    assert result.stdout == ""
    assert "  SKA index file is missing\none\n" in result.stderr
    assert "MinHash worker timed out" in result.stderr
    assert "Could not write report" in result.stderr


@pytest.mark.parametrize(("limit", "listed"), [(None, 20), (1, 1), (0, 0)])
def test_alert_limits_distinct_sample_ids_per_check(
    monkeypatch, tmp_path, limit, listed
):
    findings = [
        doctor.Finding(
            sample_id=f"{check}-{number:02}",
            file_type=check,
            message="File is missing",
        )
        for check in ("minhash", "ska")
        for number in range(52)
    ]
    findings.append(
        doctor.Finding(
            sample_id="minhash-00",
            file_type="minhash-index",
            message="Index entry is missing",
        )
    )
    check = AsyncMock(
        return_value=doctor.DoctorReport(checked_samples=104, findings=findings)
    )
    monkeypatch.setattr(doctor_cli, "run_check", check)
    output = tmp_path / "doctor.tsv"
    args = ["doctor", "--format", "alert", "--output", str(output)]
    if limit is not None:
        args.extend(["--max-samples", str(limit)])

    result = CliRunner(mix_stderr=False).invoke(cli, args)

    check.assert_awaited_once_with(
        progress=None, include_alignments=False, ska_timeout=60, minhash_timeout=60
    )
    assert result.exit_code == 1
    assert result.stdout == ""
    summary, _, details = result.stderr.partition("\n\n")
    assert "Alignment files and indexes (disabled)" in summary
    assert "Samples with potential issues: 104" in summary
    assert "Findings: 105" in summary
    assert "No issues found" not in summary
    assert details.startswith("MinHash findings for 52 sample(s)")
    assert "SKA findings for 52 sample(s)" in details
    for prefix in ("minhash", "ska"):
        ids = [
            line
            for line in details.splitlines()
            if line.startswith(f"{prefix}-")
        ]
        assert sorted(ids) == [f"{prefix}-{number:02}" for number in range(listed)]
    if listed:
        assert f"(showing first {listed})" in result.stderr
        assert "  File is missing + Index entry is missing\nminhash-00\n" in details
    else:
        assert "File is missing" not in details
    with output.open(newline="") as handle:
        assert len(list(csv.DictReader(handle, delimiter="\t"))) == len(findings)


@pytest.mark.parametrize(
    ("id_format", "group_ids"),
    [
        ("uuid", "one\ntwo\n"),
        ("external", "lab-shared\nlab-shared\n"),
        ("lims", "lims-one\nlims-two\n"),
    ],
)
def test_alert_groups_exact_findings_and_displays_selected_ids(
    monkeypatch, id_format, group_ids
):
    findings = [
        doctor.Finding(
            sample_id=sid,
            external_sample_id="lab-shared",
            lims_id=f"lims-{sid}",
            file_type=file_type,
            message=message,
        )
        for sid in ("two", "one")
        for file_type, message in (
            ("minhash-index", "Index entry is missing"),
            ("minhash", "Signature file is missing"),
            ("minhash", "Signature file is missing"),
        )
    ]
    findings.append(
        doctor.Finding(
            sample_id="three", file_type="minhash", message="Signature file is missing"
        )
    )
    report = doctor.DoctorReport(checked_samples=3, findings=findings)
    monkeypatch.setattr(doctor_cli, "run_check", AsyncMock(return_value=report))

    result = CliRunner(mix_stderr=False).invoke(
        cli, ["doctor", "--format", "alert", "--sample-id-format", id_format]
    )

    _, _, details = result.stderr.partition("\n\n")
    assert result.exit_code == 1
    assert details == (
        "MinHash findings for 3 sample(s)\n"
        "  Index entry is missing + Signature file is missing\n"
        f"{group_ids}\n"
        "  Signature file is missing\n"
        "three\n\n"
    )


def test_database_failure_is_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(
        doctor_cli,
        "run_check",
        AsyncMock(side_effect=RuntimeError("database unavailable")),
    )
    output = tmp_path / "doctor.tsv"
    result = CliRunner().invoke(cli, ["doctor", "-o", str(output)])
    assert result.exit_code == 2
    assert "Incomplete checks: 1" in result.output
    assert "database unavailable" in output.read_text()
    assert "No issues found" not in result.output
