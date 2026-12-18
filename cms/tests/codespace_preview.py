"""Check the private preview sign-in, publication and restart in a disposable checkout."""
import fcntl
import http.client
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / ".devcontainer/start_preview.py"
HOST = "hstu-preview-check-8080.app.github.dev"
ORIGIN = "https://" + HOST


def request(path, method="GET", data=None, host=HOST, headers=None):
    body = json.dumps(data).encode() if data is not None else None
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=25)
    try:
        conn.request(method, path, body=body, headers={
            "Host": host, "Origin": ORIGIN, "Content-Type": "application/json", **(headers or {})
        })
        r = conn.getresponse()
        return r.status, r.headers, r.read()
    finally:
        conn.close()


def main():
    git_dir = Path(subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], text=True
    ).strip())
    private = git_dir / "hstu-codespace-preview"
    if private.exists():
        raise RuntimeError("Run this check in a new, disposable checkout.")
    env = {**os.environ, "CODESPACES": "true", "CODESPACE_NAME": "hstu-preview-check",
           "GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN": "app.github.dev"}
    def start():
        subprocess.run([sys.executable, str(LAUNCHER)], cwd=ROOT, env=env, check=True)
    def stop():
        pid = int((private / "service.pid").read_text())
        os.kill(pid, signal.SIGTERM)
        with (private / "service.lock").open("r") as lock:
            for _ in range(150):
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return
                except BlockingIOError:
                    time.sleep(0.1)
        raise AssertionError("Preview did not stop.")
    start()
    try:
        shortcut = ROOT / "OPEN-STAFF-PREVIEW.md"
        secret = (private / "initial-passphrase").read_text()
        assert (private / "welcome.md") == shortcut.resolve()
        assert ORIGIN + "/admin/" in shortcut.read_text() and secret in shortcut.read_text()
        assert stat.S_IMODE(shortcut.stat().st_mode) == 0o600
        assert stat.S_IMODE(private.stat().st_mode) == 0o700
        subprocess.run(["git", "check-ignore", "-q", "OPEN-STAFF-PREVIEW.md"], cwd=ROOT, check=True)
        assert request("/admin/")[0] == 303
        assert request("/admin/login", host="localhost:8080")[0] == 200
        assert request("/cms-generation", host="wrong.example")[0] == 400
        assert request("/OPEN-STAFF-PREVIEW.md")[0] == 404
        assert request("/.git/hstu-codespace-preview/initial-passphrase")[0] == 404
        user = {"username":"preview.staff", "password":secret}
        assert request("/api/login", "POST", user, headers={"Origin":"https://wrong.example"})[0] == 403
        status, headers, raw = request("/api/login", "POST", user, host="localhost:8080")
        cookie = headers.get("set-cookie", "")
        assert status == 200 and "httponly" in cookie.lower() and "secure" in cookie.lower()
        auth = {"Cookie":cookie.split(";")[0], "X-CSRF-Token":json.loads(raw)["csrf"]}
        assert request("/api/session", headers=auth)[0] == 200
        title = "Codespace staff publication check"
        status,_,raw = request("/api/records","POST",{"kind":"home","fields":{"section":"home","title":title}},headers=auth)
        assert status == 200
        ident = json.loads(raw)["id"]
        status,_,raw = request("/api/records/"+ident,headers=auth)
        assert status == 200
        revision = json.loads(raw)["revision"]
        assert request("/api/records/"+ident+"/publish","POST",{"revision":revision},headers=auth)[0] == 200
        assert title.encode() in request("/")[2]
        pid = (private / "service.pid").read_text()
        start()
        assert (private / "service.pid").read_text() == pid
    finally:
        stop()
    start()
    try:
        assert (private / "initial-passphrase").read_text() == secret
        assert title.encode() in request("/")[2]
        assert request("/api/login","POST",user)[0] == 200
        assert secret.encode() not in (private / "service.log").read_bytes()
    finally:
        stop()
    print("Verified private sign-in, draft publication, protected credentials and restart persistence.")


if __name__ == "__main__":
    main()
