"""Transactional content, identities and media. All durable data lives in one database."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
KINDS = {"research":"Research", "publication":"Publications", "manual":"Manuals and guidelines",
         "poster":"Posters and educational materials", "photo":"Gallery and photographs",
         "service":"Service directory", "page":"Pages and sections", "home":"Homepage",
         "resource":"Other resources", "gia":"Gia content sources"}
ROLES = {"admin":"System Administrator", "manager":"Content Manager", "editor":"Content Editor", "reviewer":"Reviewer"}
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
INSERT OR IGNORE INTO settings VALUES('schema','1'),('generation','0');
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT NOT NULL COLLATE NOCASE UNIQUE,
 name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','manager','editor','reviewer')), password TEXT NOT NULL,
 active INTEGER NOT NULL DEFAULT 1, must_change INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user TEXT NOT NULL REFERENCES users(id),
 csrf TEXT NOT NULL, expires INTEGER NOT NULL, seen INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS limits(key TEXT PRIMARY KEY,start INTEGER NOT NULL,hits INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS media(id TEXT PRIMARY KEY,name TEXT NOT NULL,mime TEXT NOT NULL,bytes INTEGER NOT NULL,
 data BLOB NOT NULL,created INTEGER NOT NULL,creator TEXT);
CREATE TABLE IF NOT EXISTS aliases(path TEXT PRIMARY KEY,media TEXT NOT NULL REFERENCES media(id));
CREATE TABLE IF NOT EXISTS categories(id TEXT PRIMARY KEY,kind TEXT NOT NULL,label TEXT NOT NULL COLLATE NOCASE,
 position INTEGER NOT NULL, UNIQUE(kind,label));
CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,origin TEXT UNIQUE,original TEXT NOT NULL,
 draft TEXT NOT NULL,live TEXT,rev INTEGER NOT NULL DEFAULT 1,deleted INTEGER NOT NULL DEFAULT 0,
 updated INTEGER NOT NULL,published INTEGER);
CREATE INDEX IF NOT EXISTS by_kind ON records(kind,deleted);
CREATE TABLE IF NOT EXISTS versions(id INTEGER PRIMARY KEY,record TEXT NOT NULL REFERENCES records(id),rev INTEGER NOT NULL,
 value TEXT NOT NULL,action TEXT NOT NULL,actor TEXT,time INTEGER NOT NULL,UNIQUE(record,rev));
CREATE TABLE IF NOT EXISTS live_assets(record TEXT NOT NULL REFERENCES records(id),media TEXT NOT NULL REFERENCES media(id),
 PRIMARY KEY(record,media));
CREATE INDEX IF NOT EXISTS media_visibility ON live_assets(media);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,time INTEGER NOT NULL,actor TEXT,action TEXT NOT NULL,
 subject TEXT NOT NULL,label TEXT NOT NULL);
"""
def state_dir():
    return Path(os.environ.get("HSTU_STATE", ROOT.parent / "cms-state")).resolve()

def connect(path=None, *, streamed=False):
    home = state_dir()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    conn = sqlite3.connect(path or home/"repository.sqlite3", timeout=25, isolation_level=None, check_same_thread=not streamed)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=25000")
    return conn

@contextmanager
def db(write=False):
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    finally:
        conn.close()

def initialize():
    with contextmanager_connection() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)

@contextmanager
def contextmanager_connection():
    c=connect()
    try:
        yield c
    finally:
        c.close()

def now():
    return int(time.time())

def uid():
    return uuid.uuid4().hex

def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"))

def log(c, actor, action, subject="", label=""):
    c.execute("INSERT INTO audit(time,actor,action,subject,label) VALUES(?,?,?,?,?)",(now(),actor,action,subject,label))

def changed(c):
    c.execute("UPDATE settings SET value=CAST(value AS INTEGER)+1 WHERE key='generation'")

def keys_of_media(value):
    return {value.get(key) for key in ("attachment","image") if value.get(key)}

def expose(c, rid, value):
    c.execute("DELETE FROM live_assets WHERE record=?", (rid,))
    refs=keys_of_media(value or {})
    if refs:
        original=json.loads(c.execute("SELECT original FROM records WHERE id=?",(rid,)).fetchone()[0])
        if original.get("rootImage") and original.get("imageId")==value.get("image"):
            refs.add(original["rootImage"])
    c.executemany("INSERT INTO live_assets VALUES(?,?)", [(rid,m) for m in refs])
    changed(c)

def version(c,rid,rev,data,action,actor):
    c.execute("INSERT INTO versions(record,rev,value,action,actor,time) VALUES(?,?,?,?,?,?)",
              (rid,rev,dump(data),action,actor,now()))
    log(c,actor,action,rid,data.get("title",""))

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=2**17,r=8,p=1,maxmem=256*1024*1024)
    return salt+"$"+key.hex()

def password_ok(password, encoded):
    return secrets.compare_digest(password_hash(password,encoded.split("$",1)[0]),encoded)

def add_media(c,raw,name,mime,actor=None):
    digest=hashlib.sha256(raw).hexdigest()
    existing=c.execute("SELECT 1 FROM media WHERE id=?",(digest,)).fetchone()
    if not existing:
        c.execute("INSERT INTO media VALUES(?,?,?,?,?,?,?)",(digest,name,mime,len(raw),raw,now(),actor))
    return digest, bool(existing)

def cat(c,kind,label):
    if not label:
        return ""
    label=label.strip()
    row=c.execute("SELECT id FROM categories WHERE kind=? AND label=?",(kind,label)).fetchone()
    if row:
        return row[0]
    ident=uid()
    c.execute("INSERT INTO categories SELECT ?,?,?,COALESCE(MAX(position),0)+1 FROM categories WHERE kind=?",
              (ident,kind,label,kind))
    return ident
