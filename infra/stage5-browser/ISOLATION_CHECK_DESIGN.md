# Stage 5 isolation controls

These controls are authored and unexecuted. The earlier design separated host
metadata, container filesystem evidence and database identity. The implementation
below preserves those boundaries. Never inspect or reuse the earlier disposable
PostgreSQL container. Runtime and database actions require separate approval.

1. **Before startup.** Run the host script with PreStart only after review. It
   checks the Compose and PostgreSQL script fingerprints. Its result covers
   static configuration only. Review the image provenance and record the full
   ID of the newly authorized container and the expected immutable image ID at
   creation. Never infer IDs from the previous disposable environment.
2. **Host metadata.** PostStart queries only the exact Compose project/service
   labels and requires exactly the independently recorded container ID, image
   ID and expected name. The private internal bridge must have only the new
   database endpoint. There may be no host port or unapproved mount. Windows
   bind paths must canonicalize to the expected files. The only accepted
   Docker Desktop translations are drive paths and the explicitly supported
   /run/desktop/mnt/host or /host_mnt drive mapping. Unexpected representations,
   mount evidence, peers, restart timestamps or IDs must stop the process.
3. **Container filesystem.** The coordinator checks the mounted probe digest
   and invokes that probe by the full container ID as postgres. It requires
   PID 1 to be PostgreSQL, checks the same mount namespace, resolves the
   postmaster's working directory and compares it with postmaster.pid and
   configured PGDATA. It checks the longest containing mount, requires the
   expected tmpfs root, rejects nested mounts and data-tree symlinks, and reads
   the native cluster identifier and postmaster start time. The copied ID in
   probe output is only a transport correlation field. The binding is the
   host's exact-ID exec on the pinned local Docker daemon.
4. **Database.** A one-shot process shares the selected container's network
   namespace and opens TCP on its IPv4 loopback. Verify uses the runtime role
   in a read-only transaction. Migrate checks the migration role on the Django
   connection itself. The check compares the database, session and current
   user, address and port, version, effective data_directory, cluster ID,
   instance start time and restricted role attributes. The bootstrap-owned
   zero-argument function exposes only the cluster ID, start time and data
   path. Its fixed search path and restricted EXECUTE replace the need to
   grant broad settings or superuser access to either role.
5. **Correlation and races.** The coordinator compares host and filesystem
   evidence before starting the one-shot process and again afterward. It
   rejects evidence older than 30 seconds at start. The migration uses the
   checked connection, holds a session advisory lock, denies reconnects and
   rechecks the connection after migration and after the privilege transaction.
   The pre-migration runtime Verify operation is independent and never
   substitutes for the migration connection check.

The boundary trusts the Windows operator, Docker daemon and reviewed images.
It is not cryptographic attestation or protection against a privileged host.
An independently authorized container could share a namespace without a new
network endpoint. No other operation may join that namespace during the
check. The probes do not continuously attest to mount or process state. A
change during execution can leave a partial database outcome even if the
post-operation check fails. See MIGRATION_PROCEDURE.md for the response.

Do not grant read-all-settings if the identity function is absent or unusable.
Stop and inspect the fresh initializer and function ownership, ACL and
availability under separately authorized database review. Do not force the
official image to rerun its initialization or change an existing database.
