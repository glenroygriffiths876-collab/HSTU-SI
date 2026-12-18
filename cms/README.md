# HSTU Research and Data Repository CMS
The HIV/STI/TB Unit manages the existing repository through the staff workspace at **/admin/** on the server running this release. After a manager publishes an item, the public catalogue, search, filters and document links update from the same database. An open online page also checks for updates. Routine staff work takes place in the browser.

## Open a private staff preview on GitHub
[Launch or resume the HSTU staff preview](https://github.com/codespaces/new/glenroygriffiths876-collab/HSTU-SI/tree/cms-backend-development?quickstart=1)

Sign in to GitHub and choose **Create codespace** or **Resume this codespace**. When the workspace opens, select **Open staff dashboard** in **OPEN-STAFF-PREVIEW.md**. The same private file gives you your preview username and password. If the file is closed, open it from the workspace file list. No terminal commands are required.

Upload a sample manual, publish it and follow **View your public-site preview** to see the result. This is a private copy of the repository. Resuming the same codespace keeps its database and uploads. Deleting the codespace removes its copy. GitHub applies the account's Codespaces allowance and billing settings. Keep port 8080 private and stop the codespace when finished.

## Staff and Ministry handover
- [Illustrated staff user guide (PDF)](docs/HSTU_Staff_User_Guide.pdf) and [accessible text edition](docs/STAFF.md)
- [Ministry IT technical guide (PDF)](docs/HSTU_Ministry_IT_Technical_Guide.pdf) and [installation and recovery commands](docs/MINISTRY_IT.md)
- [Portable deployment files](deploy) including the Dockerfile, Compose configuration, systemd unit, environment template and HTTPS reverse-proxy example
- [Baseline inventory and screenshots](evidence/BASELINE.md), [migration reconciliation](evidence/MIGRATION.md), [acceptance and regression report](evidence/REGRESSION.md) and [security assessment](evidence/SECURITY.md)

## Local installation
Use Python 3.12 from the release root. Set HSTU_STATE to a writable local directory outside the repository. The installation saves the database and all uploaded files there across restarts. Install Poppler utilities if automatic PDF covers are wanted.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r cms/requirements.lock
export HSTU_STATE="$PWD/../hstu-data"
export HSTU_ORIGIN=http://127.0.0.1:8080
python -m cms migrate
python -m cms create-admin unit.admin --name "Unit Administrator"
python -m cms serve --bind 127.0.0.1 --port 8080
```

Open http://127.0.0.1:8080/admin/ for staff or http://127.0.0.1:8080/ for the public website. Choose a personal administrator passphrase at the console prompt. For Ministry staging, set the exact HTTPS origin and use the persistent service identity, TLS proxy and backup procedures in the technical guide.

## How the files fit together
- **store.py** defines the SQLite schema, transactions, accounts, catalogue versions and file storage.
- **legacy.py** and **migrate.py** read the original tracked site and import content. Running the migration again preserves later staff work.
- **auth.py**, **files.py** and **content.py** check permissions, file formats, editorial fields, revisions and publishing rules.
- **app.py** exposes staff and public routes, protected attachments, the PDF reader and stable resource addresses.
- **public.py** and **ui/public.js** integrate live records into the approved public design. **ui/** also contains the staff workspace.
- **maintenance.py** and **__main__.py** provide account recovery, backup verification and restoration into a fresh directory.
- **tests/** contains automated desktop, phone-viewport and server-restart tests. Its dependencies are optional in production. Pull-request checks exercise staff publishing and recovery, all 91 document files and a temporary HTTPS container deployment.

GitHub Pages can continue to show the original static public design. The dashboard and live publishing require the backend service on Ministry infrastructure. Publishing the branch by itself does not activate the staff address on the official website.
