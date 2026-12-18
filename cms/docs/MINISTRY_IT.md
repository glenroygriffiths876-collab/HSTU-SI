# Ministry IT technical guide
## What the service runs
HSTU uses a same-origin Python 3.12 ASGI service with FastAPI and Uvicorn. One SQLite database on a persistent local disk holds content, files, permissions, versions, staff identities and the audit log. The application serves the public site at / and staff at /admin/. Ordinary publishing works without Git, an AI service or a hosted CMS account.
### Publication path
A staff member saves a private working copy. Publishing atomically updates the live record, its file references, the generation number and activity history. Existing public templates and scripts consume the live catalogue. Open online pages check the generation every eight seconds and when connectivity returns. Draft previews require an active staff session. The service worker supplies the previously visited public shell offline.
### Source and storage
The project root contains the approved public assets. The cms directory contains the service, templates, SQL schema and portable configuration. Original identifiers and file aliases are preserved. Content-addressed media are stored as SQLite BLOBs. The database, its WAL files and backups must be outside the webroot and survive a code release. Historical attachments can be retrieved when an older version is restored.
### Required infrastructure
Provide a maintained Linux host or equivalent tested platform, Python 3.12 with SQLite BLOB support, persistent local storage, a Ministry DNS name, a TLS-terminating reverse proxy and a private backup destination. Use one service instance on a local filesystem with SQLite locking. Start the pilot at 2 CPU cores and 2 GB RAM, then measure under the expected load. The seeded database is approximately 224 MiB. Allocate room for growth, WAL, multiple snapshots and a recovery copy.
### Optional components
Poppler's pdftoppm generates first-page covers. Docker Compose packages the same application and adds Poppler. A Ministry identity-aware gateway may add MFA. The application maintains its own accounts and roles. Native SSO, account provisioning from a directory and distributed multi-host database writes require a separate integration.
## Install and start on a Ministry pilot host
Use a separate staging hostname and a service account named hstu. Put the release in /opt/hstu/current. Create /var/lib/hstu owned by hstu with mode 0700. Keep the application directory readable and writable only by the deployment administrator. Create /etc/hstu/repository.env from cms/deploy/environment.example with an exact staging HTTPS origin and the persistent state directory.
### Native installation
Run the following from the release root. Install wheels from an approved package mirror or internal wheelhouse. Use an administrative shell for installation. Run migration, account creation and the application as the hstu account with HSTU_STATE and HSTU_ORIGIN exported from the service configuration.
```sh
python3.12 -m venv /opt/hstu/venv
/opt/hstu/venv/bin/pip install -r cms/requirements.lock
. /opt/hstu/venv/bin/activate
python -m cms migrate
python -m cms create-admin unit.admin --name "Unit Administrator"
python -m cms serve --bind 127.0.0.1 --port 8080
```
The account command prompts twice for the passphrase. Supply it privately and keep credentials outside source control. Stop the foreground pilot before enabling the packaged systemd unit. Install cms/deploy/hstu.service under /etc/systemd/system, reload systemd and enable the service. Use journalctl -u hstu for service errors.
### Container installation
Export HSTU_ORIGIN for the staging host. Run from the repository root. The Compose file maps the service to loopback port 8080 and mounts repository-data at /var/lib/hstu. Keep the volume across image and application upgrades.
```sh
docker compose -f cms/deploy/compose.yaml up -d --build
docker compose -f cms/deploy/compose.yaml exec repository \
  python -m cms create-admin unit.admin
```
### HTTPS and routing
Adapt cms/deploy/nginx.conf.example with the staging hostname and certificate paths. Test nginx configuration before reloading. Proxy the entire origin, preserve its Host header, turn off proxy caching and keep the backend port private. Serving the old asset directory directly would bypass publication checks. Only loopback development can use HTTP. No front-end compilation or content rebuild is required.
## Accounts, files and data protection
### Roles and recovery
If the Unit already received an individual temporary password, IT can activate the corresponding private account file on the intended deployment. With the service account and environment configured as above, run `python -m cms activate-staff HSTU_Staff_Activation.json`. For the packaged container, run the following from the release directory.

```sh
docker compose -f cms/deploy/compose.yaml exec -T repository python -m cms activate-staff - < HSTU_Staff_Activation.json
```

The file contains a password verifier and belongs in private storage outside the website. Check the sender and the intended staff member before use. The site address in the file must match `HSTU_ORIGIN`. On first sign-in the staff member must choose a new password before editing. Repeating activation preserves later password changes, role changes and deactivation. A Unit administrator must review conflicting existing accounts.

A System Administrator manages accounts, categories, editorial work and backups. A Content Manager can edit, publish, recover and manage categories. A Content Editor saves drafts, uploads files, previews and restores versions into drafts. A Reviewer can read and preview work. Staff choose individual accounts. A reset, role change or deactivation invalidates the affected sessions.
Use User management to add a staff member or assign a temporary passphrase. The account holder chooses their own passphrase on sign-in. For console recovery an authorised operator can run the command below with the correct volume selected. The command is interactive and is recorded in Activity history.
```sh
python -m cms reset-password unit.admin
```
### Security boundaries
Passphrases use salted scrypt. Session cookies use HttpOnly, SameSite=Strict and Secure on HTTPS. Sessions expire after 30 minutes idle or eight hours total. State changes require the configured origin and an anti-forgery token. Access is checked again inside write transactions. Revision checks stop one editor from silently overwriting another. Staff and unpublished files are marked private, no-store.
The application limits sign-in attempts per account and socket peer. Behind the included proxy the peer is the proxy itself. Ministry edge controls should apply an appropriate per-client rate limit and monitoring. Confirm peak-volume behaviour on staging. The original public layout runs existing inline scripts. Staff editing uses structured fields, text escaping and a more restrictive staff content-security policy.
### Files and privacy
Accept plain PDFs up to 2,000 pages or still JPEG, PNG and WebP images. The upload limit is 32 MiB per file. Image input is limited to 32 megapixels and is re-encoded to a maximum edge of 3,200 pixels. PDFs with active or embedded content are refused. Imported legacy originals are preserved and should be included in the Ministry's content review. Only live file references are available to visitors.
Accounts, audit entries, historical backups and activity are administrative data. Use approved encrypted disks and protected backup destinations. Assign owners for access reviews, retention, staff departure and incident handling. The repository is for published programme material. Keep patient records, case details and identifiable clinical information outside it.
## Back up, prove recovery and roll back
### Make a consistent backup
An administrator can choose Settings and backups, then Create verified backup. An operator can use the command below under the service identity. Both use the SQLite backup API and verify integrity, relationships and the size and SHA-256 digest of every media object. The verified copy appears in the backups subdirectory of HSTU_STATE.
```sh
python -m cms backup
```
Copy the resulting file to protected Ministry backup storage. Set a retention period, retention owner and recovery objectives. Schedule this command with a Ministry scheduler. Check the exit code, age of the last successful off-host copy and space remaining. Keep at least one release package and configuration alongside the recovery plan. Backup downloads contain staff account hashes and historical content.
### Rehearse restoration
Set SNAPSHOT to the full path of a verified Ministry backup. Set RECOVERY to a destination directory that does not yet exist and whose parent the service account can write to.
```sh
python -m cms verify-backup "$SNAPSHOT"
python -m cms restore "$SNAPSHOT" "$RECOVERY"
```
Restore verifies the source, stages and checks a new database, removes old sessions and records the restoration. Launch a separate pilot process using the restored HSTU_STATE, a matching staging HSTU_ORIGIN and a separate port. Sign in again. Find a known item, check its versions and open and download its PDF. Record the drill result and duration.
### Switch back safely
Before an upgrade, record the deployed release, save the proxy configuration and make a verified database backup. If application rollback is necessary, stop writes, preserve the failed installation and switch to the known compatible release and its matching database. Verify public sample URLs, staff login and file access before reopening editing. Reconcile any work since the snapshot with staff.
For first cutover, also preserve the Ministry's currently deployed static site and routing configuration. They can be restored while the CMS volume is retained. This returns the public catalogue to its prior published state. Protect confidential or withdrawn files in any static fallback and resolve content differences before switching traffic.
## Operate the pilot and approve cutover
### Daily operation and troubleshooting
- A failed sign-in can mean an expired session, a required passphrase change, a deactivated account or a temporary rate limit. Confirm the exact HTTPS origin, the account status and proxy Host header. Review Activity history. A temporary sign-in limit expires after its window.
- A successful upload still needs a draft save and a publish action. For a missing live item, check destination, category, both photo visibility options and publication status. A shared file remains available if another live item legitimately references it.
- A failed PDF upload may have encryption, active elements or excess size. Ask the author for an ordinary exported PDF. If the PDF uploaded but no cover appeared, check pdftoppm or upload a cover separately.
- For unexpected stale content, check /cms-generation after a publish, the browser's online state, the active service worker and the reverse proxy cache. Offline copies can show previously public material. A server cannot recall a file already downloaded by a visitor.
- Monitor disk space, backup success, service restarts and authentication failures. Use restricted logs, review package advisories and rehearse recovery after operating-system or dependency updates.
### Reproduce the isolated acceptance run
On a test host, install Poppler and set CHROMIUM to the Chromium executable. The suite creates its own accounts, volume and server.
```sh
python -m pip install -r cms/tests/requirements.txt
python -m cms.tests.acceptance --output /tmp/hstu-acceptance
```
Find the 40 results in cms/evidence/acceptance.json and the original inventory in cms/evidence/BASELINE.md.
### Ministry approval checklist
Confirm hosting OS, disk persistence, capacity, TLS renewal, exact hostname, allowed external source links and edge request limits. Confirm off-host backup ownership, retention and the restore drill. Compare the existing Ministry server's asset manifest with the supplied baseline and reconcile any Ministry-only changes. Trial a real handset, screen reader, keyboard and concurrent-user load on the Ministry network.
Have the Unit publish a manual on staging, check it on a separate physical phone, then withdraw and recover it. Obtain content-owner, data-protection and IT security sign-off before any official cutover. A separate runner verified container startup, Nginx TLS and a 277-file backup after container recreation. Verify Ministry certificates, server contents and traffic on the target host.
