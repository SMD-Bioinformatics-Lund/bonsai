"""Define reddis tasks."""

import datetime as dt
import json
import logging
import tempfile
from collections import Counter
from functools import wraps
from itertools import chain
from pathlib import Path
from typing import Any, Iterable, cast

from sourmash.exceptions import SourmashError
from sourmash.signature import SourmashSignature

from minhash_service.analysis.cluster import cluster_signatures, tree_to_newick
from minhash_service.analysis.models import (AniEstimateOptions, ClusterMethod,
                                             SimilarResult,
                                             SimilaritySearchConfig,
                                             SimilarSampleResult)
from minhash_service.analysis.similarity import get_similar_signatures
from minhash_service.core.config import IntegrityReportLevel, cnf
from minhash_service.core.exceptions import FileRemovalError, SignatureNotFoundError
from minhash_service.core.factories import (create_audit_trail_repo,
                                            create_report_repo,
                                            create_signature_repo)
from minhash_service.core.models import Event, EventType
from minhash_service.integrity.checker import check_signature_integrity
from minhash_service.integrity.report_model import InitiatorType
from minhash_service.signatures.index import (AddResult, RemoveResult,
                                              create_index_store, get_index_path)
from minhash_service.signatures.io import read_signatures, write_signatures
from minhash_service.signatures.models import (SignatureRecord,
                                               SourmashSignatures)
from minhash_service.signatures.repository import SignatureRepository
from minhash_service.signatures.storage import SignatureStorage
from minhash_service.signatures.locking import signature_workflow_lock

from .notify import EmailApiInput, dispatch_email

LOG = logging.getLogger(__name__)


def _serialized_mutation(func):
    """Hold the shared-volume lock through metadata and external mutations."""

    @wraps(func)
    def wrapped(*args, **kwargs):
        with signature_workflow_lock(cnf.signature_dir):
            return func(*args, **kwargs)

    return wrapped


@_serialized_mutation
def add_signature(sample_id: str, signature: str) -> str:
    """
    Find signatures similar to reference signature.

    :param sample_id str: the sample_id
    :param signature str: MUST be a JSON sting in sourmash signature format

    :return: path to the signature
    :rtype: str
    """
    # validate signature
    try:
        json.loads(signature)
    except json.JSONDecodeError as err:
        LOG.debug("Malformed JSON file format: %s", signature)
        raise ValueError("signature is not a valid JSON string") from err

    # setup repositories
    at = create_audit_trail_repo()
    store = SignatureStorage(base_dir=cnf.signature_dir, trash_dir=cnf.trash_dir)
    repo = create_signature_repo()
    records = repo.get_by_sample_id_or_checksum(sample_id=sample_id)
    if len(records) > 0:
        LOG.warning("Signature with sample_id %s already exists", sample_id)
        raise FileExistsError(f"Signature with sample_id {sample_id} already exists")

    # write signature to disk
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_dir = Path(tmp_dir)
        tmp_sig_path = tmp_dir / f"{sample_id}.sig"
        signature_path = write_signatures(
            path=tmp_sig_path, signature=signature, kmer_size=cnf.kmer_size
        )

        # upon completion write signature to the disk
        file_checksum = store.file_sha256_hex(signature_path)
        sharded_path = store.ensure_file(signature_path, file_checksum)

    # store signature checksum in database
    loaded_sigs = read_signatures(sharded_path)
    for sig in loaded_sigs:
        record = SignatureRecord(
            sample_id=sample_id,
            kmer_size=sig.minhash.ksize,
            signature_path=sharded_path,
            signature_checksum=cast(str, sig.md5sum()),
            file_checksum=file_checksum,
        )
        try:
            repo.add_signature(record)
        except Exception as err:
            LOG.error("Failed to add signature record for sample_id %s: %s", sample_id, err)
            # create audit trail event
            event = Event(event_type=EventType.ERROR, sample_id=sample_id, details=str(err))
            at.log_event(event)
            raise

    event = Event(
        event_type=EventType.UPLOAD,
        sample_id=sample_id,
        details="Signature added",
        metadata={"path": str(sharded_path)},
    )
    at.log_event(event)
    return str(sharded_path)


@_serialized_mutation
def remove_signature(sample_id: str) -> dict[str, str | bool]:
    """
    Remove a signature from the database and index.

    :param sample_id str: the sample_id of the signature to remove

    :return: The status of the removed job
    :rtype: Dict[str, str | bool]
    """
    at = create_audit_trail_repo()
    repo = create_signature_repo()
    store = SignatureStorage(base_dir=cnf.signature_dir, trash_dir=cnf.trash_dir)
    # get index store
    idx_path = get_index_path(cnf.signature_dir, cnf.index_format)
    index = create_index_store(idx_path, cnf.index_format)
    records = repo.get_by_sample_id_or_checksum(sample_id)
    if not records:
        LOG.info("Sample %s has no signature to remove", sample_id)
        return RemoveResult(
            is_successful=True, warnings=[], removed_count=0, removed=[]
        ).model_dump(mode="json")

    metadata: dict[str, str] = {}
    original_path = records[0].signature_path
    try:
        # Already marked is valid on retry. Keep authoritative records until all
        # external operations succeed, including unsuccessful result objects.
        if not all(r.marked_for_deletion for r in records):
            repo.marked_for_deletion(sample_id)
            records = repo.get_by_sample_id_or_checksum(sample_id)
            if not records or not all(r.marked_for_deletion for r in records):
                raise RuntimeError("Could not be marked for deletion")

        others = [r for r in repo.get_all_signatures() if r.sample_id != sample_id]
        checksums = {
            r.signature_checksum for r in records
            if r.kmer_size == cnf.kmer_size
            and not any(
                o.signature_checksum == r.signature_checksum
                and o.kmer_size == cnf.kmer_size
                and not o.exclude_from_analysis and not o.marked_for_deletion
                for o in others
            )
        }
        # Removal is idempotent, even after a previous attempt removed entries.
        if checksums and index.index_path.exists():
            checksums.intersection_update(index.list_signature_checksums())
        else:
            checksums.clear()
        result = (
            index.remove_signatures(checksums) if checksums else
            RemoveResult(is_successful=True, warnings=[], removed_count=0, removed=[])
        )
        if not result.is_successful:
            raise RuntimeError(f"Failed to remove signatures from index: {result.warnings}")
        if any(r.kmer_size == cnf.kmer_size for r in records):
            _set_index_status(repo, [sample_id], kmer_size=cnf.kmer_size, indexed=False)

        staged_paths: set[Path] = set()
        for rec in records:
            if rec.signature_path in staged_paths:
                continue
            if not any(o.signature_path == rec.signature_path for o in others):
                removed_path = store.move_to_trash(
                    rec.signature_path, rec.signature_checksum,
                    expected_checksum=rec.file_checksum,
                )
                metadata["staged_path"] = str(removed_path)
                staged_paths.add(rec.signature_path)
        repo.remove_by_sample_id(sample_id)
    except Exception as err:
        LOG.error("Failed to remove signature for sample_id %s: %s", sample_id, err)
        at.log_event(Event(
            event_type=EventType.ERROR, sample_id=sample_id,
            details=str(err), metadata=metadata,
        ))
        raise FileRemovalError(
            filepath=str(original_path), reason=str(err)
        ) from err

    LOG.info("Signature with sample_id %s was removed", sample_id)
    e = Event(
        event_type=EventType.DELETE,
        sample_id=sample_id,
        details="Signature removed",
        metadata=metadata,
    )
    at.log_event(e)
    return result.model_dump(mode="json")


def check_signature(sample_id: str) -> dict[str, str | bool]:
    """Check if signature exist."""

    repo = create_signature_repo()
    records = repo.get_by_sample_id_or_checksum(sample_id=sample_id)
    if not records:
        raise FileNotFoundError(f"No record found for sample_id {sample_id}")

    rec_info = []
    for r in records:
        rec_info.append({
            "exists": r.signature_path.exists(),
            "checksum": r.signature_checksum,
            "indexed": r.has_been_indexed,
        })
    return {
        "sample_id": sample_id,
        "records": rec_info
    }


def _read_index_signature(record: SignatureRecord) -> SourmashSignature:
    signatures = read_signatures(record.signature_path, kmer_size=record.kmer_size)
    if len(signatures) != 1 or signatures[0].md5sum() != record.signature_checksum:
        raise ValueError(f"Invalid signature for sample {record.sample_id}")
    return signatures[0]


def _load_pending_index_batch(
    repo: SignatureRepository,
    sample_ids: list[str],
    kmer_size: int,
    *,
    index_exists: bool,
) -> list[tuple[str, SourmashSignature]]:
    """Load requested signatures and other eligible work under the workflow lock."""
    requested_ids = dict.fromkeys(sample_ids)
    requested: list[SignatureRecord] = []
    for sample_id in requested_ids:
        records = repo.get_by_sample_id_or_checksum(
            sample_id=sample_id, kmer_size=kmer_size
        )
        if len(records) != 1:
            raise SignatureNotFoundError(f"Expected one signature for sample {sample_id}")
        record = records[0]
        if record.exclude_from_analysis or record.marked_for_deletion:
            continue
        if not record.has_been_indexed or not index_exists:
            requested.append(record)
    if not requested:
        return []

    pending = (
        record
        for record in repo.get_unindexed_signatures()
        if record.kmer_size == kmer_size
        and record.sample_id not in requested_ids
        and not record.exclude_from_analysis
        and not record.marked_for_deletion
    )
    batch = []
    for record in chain(requested, pending):
        try:
            signature = _read_index_signature(record)
        except (OSError, SignatureNotFoundError, SourmashError, ValueError):
            if record.sample_id in requested_ids:
                raise
            LOG.warning("Could not load a pending signature. Leaving it for its own index job.")
            continue
        batch.append((record.sample_id, signature))
    return batch


@_serialized_mutation
def add_to_index(sample_ids: list[str], *, batch_pending: bool = False) -> dict[str, Any]:
    """Add signatures to the search index, optionally joining pending uploads."""
    kmer_size = cnf.kmer_size
    repo = create_signature_repo()
    idx_path = get_index_path(cnf.signature_dir, cnf.index_format)
    if batch_pending:
        batch = _load_pending_index_batch(
            repo, sample_ids, kmer_size, index_exists=idx_path.exists()
        )
        if not batch:
            return AddResult(
                is_successful=True, warnings=[], added_count=0, added_md5s=[]
            ).model_dump(mode="json")
        indexable_sample_ids = [sample_id for sample_id, _ in batch]
        signatures = [signature for _, signature in batch]
    else:
        indexable_sample_ids = []
        for sample_id in sample_ids:
            records = repo.get_by_sample_id_or_checksum(
                sample_id=sample_id, kmer_size=kmer_size
            )
            if (
                len(records) == 1
                and not records[0].exclude_from_analysis
                and not records[0].marked_for_deletion
            ):
                indexable_sample_ids.append(sample_id)
        signatures = _load_signatures_from_sample_id(sample_ids, kmer_size=kmer_size)

    LOG.info("Adding %d signatures to index...", len(signatures))
    index = create_index_store(idx_path, index_format=cnf.index_format)
    result = index.add_signatures(signatures)

    if not result.is_successful:
        raise RuntimeError(f"Failed to add signatures to the index: {result.warnings}")

    LOG.info(
        "Updating index status in the database for %d samples.",
        len(indexable_sample_ids),
    )
    _set_index_status(repo, indexable_sample_ids, kmer_size=kmer_size, indexed=True)
    LOG.debug("Marked %d samples as indexed", len(indexable_sample_ids))

    return result.model_dump(mode="json")


def _set_index_status(
    repo: SignatureRepository,
    sample_ids: Iterable[str],
    *,
    kmer_size: int,
    indexed: bool,
) -> None:
    failed = [
        sid
        for sid in dict.fromkeys(sample_ids)
        if not repo.set_indexed(sid, kmer_size, indexed)
    ]
    if failed:
        raise RuntimeError(
            f"Could not update index status for samples: {', '.join(failed)}"
        )


@_serialized_mutation
def rebuild_index(kmer_size: int | None = None) -> dict[str, Any]:
    """Rebuild from eligible metadata without reading the historical index.

    The workflow lock keeps import/QC/deletion metadata stable through flag updates.
    Validate every input before replacing the index or changing any flags.
    """
    kmer_size = kmer_size or cnf.kmer_size
    if kmer_size != cnf.kmer_size:
        raise ValueError("The index must use the configured k-mer size")
    repo = create_signature_repo()
    records = [r for r in repo.get_all_signatures() if r.kmer_size == kmer_size]
    eligible = [
        r for r in records if not r.exclude_from_analysis and not r.marked_for_deletion
    ]
    signatures = [_read_index_signature(record) for record in eligible]
    index = create_index_store(
        get_index_path(cnf.signature_dir, cnf.index_format), cnf.index_format
    )
    result = index.replace_signatures(signatures)
    if not result.is_successful:
        raise RuntimeError(f"Failed to rebuild index: {result.warnings}")
    eligible_ids = {r.sample_id for r in eligible}
    for indexed in (True, False):
        _set_index_status(
            repo,
            [r.sample_id for r in records if (r.sample_id in eligible_ids) == indexed],
            kmer_size=kmer_size,
            indexed=indexed,
        )
    return result.model_dump(mode="json")


@_serialized_mutation
def remove_from_index(sample_ids: list[str]) -> dict[str, Any]:
    """
    Remove signatures from a sourmash index.

    :param sample_ids list[str]: Sample ids of signatures to remove

    :return: result message
    :rtype: str
    """
    LOG.info("Removing signatures from index.")
    # get index store
    idx_path = get_index_path(cnf.signature_dir, cnf.index_format)
    index = create_index_store(idx_path, index_format=cnf.index_format)

    # lookup checksums for sample ids
    repo = create_signature_repo()
    removed_ids = set(sample_ids)
    records = [
        record
        for sid in removed_ids
        for record in repo.get_by_sample_id_or_checksum(
            sample_id=sid, kmer_size=cnf.kmer_size
        )
    ]
    checksums_to_remove = {r.signature_checksum for r in records}
    for checksum in list(checksums_to_remove):
        others = repo.get_by_sample_id_or_checksum(
            checksum=checksum, kmer_size=cnf.kmer_size
        )
        if any(
            r.sample_id not in removed_ids
            and not r.exclude_from_analysis
            and not r.marked_for_deletion
            for r in others
        ):
            checksums_to_remove.remove(checksum)

    # Retrying after a metadata-update failure must still reconcile flags,
    # even if the previous attempt already removed the index entry.
    if checksums_to_remove:
        if index.index_path.exists():
            checksums_to_remove.intersection_update(index.list_signature_checksums())
        else:
            checksums_to_remove.clear()

    result = (
        index.remove_signatures(checksums_to_remove)
        if checksums_to_remove
        else RemoveResult(is_successful=True, warnings=[], removed_count=0, removed=[])
    )
    if not result.is_successful:
        raise RuntimeError(f"Failed to remove signatures from index: {result.warnings}")

    # unmark indexed status in db
    _set_index_status(
        repo, [r.sample_id for r in records], kmer_size=cnf.kmer_size, indexed=False
    )
    return result.model_dump()


@_serialized_mutation
def exclude_from_analysis(sample_ids: list[str]) -> dict[str, bool | list[str]]:
    """
    Exclude signatures from being included in analysis without removing them.

    :param sample_ids list[str]: Sample ids of signatures to exclude

    :return: result message
    :rtype: str
    """
    LOG.info("Excluding %d signatures from future analysis.", len(sample_ids))
    # unmark indexed status in db
    excluded_samples: list[str] = []
    repo = create_signature_repo()
    for sid in sample_ids:
        status = repo.exclude_from_analysis(sid)
        if status:
            excluded_samples.append(sid)

    all_ok = len(excluded_samples) == len(sample_ids)
    return {"ok": all_ok, "excluded": excluded_samples, "to_exclude": sample_ids}


@_serialized_mutation
def include_in_analysis(sample_ids: list[str]) -> dict[str, str | bool | list[str]]:
    """
    Include signatures in downstream analysis.

    :param sample_ids list[str]: Sample ids of signatures to exclude

    :return: result message
    :rtype: str
    """
    LOG.info("Including %d signatures in future analysis.", len(sample_ids))
    # unmark indexed status in db
    repo = create_signature_repo()

    included: list[str] = []
    for sid in sample_ids:
        status = repo.include_in_analysis(sid)
        if status:
            included.append(sid)

    all_ok = len(included) == len(sample_ids)
    return {"ok": all_ok, "included": included, "to_include": sample_ids}


def _lookup_checksums_from_sample_ids(
    sample_ids: Iterable[str] | None, repo: SignatureRepository
) -> list[str] | None:
    """Lookup checksums for sample ids."""
    if sample_ids is None:
        return None

    checksums: list[str] = []
    for sample_id in sample_ids:
        records = repo.get_by_sample_id_or_checksum(sample_id=sample_id)
        checksums.extend(record.signature_checksum for record in records)
    return list(dict.fromkeys(checksums))


def _resolve_sample_matches(
    matches: list[SimilarResult],
    repo: SignatureRepository,
    *,
    kmer_size: int,
    subset_sample_ids: Iterable[str] | None = None,
    limit: int | None = None,
) -> list[SimilarSampleResult]:
    """Expand signature matches into unique, eligible sample matches."""
    allowed_sample_ids = set(subset_sample_ids) if subset_sample_ids is not None else None
    resolved: list[SimilarSampleResult] = []
    seen_sample_ids: set[str] = set()

    if limit is not None and limit <= 0:
        return []

    for match in matches:
        records = repo.get_by_sample_id_or_checksum(
            checksum=match.md5, kmer_size=kmer_size
        )
        for record in sorted(records, key=lambda item: item.sample_id):
            if record.exclude_from_analysis or record.marked_for_deletion:
                continue
            if allowed_sample_ids is not None and record.sample_id not in allowed_sample_ids:
                continue
            if record.sample_id in seen_sample_ids:
                continue

            resolved.append(
                SimilarSampleResult(
                    sample_id=record.sample_id,
                    signature_checksum=match.md5,
                    containment=match.containment,
                    jaccard_similarity=match.jaccard_similarity,
                    max_containment=match.max_containment,
                )
            )
            seen_sample_ids.add(record.sample_id)
            if limit is not None and len(resolved) >= limit:
                return resolved

    return resolved


def _load_signatures_from_sample_id(sample_ids: list[str], kmer_size: int | None = None) -> SourmashSignatures:
    """Load signatures from sample ids."""
    return [signature for _, signature in _load_sample_signatures(sample_ids, kmer_size)]


def _load_sample_signatures(
    sample_ids: list[str], kmer_size: int | None = None, *, include_excluded: bool = False
) -> list[tuple[str, SourmashSignature]]:
    """Load signatures paired with the sample id they were loaded for."""
    LOG.debug("Load signatures to memory")
    repo = create_signature_repo()

    signatures: list[tuple[str, SourmashSignature]] = []
    for sample_id in sample_ids:
        records = repo.get_by_sample_id_or_checksum(sample_id=sample_id, kmer_size=kmer_size)

        if not records:
            LOG.error("No signature found for sample_id=%s", sample_id)
            continue

        if len(records) > 1:
            LOG.error(
                "Multiple signature records for sample_id=%s; kmer_size=%s",
                sample_id,
                kmer_size,
            )
            continue

        record = records[0]

        if record.marked_for_deletion or (
            record.exclude_from_analysis and not include_excluded
        ):
            LOG.info("Skipping excluded signature %s", sample_id)
            continue

        sigs = read_signatures(record.signature_path, kmer_size=kmer_size)
        signatures.extend((sample_id, sig) for sig in sigs)
    return signatures


def search_similar(
    sample_id: str,
    estimate_ani: AniEstimateOptions = AniEstimateOptions.JACCARD,
    min_similarity: float = 0.5,
    limit: int | None = None,
    subset_sample_ids: list[str] | None = None,
) -> dict[str, Any]:
    """
    Find signatures similar to reference signature.

    :param sample_id str: The id of reference sample
    :param min_similarity float: Minimum similarity score
    :param limit int | None: Limit the result to x samples, default to None

    :return: list of the similar signatures
    :rtype: SimilarSignatures
    """
    kmer_size = cnf.kmer_size
    repo = create_signature_repo()
    records = repo.get_by_sample_id_or_checksum(sample_id=sample_id, kmer_size=kmer_size)
    if not records:
        raise FileNotFoundError(f'No record found for sample_id: "{sample_id}"')
    
    record = records[0]

    index = create_index_store(
        get_index_path(cnf.signature_dir, cnf.index_format),
        index_format=cnf.index_format,
    )

    # build search config
    subset_checksums = _lookup_checksums_from_sample_ids(subset_sample_ids, repo)
    search_cnf = SimilaritySearchConfig(
        min_similarity=min_similarity,
        # Limit after resolving checksums to sample IDs. A checksum can belong
        # to multiple samples and duplicate index entries must not consume the
        # user-facing sample limit.
        limit=None,
        ani_estimate=estimate_ani,
        subset_checksums=subset_checksums,
        ksize=kmer_size
    )

    # lookup sample ids from matches
    result = get_similar_signatures(record.signature_path, index, search_cnf)
    matches = _resolve_sample_matches(
        result.matches,
        repo,
        kmer_size=kmer_size,
        subset_sample_ids=subset_sample_ids,
        limit=limit,
    )
    LOG.info(
        "Finding samples similar to %s with min similarity %s; limit %s",
        sample_id,
        min_similarity,
        limit,
    )
    response = result.model_dump(mode="json")
    response["matches"] = [match.model_dump(mode="json") for match in matches]
    return response


def cluster_samples(sample_ids: list[str], cluster_method: str = "single") -> str:
    """
    Cluster multiple sample on their sourmash signatures.

    :param sample_ids list[str]: The sample ids to cluster
    :param cluster_method int: The linkage or clustering method to use, default to single

    :raises ValueError: raises an exception if the method is not a valid MSTree clustering method.

    :return: clustering result in newick format
    :rtype: str
    """
    LOG.info("Prepare to cluster %d signatures", len(sample_ids))
    try:
        method = ClusterMethod(cluster_method)
    except ValueError as error:
        msg = f'"{cluster_method}" is not a valid cluster method'
        LOG.error(msg)
        raise ValueError(msg) from error

    # Explicit basket clustering may include failed-QC samples without changing
    # their eligibility for indexing and similarity searches.
    loaded = _load_sample_signatures(
        sample_ids, kmer_size=cnf.kmer_size, include_excluded=True
    )
    loaded_counts = Counter(sample_id for sample_id, _ in loaded)
    invalid_ids = [
        sample_id
        for sample_id, count in Counter(sample_ids).items()
        if loaded_counts[sample_id] != count
    ]
    if invalid_ids:
        raise ValueError(
            "Could not load exactly one MinHash signature per selected sample: "
            + ", ".join(invalid_ids)
        )
    leaf_names = [sample_id for sample_id, _ in loaded]

    LOG.info("Cluster %d signatures", len(loaded))
    tree, _ = cluster_signatures([signature for _, signature in loaded], method)

    LOG.debug("Creating newick tree; leaf names: %s", leaf_names)
    newick = tree_to_newick(node=tree, newick="", parentdist=tree.dist, leaf_names=leaf_names)
    return newick


def find_similar_and_cluster(
    sample_id: str,
    min_similarity: float = 0.5,
    limit: int | None = None,
    subset_sample_ids: list[str] | None = None,
    cluster_method: str = "single",
) -> str:
    """
    Find similar samples and cluster them on their minhash profile.

    :param sample_id str: The id of reference sample
    :param min_similarity float: Minimum similarity score
    :param limit int | None: Limit the result to x samples, default to None
    :param cluster_method int: The linkage or clustering method to use, default to single
    :param subset_sample_ids list[str] | None: Narrow the search to the following ids

    :raises ValueError: raises an exception if the method is not a valid MSTree clustering method.

    :return: clustering result in newick format
    :rtype: str
    """
    # validate input
    try:
        method = ClusterMethod(cluster_method)
    except ValueError as error:
        msg = f'"{cluster_method}" is not a valid cluster method'
        LOG.error(msg)
        raise ValueError(msg) from error
    LOG.info(
        "Finding samples similar to %s with min similarity %s; limit %s",
        sample_id,
        min_similarity,
        limit,
    )
    results = search_similar(
        sample_id=sample_id,
        min_similarity=min_similarity,
        limit=limit,
        subset_sample_ids=subset_sample_ids,
    )
    matches = results["matches"]
    LOG.info("Found %d similar samples", len(matches))

    # if 1 or 0 samples were found, return empty newick
    if len(matches) < 2:
        LOG.warning("Invalid number of samples found, %d", len(matches))
        return "()"

    # load sequence signatures to memory
    repo = create_signature_repo()
    kmer_size = cnf.kmer_size
    sample_ids: list[str] = []
    for match in matches:
        sample_ids.append(match["sample_id"])
    signatures = _load_signatures_from_sample_id(sample_ids, kmer_size=kmer_size)

    if len(signatures) != len(sample_ids):
        raise ValueError("Could not load one signature for every similar sample")

    # cluster samples
    LOG.info("Cluster samples...")
    tree, _ = cluster_signatures(signatures, method)
    newick = tree_to_newick(tree, "", tree.dist, sample_ids)
    return newick


def run_data_integrity_check() -> None:
    """Check integrity of the minhash service and save report to db."""

    report = check_signature_integrity(InitiatorType.SYSTEM, cnf)
    repo = create_report_repo()
    LOG.info("Saving report to database")
    repo.save(report)

    report_error = (
        cnf.notification.integrity_report_level == IntegrityReportLevel.ERROR
        and report.has_errors
    )
    report_warning = all(
        [
            cnf.notification.integrity_report_level == IntegrityReportLevel.WARNING,
            report.has_errors or report.has_warnings,
        ]
    )
    if cnf.is_notification_configured and (report_error or report_warning):
        # notify admins of errror
        message = EmailApiInput(
            recipient=cnf.notification.recipient, subject="MinHash Integrity report"
        )
        dispatch_email(str(cnf.notification.api_url), message)


def get_data_integrity_report() -> dict[str, Any] | None:
    """Check integrity of the minhash service and save report to db."""

    LOG.info("Get last integrity report from the database")
    repo = create_report_repo()
    report = repo.get_latest()
    if report is not None:
        return report.model_dump(mode="json")
    return None


@_serialized_mutation
def cleanup_removed_files() -> None:
    """Cleanup files marked for removal."""
    two_weeks_ago: dt.datetime = dt.datetime.now(dt.UTC) - dt.timedelta(weeks=2)

    store = SignatureStorage(base_dir=cnf.signature_dir, trash_dir=cnf.trash_dir)
    repo = create_signature_repo()
    protected_paths = {str(r.signature_path) for r in repo.get_all_signatures()}
    n_removed = store.purge_older_than(
        cutoff=two_weeks_ago, protected_paths=protected_paths
    )
    LOG.info("Cleanup removed %d files", n_removed)
