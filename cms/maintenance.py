"""Consistent SQLite backups include document/image bytes, versions, accounts and audit history."""
import getpass
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from datetime import datetime, timezone
from .content import fail
from .store import connect, db, log, now, password_hash, state_dir, uid

def backup_dir():
    path=state_dir()/"backups"
    path.mkdir(mode=0o700,exist_ok=True)
    return path

def check_database(path,deep=True):
    c=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
    try:
        if c.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or c.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Backup database failed integrity checks")
        if c.execute("SELECT value FROM settings WHERE key='schema'").fetchone()!=("1",):
            raise ValueError("Unsupported database schema")
        count=0
        for key,size,raw in c.execute("SELECT id,bytes,data FROM media") if deep else []:
            if len(raw)!=size or hashlib.sha256(raw).hexdigest()!=key:
                raise ValueError("Backup contains damaged media")
            count+=1
        return count
    finally:
        c.close()

def backup(actor=None):
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    name=f"repository-{stamp}-{uid()[:8]}.sqlite3"
    final=backup_dir()/name; temp=final.with_suffix(".part")
    src=connect();dest=sqlite3.connect(temp)
    try:
        src.backup(dest,pages=256)
        dest.execute("DELETE FROM sessions");dest.execute("DELETE FROM limits");dest.commit()
        dest.close();src.close()
        check_database(temp)
        os.chmod(temp,0o600);os.replace(temp,final)
    finally:
        dest.close();src.close();temp.unlink(missing_ok=True)
    with db(True) as c:
        log(c,actor,"Verified backup",name,name)
    return name

def restore(source,target):
    source=Path(source).resolve(); target=Path(target).resolve()
    if target.exists():
        raise ValueError("Choose a new, empty recovery directory to protect the running database.")
    check_database(source)
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as staging:
        stage=Path(staging)/"restored";stage.mkdir(mode=0o700)
        dest=stage/"repository.sqlite3"
        a=sqlite3.connect(source.as_uri()+"?mode=ro",uri=True);b=sqlite3.connect(dest)
        try:
            a.backup(b);b.execute("DELETE FROM sessions");b.execute("DELETE FROM limits")
            b.execute("INSERT INTO audit(time,action,subject,label) VALUES(?,'Restored backup',?,?)",(now(),source.name,source.name))
            b.commit()
        finally:
            a.close();b.close()
        check_database(dest);os.chmod(dest,0o600);os.rename(stage,target)

def account(username,name,password,role="admin",reset=False):
    from .auth import password_rule, username_rule
    username=username_rule(username);password_rule(password)
    with db(True) as c:
        row=c.execute("SELECT id FROM users WHERE username=?",(username,)).fetchone()
        if reset and row:
            c.execute("UPDATE users SET password=?,must_change=0 WHERE id=?",(password_hash(password),row[0]))
            c.execute("DELETE FROM sessions WHERE user=?",(row[0],));log(c,None,"Console password recovery",row[0],username)
        elif not reset and not row:
            ident=uid()
            c.execute("INSERT INTO users(id,username,name,role,password) VALUES(?,?,?,?,?)",(ident,username,name,role,password_hash(password)))
            log(c,None,"Console account creation",ident,username)
        else:
            raise ValueError("Account does not exist for recovery, or already exists for creation.")
