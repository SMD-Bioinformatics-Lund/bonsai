"""Catch up an offline MinHash import using the original RQ upload payloads."""

import hashlib
import os
from collections import Counter, defaultdict
from dataclasses import dataclass
from graphlib import TopologicalSorter
from pathlib import Path
from tempfile import NamedTemporaryFile

import click
from pydantic import TypeAdapter, ValidationError
from rq import Queue, Worker
from rq.job import Job
from sourmash.exceptions import SourmashError
from sourmash.signature import load_signatures_from_json, save_signatures_to_json

from .core.config import cnf
from .core.factories import create_signature_repo
from .core.models import SampleIdStr
from .signatures.index import create_index_store, get_index_path
from .signatures.storage import SignatureStorage
from .tasks.dispatch import ALLOWED_ENTRYPOINTS, REGISTRY
from .tasks.handlers import add_signature, rebuild_index

INDEX_TASKS = {
    "add_to_index",
    "remove_from_index",
    "include_in_analysis",
    "exclude_from_analysis",
}
SAMPLE_ID = TypeAdapter(SampleIdStr)


@dataclass(frozen=True)
class PendingJob:
    task: str
    samples: tuple[str, ...]
    dependencies: tuple[str, ...]


def _inventory(queue, apply):
    """Keep job IDs and targets in memory. Fetch large signature payloads in small batches."""
    redis = queue.connection
    registries = {
        "queued": queue.get_job_ids(),
        "deferred": queue.deferred_job_registry.get_job_ids(cleanup=False),
        "scheduled": queue.scheduled_job_registry.get_job_ids(cleanup=False),
        "failed": queue.failed_job_registry.get_job_ids(cleanup=False),
    }
    pending = {}
    for state, ids in registries.items():
        counts = Counter()
        for offset in range(0, len(ids), 16):
            for job in Job.fetch_many(ids[offset : offset + 16], connection=redis):
                if job is None:
                    counts["expired"] += 1
                    continue
                if job.origin != queue.name or job.func_name not in ALLOWED_ENTRYPOINTS:
                    counts["other"] += 1
                    continue
                task = job.kwargs.get("task")
                counts[task if task in REGISTRY else "other"] += 1
                if apply and task == "remove_signature" and state != "failed":
                    raise click.ClickException(
                        "Resolve pending signature deletions before catch-up."
                    )
                if task == "add_signature":
                    samples = [job.kwargs.get("sample_id")]
                elif task in INDEX_TASKS:
                    samples = job.kwargs.get("sample_ids")
                else:
                    continue
                if (
                    not isinstance(samples, list)
                    or not samples
                    or not all(isinstance(s, str) for s in samples)
                ):
                    # Legacy manual index jobs could contain paths instead of sample IDs.
                    # Leave them visible as unresolved while recovering other uploads.
                    samples = []
                dependencies = ()
                if state == "deferred":
                    dependencies = tuple(
                        dep.decode()
                        for dep in redis.smembers(job.dependencies_key)
                        if redis.hget(Job.key_for(dep.decode()), "status")
                        != b"finished"
                    )
                pending[job.id] = PendingJob(task, tuple(samples), dependencies)
        click.echo(f"{state} ({len(ids)}): {dict(counts)}")
    return pending


def _restore_sample(queue, sample_id, reference, uploads, record, store):
    """Restore one sketch and return exactly the upload jobs represented by it."""
    try:
        SAMPLE_ID.validate_python(sample_id)
    except ValidationError:
        return set()
    # Compare the normalized file, including sketch parameters and metadata.
    # Prefer the upload referenced by the API when several jobs target one sample.
    fingerprints = {}
    for job_id in uploads:
        job = Job.fetch(job_id, connection=queue.connection)
        try:
            sigs = list(
                load_signatures_from_json(job.kwargs["signature"], ksize=cnf.kmer_size)
            )
            if len(sigs) != 1:
                raise ValueError("expected one sketch")
            fingerprints[job_id] = hashlib.sha256(
                save_signatures_to_json(sigs)
            ).hexdigest()
        except (KeyError, TypeError, ValueError, SourmashError) as exc:
            click.echo(
                f"Unresolved upload job {job_id} ({type(exc).__name__})", err=True
            )

    if record:
        checksum = record.file_checksum
        if reference in fingerprints and checksum != fingerprints[reference]:
            raise click.ClickException(
                f"Registered upload job {reference} conflicts with its stored file checksum."
            )
    elif reference in fingerprints:
        checksum = fingerprints[reference]
    else:
        # A different upload for this sample could contain an older sketch.
        return set()

    matching = {
        job_id
        for job_id, fingerprint in fingerprints.items()
        if fingerprint == checksum
    }
    if not matching:
        return set()
    if record is None or not store.check_file_integrity(
        record.signature_path, checksum
    ):
        job = Job.fetch(next(iter(matching)), connection=queue.connection)
        if record is None:
            add_signature(sample_id, job.kwargs["signature"])
        else:
            # Only repair the content-addressed file that the stored checksum identifies.
            target = store.cannonical_path(checksum)
            if (
                not target.resolve().is_relative_to(store.base_dir.resolve())
                or target.resolve() != record.signature_path.resolve()
            ):
                return set()
            sigs = list(
                load_signatures_from_json(job.kwargs["signature"], ksize=cnf.kmer_size)
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
                try:
                    tmp.write(save_signatures_to_json(sigs))
                    tmp.flush()
                    os.replace(tmp.name, target)
                finally:
                    Path(tmp.name).unlink(missing_ok=True)
    return matching


def _index_matches(wanted):
    path = get_index_path(cnf.signature_dir, cnf.index_format)
    if not path.exists():
        return False
    index = create_index_store(path, cnf.index_format)
    try:
        return index.list_signature_checksums() == wanted and len(index.index) == len(
            wanted
        )
    except (FileNotFoundError, ValueError, SourmashError):
        return False


def _require_stopped(queue):
    if (
        Worker.all(queue=queue)
        or queue.started_job_registry.get_job_count(cleanup=False)
        or queue.connection.llen(queue.intermediate_queue_key)
    ):
        raise click.ClickException(
            "Stop the MinHash worker gracefully and finish in-flight jobs first."
        )


def _recover_uploads(queue, pending, snapshot, records, store):
    uploads = defaultdict(list)
    for job_id, job in pending.items():
        if job.task == "add_signature" and job.samples and not job.dependencies:
            uploads[job.samples[0]].append(job_id)
    # A registered job can survive after leaving the ready list and registries.
    # Recover its payload too, while preserving its original terminal status.
    for sid, sample in snapshot.items():
        reference = sample.get("genome_signature")
        if not reference or reference in pending:
            continue
        record = records.get(sid)
        if record and store.check_file_integrity(
            record.signature_path, record.file_checksum
        ):
            continue
        (job,) = Job.fetch_many([reference], connection=queue.connection)
        if (
            job
            and job.origin == queue.name
            and job.func_name in ALLOWED_ENTRYPOINTS
            and job.kwargs.get("task") == "add_signature"
            and job.kwargs.get("sample_id") == sid
        ):
            uploads[sid].append(job.id)

    verified = set()
    for number, (sid, ids) in enumerate(uploads.items(), 1):
        record = records.get(sid)
        if sid in snapshot and snapshot[sid].get("genome_signature"):
            verified.update(
                _restore_sample(
                    queue, sid, snapshot[sid]["genome_signature"], ids, record, store
                )
            )
        if number % 250 == 0:
            click.echo(f"Checked uploads for {number}/{len(uploads)} samples.")
    click.echo(f"Verified {len(verified)} upload jobs.")
    unresolved = {sid for sid, ids in uploads.items() if set(ids) - verified}
    return verified & pending.keys(), unresolved


def _reconcile_index(queue, snapshot, repo, records, store):
    desired = set()
    for sid, record in records.items():
        if not store.check_file_integrity(record.signature_path, record.file_checksum):
            raise click.ClickException(
                "Stored signature failed file verification. Queue entries were retained."
            )
        status = (snapshot[sid].get("qc_status") or {}).get("status", "unprocessed")
        if status not in {"passed", "unprocessed", "failed"}:
            raise click.ClickException(
                "Unrecognized API QC status. Queue entries were retained."
            )
        excluded = status == "failed"
        if excluded != record.exclude_from_analysis:
            repo.set_qc_exclusion(sid, cnf.kmer_size, excluded)
        if not excluded and not record.marked_for_deletion:
            desired.add(sid)

    _require_stopped(queue)
    wanted = {records[sid].signature_checksum for sid in desired}
    flags_match = all(
        r.has_been_indexed == (sid in desired) for sid, r in records.items()
    )
    if flags_match and _index_matches(wanted):
        click.echo("Existing index already covers the eligible records.")
    else:
        click.echo(f"Building the index from {len(desired)} eligible records.")
        rebuild_index()
        if not _index_matches(wanted):
            raise click.ClickException(
                "Index membership verification failed. Queue entries were retained."
            )
    for record in repo.get_all_signatures():
        if record.kmer_size == cnf.kmer_size and record.has_been_indexed != (
            record.sample_id in desired
        ):
            raise click.ClickException(
                "Index flag verification failed. Queue entries were retained."
            )
    click.echo(f"Verified {len(wanted)} unique index entries.")


def _retire_verified(queue, verified, pending):
    # Keep unresolved dependency chains intact, including links to other queues.
    graph = defaultdict(set)
    retirement_order = TopologicalSorter()
    for job_id in verified:
        children = {
            child.decode()
            for child in queue.connection.smembers(Job.dependents_key_for(job_id))
        }
        for relative in children.union(pending[job_id].dependencies):
            graph[job_id].add(relative)
            graph[relative].add(job_id)
        retirement_order.add(job_id, *(children & verified))
    blocked = list(graph.keys() - verified)
    while blocked:
        for relative in graph[blocked.pop()] & verified:
            verified.remove(relative)
            blocked.append(relative)

    _require_stopped(queue)
    retired = 0
    for job_id in retirement_order.static_order():
        if job_id in verified:
            job = Job.fetch(job_id, connection=queue.connection)
            job.cancel(remove_from_dependencies=True)
            retired += 1
            if retired % 1000 == 0:
                click.echo(f"Retired {retired}/{len(verified)} verified jobs.")


def catch_up(queue: Queue, samples, apply: bool):
    """Recover uploads, publish one index, then cancel verified superseded RQ jobs."""
    if apply:
        _require_stopped(queue)
    pending = _inventory(queue, apply)
    projection = {
        "_id": 0,
        "sample_id": 1,
        "genome_signature": 1,
        "qc_status.status": 1,
    }
    snapshot = {s["sample_id"]: s for s in samples.find({}, projection)}
    expected = {
        sid for sid, sample in snapshot.items() if sample.get("genome_signature")
    }
    repo = create_signature_repo()
    records = _records_by_sample(repo)
    click.echo(
        f"{len(expected)} registered signatures, {len(records)} stored records, "
        f"{len(expected - records.keys())} registered signatures without records."
    )
    if not apply:
        unavailable = sum(
            not (r.signature_path.is_file() and os.access(r.signature_path, os.R_OK))
            for r in records.values()
        )
        click.echo(
            f"Stored signature files unavailable in this container: {unavailable}."
        )
        return
    if not snapshot or records.keys() - snapshot.keys():
        raise click.ClickException(
            "Check the Bonsai database selection: sample and signature records disagree."
        )
    if any(record.marked_for_deletion for record in records.values()):
        raise click.ClickException(
            "Finish pending signature deletions before catch-up."
        )
    if not expected and not records:
        if pending:
            raise click.ClickException(
                "No matching signature registrations or records. Check the selected databases."
            )
        click.echo("No signatures to migrate.")
        return

    store = SignatureStorage(cnf.signature_dir, cnf.trash_dir)
    repo.ensure_indexes()
    verified, unresolved = _recover_uploads(queue, pending, snapshot, records, store)
    records = _records_by_sample(repo)
    missing = expected - records.keys()
    if not records and missing:
        raise click.ClickException(
            f"No signatures recovered for {len(missing)} registered samples. Queue retained."
        )
    _reconcile_index(queue, snapshot, repo, records, store)
    for job_id, job in pending.items():
        if (
            job.task in INDEX_TASKS
            and job.samples
            and all(
                s in snapshot and s not in missing and s not in unresolved
                for s in job.samples
            )
        ):
            verified.add(job_id)
    _retire_verified(queue, verified, pending)
    remaining = pending.keys() - verified
    click.echo(
        f"Retired {len(verified)} jobs. "
        f"Unresolved migration jobs: {len(remaining)}. Missing registered signatures: {len(missing)}."
    )
    if remaining or missing:
        for job_id in sorted(remaining):
            click.echo(f"Retained {pending[job_id].task} job {job_id}", err=True)
        raise click.ClickException(
            "Catch-up is partial. Inspect retained jobs before resuming the worker."
        )


def _records_by_sample(repo):
    records = {}
    for record in repo.get_all_signatures():
        if record.kmer_size == cnf.kmer_size:
            if record.sample_id in records:
                raise click.ClickException(
                    "Duplicate records for the configured k-mer size."
                )
            records[record.sample_id] = record
    return records
