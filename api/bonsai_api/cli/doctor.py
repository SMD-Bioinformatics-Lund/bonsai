"""Report sample integrity findings for interactive and scheduled checks."""

import asyncio
import csv
from collections import Counter

import click

from bonsai_api.doctor import DEFAULT_WORKER_TIMEOUT, DoctorReport, Finding, run_check


SAMPLE_ID_FIELDS = {
    "uuid": "sample_id",
    "external": "external_sample_id",
    "lims": "lims_id",
}


def write_tsv(report: DoctorReport, path: str) -> str:
    columns = [
        "status",
        "sample_id",
        "external_sample_id",
        "lims_id",
        "assay",
        "file_type",
        "message",
        "path",
    ]
    with click.open_file(path, "w", encoding="utf-8") as output:
        writer = csv.DictWriter(
            output, fieldnames=columns, delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        for finding in report.findings:
            writer.writerow({"status": "issue", **finding.model_dump()})
        for error in report.errors:
            writer.writerow({"status": "incomplete", "message": error})
        output.flush()
        return output.name


def show_summary(
    report: DoctorReport, include_alignments: bool, *, err: bool = False
) -> None:
    click.echo("Doctor check summary", err=err)
    click.echo(f"Samples checked: {report.checked_samples} (all assays)", err=err)
    click.echo("Checks requested:", err=err)
    click.echo("  SKA index files", err=err)
    click.echo("  MinHash signature files and search-index membership", err=err)
    if report.minhash_parameters is not None:
        parameters = report.minhash_parameters
        click.echo(
            f"    k-mer size {parameters.kmer_size}, index format {parameters.index_format}",
            err=err,
        )
    alignment_status = "enabled" if include_alignments else "disabled"
    click.echo(f"  Alignment files and indexes ({alignment_status})", err=err)
    click.echo(f"Samples with potential issues: {report.affected_samples}", err=err)
    click.echo(f"Findings: {len(report.findings)}", err=err)
    click.echo(f"Incomplete checks: {len(report.errors)}", err=err)
    if not report.findings and not report.errors:
        click.echo("No issues found", err=err)


def show_tsv_details(report: DoctorReport, output_name: str) -> None:
    if report.findings:
        click.echo("Findings by file type:")
        for file_type, count in sorted(
            Counter(f.file_type for f in report.findings).items()
        ):
            click.echo(f"  {file_type}: {count}")
    if report.errors:
        click.echo("Check incomplete. See the report for details.")
    click.echo(f"Report written to: {output_name}")


def show_alert(report: DoctorReport, max_samples: int, sample_id_format: str) -> None:
    """Print affected sample IDs grouped by their findings."""
    labels = {"alignment": "Alignment", "minhash": "MinHash", "ska": "SKA"}
    id_field = SAMPLE_ID_FIELDS[sample_id_format]
    findings_by_check: dict[str, dict[str, list[Finding]]] = {}
    for finding in report.findings:
        check = finding.file_type.split("-", 1)[0]
        samples = findings_by_check.setdefault(check, {})
        samples.setdefault(finding.sample_id, []).append(finding)

    for check, samples in sorted(findings_by_check.items()):
        count = len(samples)
        summary = f"{labels.get(check, check)} findings for {count} sample(s)"
        if 0 < max_samples < count:
            summary += f" (showing first {max_samples})"
        click.echo(summary, err=True)
        groups: dict[tuple[str, ...], list[str]] = {}
        for sample_id, findings in sorted(samples.items())[:max_samples]:
            messages = tuple(sorted({finding.message for finding in findings}))
            label = getattr(findings[0], id_field) or sample_id
            groups.setdefault(messages, []).append(label)
        for messages, sample_ids in sorted(groups.items()):
            heading = " + ".join(messages)
            click.echo("\n".join([f"  {heading}", *sample_ids, ""]), err=True)

    if report.errors:
        click.echo("Doctor check incomplete", err=True)
        for error in report.errors:
            click.echo(f"  {error}", err=True)


@click.command()
@click.option(
    "-o",
    "--output",
    metavar="PATH",
    help="Write the full TSV report to this path. Required for TSV format.",
)
@click.option(
    "--format",
    "report_format",
    type=click.Choice(["tsv", "alert"]),
    default="tsv",
    show_default=True,
    help="Write a TSV report or print a summary and alerts to stderr for scheduled checks.",
)
@click.option(
    "--include-alignments",
    is_flag=True,
    help="Also check alignment files and their indexes.",
)
@click.option(
    "--ska-timeout",
    type=click.IntRange(min=1),
    default=DEFAULT_WORKER_TIMEOUT,
    show_default=True,
    metavar="SECONDS",
    help="Time limit for the SKA worker job and for Doctor to wait for its result.",
)
@click.option(
    "--minhash-timeout",
    type=click.IntRange(min=1),
    default=DEFAULT_WORKER_TIMEOUT,
    show_default=True,
    metavar="SECONDS",
    help="Time limit for the MinHash worker job and for Doctor to wait for its result.",
)
@click.option(
    "--max-samples",
    type=click.IntRange(min=0),
    default=20,
    show_default=True,
    help="Maximum sample IDs per check in alert output. Use 0 for counts only.",
)
@click.option(
    "--sample-id-format",
    type=click.Choice(tuple(SAMPLE_ID_FIELDS)),
    default="uuid",
    show_default=True,
    help="ID shown in alerts. External is the Lab ID. Missing IDs use the UUID.",
)
@click.pass_context
def doctor(
    ctx: click.Context,
    output: str | None,
    report_format: str,
    include_alignments: bool,
    ska_timeout: int,
    minhash_timeout: int,
    max_samples: int,
    sample_id_format: str,
):
    """Check SKA and MinHash data for all samples."""
    if report_format == "tsv" and output is None:
        raise click.UsageError("--output is required with --format tsv.")

    def show_progress(message: str):
        click.echo(message, err=True)

    try:
        report = asyncio.run(
            run_check(
                progress=show_progress if report_format == "tsv" else None,
                include_alignments=include_alignments,
                ska_timeout=ska_timeout,
                minhash_timeout=minhash_timeout,
            )
        )
    except Exception as error:
        report = DoctorReport(errors=[f"Sample checks could not complete: {error}"])

    if report_format == "alert":
        show_summary(report, include_alignments, err=True)
        if report.findings or report.errors:
            click.echo(err=True)
            show_alert(report, max_samples, sample_id_format)
    if output is not None:
        try:
            output_name = write_tsv(report, output)
        except OSError as error:
            click.echo(f"Error: Could not write report: {error}", err=True)
            ctx.exit(2)
        if report_format == "tsv":
            show_summary(report, include_alignments)
            show_tsv_details(report, output_name)
    ctx.exit(report.exit_code)
