"""Start a private demonstration of this checkout using the normal CMS and account system."""
import fcntl
import http.client
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PORT = 8080
ACCOUNT = "preview.staff"


def settings():
    if os.environ.get("CODESPACES") != "true":
        raise RuntimeError("Open the HSTU preview through its GitHub Codespaces link.")
    name = os.environ.get("CODESPACE_NAME", "")
    domain = os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "app.github.dev")
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if not re.fullmatch(label, name) or not re.fullmatch(label + r"(?:\." + label + r")+", domain):
        raise RuntimeError("GitHub did not supply a valid private preview address.")
    git_dir = subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], text=True
    ).strip()
    private = Path(git_dir) / "hstu-codespace-preview"
    private.mkdir(mode=0o700, exist_ok=True)
    origin = f"https://{name}-{PORT}.{domain}"
    os.environ.update(HSTU_STATE=str(private / "data"), HSTU_ORIGIN=origin)
    return private, origin


def welcome(private, origin):
    from cms.maintenance import account
    from cms.store import db, initialize

    initialize()
    with db() as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE username=?", (ACCOUNT,)).fetchone()
    secret = private / "initial-passphrase"
    if not secret.exists():
        if exists:
            raise RuntimeError("The private sign-in file is missing. The existing account was preserved.")
        with secret.open("x") as out:
            out.write(secrets.token_urlsafe(24))
    passphrase = secret.read_text()
    if not exists:
        account(ACCOUNT, "Preview administrator", passphrase)
    note = private / "welcome.md"
    tmp = private / "welcome.new"
    tmp.write_text(
        "# Your private HSTU staff preview\n\n"
        f"[Open staff dashboard]({origin}/admin/)\n\n"
        "Use these details in the sign-in form. If you changed the password, use your own.\n\n"
        f"**Username**  \x60{ACCOUNT}\x60\n\n**Initial password**  \x60{passphrase}\x60\n\n"
        "Choose **Upload a manual** or **Add a photograph** to try publishing. "
        f"[View your public-site preview]({origin}/) to see the result.\n\n"
        "Changes are saved in this private GitHub workspace. Use sample material for the preview. "
        "Keep this sign-in file private. Resume the same workspace to keep your work.\n",
        encoding="utf-8",
    )
    os.replace(tmp, note)
    # A Git symlink holds the path only. The credentials and database stay inside private Git metadata.
    shortcut = ROOT / "OPEN-STAFF-PREVIEW.md"
    if not shortcut.is_symlink():
        if shortcut.exists():
            raise RuntimeError("The welcome-file name is in use. The existing file was preserved.")
        shortcut.symlink_to(note)
    elif shortcut.resolve() != note:
        raise RuntimeError("The welcome shortcut points to a different file.")


def serve(origin):
    import uvicorn
    from cms.app import app

    host = urlsplit(origin).netloc.encode("ascii")
    forwarded_hosts = {b"localhost:8080", b"127.0.0.1:8080", host + b":443"}

    async def forwarded(scope, receive, send):
        # The tunnel may replace Host with its loopback destination. Pin it to this codespace.
        # Core CMS Origin, anti-forgery and staff-account checks remain in effect.
        if scope["type"] == "http":
            headers = [(key, host if key == b"host" and value.lower() in forwarded_hosts else value)
                       for key, value in scope["headers"]]
            scope = dict(scope, scheme="https", headers=headers)
        await app(scope, receive, send)

    uvicorn.run(forwarded, host="127.0.0.1", port=PORT, proxy_headers=False,
                server_header=False, access_log=False)


def ready(origin):
    client = http.client.HTTPConnection("127.0.0.1", PORT, timeout=1)
    try:
        client.request("GET", "/cms-generation", headers={"Host": urlsplit(origin).netloc})
        reply = client.getresponse()
        return reply.status == 200 and reply.read(40).isdigit()
    except (OSError, http.client.HTTPException):
        return False
    finally:
        client.close()


def start(private, origin):
    with (private / "setup.lock").open("a") as setup:
        fcntl.flock(setup, fcntl.LOCK_EX)
        welcome(private, origin)
        with (private / "service.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if ready(origin):
                    return
                raise RuntimeError("The preview is still starting. Check the private service log.")
            # The child inherits the lock until it stops, including after this launcher exits.
            with socket.socket() as port:
                if port.connect_ex(("127.0.0.1", PORT)) == 0:
                    raise RuntimeError("Port 8080 is already being used by another service.")
            with (private / "service.log").open("ab") as log:
                proc = subprocess.Popen(
                    [sys.executable, str(Path(__file__).resolve()), "--serve"], cwd=ROOT,
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                    pass_fds=(lock.fileno(),),
                )
            (private / "service.pid").write_text(str(proc.pid))
            for _ in range(180):
                if proc.poll() is not None:
                    raise RuntimeError("The preview stopped during startup. See the private service log.")
                if ready(origin):
                    return
                time.sleep(0.5)
            proc.terminate()
            raise RuntimeError("The preview took too long to start. See the private service log.")


if __name__ == "__main__":
    os.umask(0o077)
    folder, address = settings()
    if sys.argv[1:] == ["--serve"]:
        serve(address)
    else:
        start(folder, address)
        print("HSTU is ready. Open OPEN-STAFF-PREVIEW.md and select Open staff dashboard.")
