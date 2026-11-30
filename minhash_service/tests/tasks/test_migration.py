"""Offline catch-up using synthetic sketches, RQ registries and real RocksDB indexes."""

from unittest.mock import Mock

import click
import fakeredis
import mongomock
import pytest
import sourmash
from rq import Queue
from rq.job import Job, JobStatus

from minhash_service import migration
from minhash_service.core.config import Settings
from minhash_service.db import MongoDB
from minhash_service.tasks import handlers

DISPATCH = "minhash_service.tasks.dispatch_job"


@pytest.fixture
def stage(tmp_path, monkeypatch):
    settings = Settings(signature_dir=tmp_path)
    client = mongomock.MongoClient()
    monkeypatch.setattr(MongoDB, "_db", client.minhash_db)
    monkeypatch.setattr(handlers, "cnf", settings)
    monkeypatch.setattr(migration, "cnf", settings)
    queue = Queue("minhash", connection=fakeredis.FakeRedis())
    return queue, client.bonsai.sample


def upload(stage, sid, value, qc="passed"):
    queue, samples = stage
    mh = sourmash.MinHash(n=0, ksize=31, scaled=1)
    mh.add_hash(value)
    sig = sourmash.SourmashSignature(mh)
    payload = sourmash.signature.save_signatures_to_json([sig]).decode()
    job = queue.enqueue(
        DISPATCH, task="add_signature", sample_id=sid, signature=payload
    )
    samples.insert_one(
        {"sample_id": sid, "qc_status": {"status": qc}, "genome_signature": job.id}
    )
    return job, sig.md5sum()


def test_catch_up_existing_registries(stage, monkeypatch):
    queue, samples = stage
    recover, checksum = upload(stage, "recover", 1)
    failed, _ = upload(stage, "failed-qc", 2, "failed")
    duplicate, _ = upload(stage, "shared", 1)
    index = queue.enqueue(
        DISPATCH, task="add_to_index", sample_ids=["recover"], depends_on=recover
    )
    unrelated = queue.enqueue(DISPATCH, task="check_data_integrity")
    queue.remove(failed)
    failed.set_status(JobStatus.FAILED)
    queue.failed_job_registry.add(failed)
    from datetime import datetime, timezone

    retry = queue.enqueue_at(
        datetime.now(timezone.utc),
        DISPATCH,
        task="remove_from_index",
        sample_ids=["failed-qc"],
    )
    qc = queue.enqueue(DISPATCH, task="exclude_from_analysis", sample_ids=["failed-qc"])
    rebuild = Mock(wraps=migration.rebuild_index)
    monkeypatch.setattr(migration, "rebuild_index", rebuild)

    migration.catch_up(queue, samples, apply=False)
    assert list(migration.create_signature_repo().get_all_signatures()) == []
    assert index.is_deferred
    assert failed.is_failed
    assert retry.is_scheduled

    migration.catch_up(queue, samples, apply=True)
    assert migration._index_matches({checksum})
    assert queue.job_ids == [unrelated.id]
    for job in (recover, failed, duplicate, index, retry, qc):
        assert job.is_canceled
    assert not queue.scheduled_job_registry.get_job_ids(cleanup=False)
    assert not queue.failed_job_registry.get_job_ids(cleanup=False)
    assert not queue.deferred_job_registry.get_job_ids(cleanup=False)
    record = migration.create_signature_repo().get_by_sample_id_or_checksum(
        "failed-qc"
    )[0]
    assert record.exclude_from_analysis and not record.has_been_indexed
    migration.catch_up(queue, samples, apply=True)
    rebuild.assert_called_once()


def test_resumes_after_interrupted_retirement(stage, monkeypatch):
    queue, samples = stage
    first, checksum = upload(stage, "one", 1)
    second, _ = upload(stage, "two", 1)
    queue.enqueue(DISPATCH, task="add_to_index", sample_ids=["two"], depends_on=second)
    cancel = Job.cancel
    count = 0

    def interrupted(job, **kwargs):
        nonlocal count
        if count == 1:
            raise KeyboardInterrupt
        count += 1
        return cancel(job, **kwargs)

    monkeypatch.setattr(Job, "cancel", interrupted)
    with pytest.raises(KeyboardInterrupt):
        migration.catch_up(queue, samples, apply=True)
    assert migration._index_matches({checksum})
    monkeypatch.setattr(Job, "cancel", cancel)
    monkeypatch.setattr(migration, "rebuild_index", Mock(side_effect=AssertionError))
    migration.catch_up(queue, samples, apply=True)
    assert first.is_canceled and second.is_canceled


def test_unresolved_upload_and_external_dependents_are_retained(stage):
    queue, samples = stage
    good, checksum = upload(stage, "good", 1)
    other = queue.enqueue(
        DISPATCH, task="check_signature", sample_id="good", depends_on=good
    )
    bad = queue.enqueue(DISPATCH, task="add_signature", sample_id="bad", signature="[]")
    samples.insert_one({"sample_id": "bad", "genome_signature": bad.id})
    blocked = queue.enqueue(
        DISPATCH, task="add_to_index", sample_ids=["bad"], depends_on=bad
    )
    with pytest.raises(click.ClickException, match="partial"):
        migration.catch_up(queue, samples, apply=True)
    assert migration._index_matches({checksum})
    assert good.is_queued and other.is_deferred
    assert bad.is_queued and blocked.is_deferred


def test_rebuild_failure_keeps_jobs_and_retry_reuses_files(stage, monkeypatch):
    queue, samples = stage
    job, checksum = upload(stage, "repeat", 1)
    rebuild = migration.rebuild_index
    monkeypatch.setattr(
        migration, "rebuild_index", Mock(side_effect=OSError("disk full"))
    )
    with pytest.raises(OSError, match="disk full"):
        migration.catch_up(queue, samples, apply=True)
    assert job.is_queued
    path = (
        migration.create_signature_repo()
        .get_by_sample_id_or_checksum("repeat")[0]
        .signature_path
    )
    path.unlink()  # also exercise recovery of a missing content-addressed file
    monkeypatch.setattr(migration, "add_signature", Mock(side_effect=AssertionError))
    monkeypatch.setattr(migration, "rebuild_index", rebuild)
    migration.catch_up(queue, samples, apply=True)
    assert job.is_canceled and path.is_file() and migration._index_matches({checksum})


def test_unlisted_registered_payload_can_recover_missing_sketch(stage):
    queue, samples = stage
    job, checksum = upload(stage, "recover-canceled", 100)
    job.cancel()
    migration.catch_up(queue, samples, apply=True)
    assert job.is_canceled and migration._index_matches({checksum})


def test_job_waiting_on_external_parent_is_retained(stage):
    queue, samples = stage
    job, _ = upload(stage, "one", 1)
    other = queue.enqueue(DISPATCH, task="check_data_integrity")
    index = queue.enqueue(
        DISPATCH, task="add_to_index", sample_ids=["one"], depends_on=other
    )
    with pytest.raises(click.ClickException, match="partial"):
        migration.catch_up(queue, samples, apply=True)
    assert job.is_canceled and other.is_queued and index.is_deferred


def test_refuses_active_queue_and_pending_deletion(stage):
    queue, samples = stage
    job, _ = upload(stage, "one", 1)
    queue.connection.rpush(queue.intermediate_queue_key, job.id)
    with pytest.raises(click.ClickException, match="in-flight"):
        migration.catch_up(queue, samples, apply=True)
    queue.connection.lpop(queue.intermediate_queue_key)
    queue.enqueue(DISPATCH, task="remove_signature", sample_id="one")
    with pytest.raises(click.ClickException, match="deletions"):
        migration.catch_up(queue, samples, apply=True)
    assert job.is_queued
    assert list(migration.create_signature_repo().get_all_signatures()) == []


def test_legacy_index_job_with_paths_does_not_block_valid_upload(stage):
    from pathlib import Path

    queue, samples = stage
    good, checksum = upload(stage, "stage-one", 1)
    old = queue.enqueue(DISPATCH, task="add_to_index", sample_ids=[Path("legacy.sig")])
    with pytest.raises(click.ClickException, match="partial"):
        migration.catch_up(queue, samples, apply=True)
    assert good.is_canceled and old.is_queued
    assert migration._index_matches({checksum})


def test_conflicting_registered_upload_keeps_original_index_and_job(stage):
    queue, samples = stage
    _, checksum = upload(stage, "original", 1)
    migration.catch_up(queue, samples, apply=True)
    other, _ = upload(stage, "different", 2)
    conflict = queue.enqueue(
        DISPATCH,
        task="add_signature",
        sample_id="original",
        signature=other.kwargs["signature"],
    )
    samples.update_one(
        {"sample_id": "original"}, {"$set": {"genome_signature": conflict.id}}
    )
    with pytest.raises(click.ClickException, match="conflicts"):
        migration.catch_up(queue, samples, apply=True)
    assert (
        conflict.is_queued and other.is_queued and migration._index_matches({checksum})
    )
