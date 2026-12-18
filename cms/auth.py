import hashlib
import os
import re
import secrets
from urllib.parse import urlsplit
from fastapi import Request
from .content import fail, require, text
from .store import ROLES, db, log, now, password_hash, password_ok, uid

def origin():
    value=os.environ.get("HSTU_ORIGIN","http://127.0.0.1:8080").rstrip("/")
    u=urlsplit(value)
    if u.scheme not in ("https","http") or not u.netloc or u.username or u.password or u.query or u.fragment or u.path:
        raise RuntimeError("HSTU_ORIGIN must be a single origin.")
    if u.scheme!="https" and u.hostname not in ("localhost","127.0.0.1","::1"):
        raise RuntimeError("A non-loopback origin requires HTTPS.")
    return value

def cookie_name():
    return "__Host-hstu-session" if origin().startswith("https:") else "hstu-local-session"

def username_rule(v):
    if not isinstance(v,str) or not re.fullmatch(r"[a-zA-Z0-9._@+-]{3,120}",v):
        fail("Use a username of 3–120 letters, numbers, dots, hyphens or an institutional email.")
    return v.lower()

def password_rule(p):
    if not isinstance(p,str) or not 14<=len(p)<=160:
        fail("Use a passphrase of 14–160 characters.")

def hashed(value):
    return hashlib.sha256(value.encode()).hexdigest()

def actor(c,request,mutate=False,allow_change=False):
    token=request.cookies.get(cookie_name(),"")
    if not 32<=len(token)<=128:
        fail("Please sign in to continue.",401)
    row=c.execute("""SELECT u.id,u.name,u.username,u.role,u.must_change,s.csrf,s.seen FROM sessions s
                     JOIN users u ON u.id=s.user WHERE s.token=? AND u.active=1 AND s.expires>? AND s.seen>?""",
                  (hashed(token),now(),now()-1800)).fetchone()
    if not row:
        fail("Your session has ended. Please sign in again.",401)
    if row["must_change"] and not allow_change:
        fail("Choose your own password to continue.",428)
    if mutate and not secrets.compare_digest(row["csrf"],request.headers.get("x-csrf-token","")):
        fail("Reopen the dashboard and try again.",403)
    if mutate or now()-row["seen"]>60:
        c.execute("UPDATE sessions SET seen=? WHERE token=?",(now(),hashed(token)))
    return dict(row)

def limit_login(c,keys):
    t=now()
    c.execute("DELETE FROM limits WHERE start<?",(t-1200,))
    c.execute("DELETE FROM sessions WHERE expires<? OR seen<?",(t,t-1800))
    for k,maximum in keys:
        row=c.execute("SELECT hits,start FROM limits WHERE key=?",(k,)).fetchone()
        if row and row[0]>=maximum:
            fail("Too many sign-in attempts. Try again in 20 minutes.",429)
    for k,_ in keys:
        c.execute("INSERT INTO limits VALUES(?,?,1) ON CONFLICT(key) DO UPDATE SET hits=hits+1",(k,t))

# One random, process-local hash evens out unknown usernames without shipping a credential.
_dummy=None
def login(request,username,password):
    global _dummy
    username=username_rule(username)
    if not isinstance(password,str) or len(password)>160:
        fail("The username or password is incorrect.",401)
    remote=request.client.host if request.client else "local"
    keys=[("account:"+hashed(username),8),("network:"+hashed(remote),60)]
    with db(True) as c:
        limit_login(c,keys)
        row=c.execute("SELECT * FROM users WHERE active=1 AND username=?",(username,)).fetchone()
    if _dummy is None:
        _dummy=password_hash(secrets.token_urlsafe(36))
    good=password_ok(password,row["password"] if row else _dummy)
    if not row or not good:
        with db(True) as c:
            log(c,None,"Failed sign-in","",username)
        fail("The username or password is incorrect.",401)
    token=secrets.token_urlsafe(42);csrf=secrets.token_urlsafe(32)
    with db(True) as c:
        current=c.execute("SELECT * FROM users WHERE id=? AND active=1 AND password=?",(row["id"],row["password"])).fetchone()
        if not current:
            fail("The account changed. Please sign in again.",401)
        c.execute("DELETE FROM limits WHERE key=?",(keys[0][0],))
        c.execute("INSERT INTO sessions VALUES(?,?,?,?,?)",(hashed(token),row["id"],csrf,now()+8*3600,now()))
        log(c,row["id"],"Signed in",row["id"],row["name"])
    return token,{"name":current["name"],"role":current["role"],"csrf":csrf,"must_change":bool(current["must_change"])}

def manage_user(c,user,p):
    require(user["role"],("admin",))
    action=p.get("action")
    if action=="create":
        username=username_rule(p.get("username"));name=text(p.get("name"),150,True)
        role=p.get("role");password=p.get("password");password_rule(password)
        if role not in ROLES:
            fail("Choose a role.")
        if c.execute("SELECT 1 FROM users WHERE username=?",(username,)).fetchone():
            fail("That username is already in use.",409)
        ident=uid()
        c.execute("INSERT INTO users VALUES(?,?,?,?,?,1,1)",(ident,username,name,role,password_hash(password)))
    else:
        ident=p.get("id")
        row=c.execute("SELECT * FROM users WHERE id=?",(ident,)).fetchone()
        if not row:
            fail("Account not found.",404)
        name=row["name"]
        if action in ("deactivate","role") and ident==user["id"]:
            fail("Use another administrator account to change your own access.",409)
        if action in ("deactivate","role") and row["role"]=="admin" and row["active"] and c.execute("SELECT count(*) FROM users WHERE active AND role='admin'").fetchone()[0]<=1:
            fail("Keep at least one active system administrator.",409)
        if action=="reset":
            password_rule(p.get("password"))
            c.execute("UPDATE users SET password=?,must_change=1 WHERE id=?",(password_hash(p["password"]),ident))
        elif action in ("deactivate","activate"):
            c.execute("UPDATE users SET active=? WHERE id=?",(action=="activate",ident))
        elif action=="role" and p.get("role") in ROLES:
            c.execute("UPDATE users SET role=? WHERE id=?",(p["role"],ident))
        else:
            fail("Choose an account action.")
        c.execute("DELETE FROM sessions WHERE user=?",(ident,))
    log(c,user["id"],"Account "+action,ident,name)
