# Minhash service

Service operating on Minhashes for the Bonsai API.

## Configuration

The minhash service is configured by either modifying the `config.py` file or by setting the corresponding environmental variables. The following variables are mandatory and need to be set to match your system

- `KMER_SIZE` - Must match the size used when generating the signatures
- `DB_PATH` - Path to the folder where genome signatures and index are stored
- `REDIS_HOST` - Redis server host URL
- `REDIS_PORT` - Redis server port

## Tasks

### add_signature

Write signature to database

### remove_signature

Remove signature from database

### index

Add signature to database index

### similar

Find signatures similar to reference

### cluster

Cluster signatures with their minhash profile

### find_similar_and_cluster

Combination of `similar` and `cluster`. For first finding signatures similar to reference and then cluster in one job.

## Catching up an offline migration

Use `minhash-service catch-up-index` for an existing import backlog. It inventories
the ready, deferred, scheduled and failed MinHash jobs and counts the signatures
registered in the Bonsai API database. The default invocation is read-only.
The command uses the worker's Redis, MinHash MongoDB and signature directory.
Set `--bonsai-database NAME` if the API database on that MongoDB server differs
from the default `bonsai` or the worker's `DATABASE_NAME` environment setting.

For a Compose deployment, use the same Compose project and service configuration
as the running instance. Verify that the one-off container mounts the existing
signature volume. Compare its inventory with the expected import size before applying.

For a Docker Hub deployment, build the migration branch on the build host. The
Dockerfile expects `minhash_service/` at the top of its build context. From the
Bonsai checkout, the following builds from the committed service files and tags
the image with the branch commit. The smoke test checks the packaged command.

```sh
git switch fix/minhash-migration-catch-up
migration_image="clinicalgenomicslund/bonsai-minhash-clustering:catch-up-$(git rev-parse --short HEAD)"
git archive HEAD minhash_service | docker build --target production -f minhash_service/Dockerfile -t "$migration_image" -
docker run --rm "$migration_image" minhash-service catch-up-index --help
docker push "$migration_image"
```

On the staging host, temporarily set the `image:` for `minhash_service` to that
exact tag. Pull it and run the inventory as a one-off container. The existing
worker can continue processing during this step. For a deployment built locally,
use `docker compose build minhash_service` in place of the pull.

```sh
docker compose pull minhash_service
docker compose run --rm --no-deps minhash_service minhash-service catch-up-index
```

When ready for the handover, pause submissions, QC edits and searches. Stop the
MinHash worker with enough time to finish its current job. Keep Redis and MongoDB
running throughout the migration.

```sh
docker compose stop -t 1900 minhash_cron_service minhash_service
docker compose run --rm --no-deps minhash_service minhash-service catch-up-index --apply
```

The command recovers the registered upload payloads, checks the stored files,
and uses the API's final QC status for the configured k-mer size. It builds the
index once and verifies unique checksum membership and per-sample index flags.
RQ records the superseded upload and index/QC jobs as canceled. Their job records
remain available for inspection. Other tasks and jobs needed by unresolved
dependencies stay in their queues or registries.

On interruption, rerun the same command with the worker stopped. It reuses
verified files and an index that already matches the final state. A partial run
exits nonzero and reports counts and retained migration job IDs. Check those jobs
and any missing registered signatures before restarting. The existing Bonsai
Doctor report can locate missing resources by sample once the worker is available.
After successful verification, restore the original `minhash_service` image tag
in staging's configuration and start the stopped containers.

```sh
docker compose start minhash_service minhash_cron_service
```

## Repairing the index

After deploying these fixes to every MinHash worker, pause similarity searches
and run these commands in the service environment
with its usual MongoDB connection and signature-volume configuration:

```sh
minhash-service recreate-index --dry-run
minhash-service recreate-index --force
minhash-service check-integrity
```

The dry run lists the eligible sample count without changing files or flags.
The rebuild validates every eligible signature, replaces the collection with one
entry per checksum, and reconciles index flags for the configured k-mer size.
It restores missing entries and removes historical duplicates and stale entries.
An empty eligible collection clears the index. Resume searches after checking the
report. A metadata update failure is reported as an error; rerunning the rebuild
reconciles partially updated flags.

Excluded samples and samples marked for deletion are omitted. The old
`--include-excluded` option has been removed so repair follows the same eligibility
rules as normal indexing. To index an excluded sample, include it in analysis
first. The command rejects k-mer sizes different from the service configuration.

RocksDB replacement retains the previous directory until the new index has been
opened successfully and restores it if replacement fails. Replacement is a
maintenance operation: reads must be paused while it runs. A shared-volume workflow
lock automatically serializes imports, QC changes, deletions, index updates, and
cleanup with the rebuild, from metadata snapshot through flag reconciliation.
All workers must use the same signature volume; direct database edits bypass this lock.
An empty SBT collection uses a Bonsai marker file because Sourmash cannot reload
an SBT archive with no leaves; adding signatures replaces it with a normal SBT.

Deletion marks metadata first, removes index entries and stages unshared files,
then deletes metadata. Failures leave marked records for retry via the same
remove task. Staged files are verified by file checksum on retry and protected
from cleanup while metadata still references their original paths. Trash defaults
to `signature_dir/trash`; an explicit `TRASH_DIR` must also be persistent and shared
by all workers.
