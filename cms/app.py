"""Serve the staff workspace and the approved repository on a single origin."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import re
from urllib.parse import quote,urlsplit
from fastapi import FastAPI,HTTPException,Request
from fastapi.responses import FileResponse,HTMLResponse,JSONResponse,RedirectResponse,Response,StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.middleware.gzip import GZipMiddleware
from . import auth,content,files,maintenance,public
from .legacy import SERVICE_GROUPS,SLOTS
from .migrate import seed
from .store import KINDS,ROLES,ROOT,connect,db,log,password_hash,password_ok

UI=ROOT/"cms/ui"
@asynccontextmanager
async def lifespan(app):
    auth.origin();await run_in_threadpool(seed);yield
app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
class PublicCompression:
    def __init__(self,app):
        self.app=app;self.compressed=GZipMiddleware(app,minimum_size=1500)
    async def __call__(self,scope,receive,send):
        path=scope.get("path","");compress=path in ("/","/index.html") or path.endswith((".json",".css",".js"))
        await (self.compressed if compress else self.app)(scope,receive,send)
app.add_middleware(PublicCompression)
upload_slots=asyncio.Semaphore(2)
login_slots=asyncio.Semaphore(2)

@app.middleware("http")
async def protect(req,call_next):
    origin=auth.origin();path=req.url.path;private=path.startswith(("/admin","/api/"))
    if req.headers.get("host","").lower()!=urlsplit(origin).netloc.lower():return JSONResponse({"detail":"Unknown site address."},400)
    if req.method not in ("GET","HEAD","POST"):return Response(status_code=405)
    if req.method=="POST" and req.headers.get("origin")!=origin:return JSONResponse({"detail":"Open the staff dashboard using its official address."},403)
    res=await call_next(req);res.headers["X-Content-Type-Options"]="nosniff";res.headers["X-Frame-Options"]="SAMEORIGIN"
    res.headers["Referrer-Policy"]="no-referrer" if private else "strict-origin-when-cross-origin"
    res.headers["Permissions-Policy"]="camera=(), geolocation=(), payment=()"
    if origin.startswith("https:"):res.headers["Strict-Transport-Security"]="max-age=31536000"
    if private:res.headers.update({"Cache-Control":"private, no-store","X-Robots-Tag":"noindex, nofollow"})
    if path.startswith(("/admin/files/","/files/")):policy="sandbox; default-src 'none'; frame-ancestors 'self'"
    elif private and not path.startswith(("/admin/read/","/admin/preview/","/admin/page-map/")):
        policy="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'; object-src 'none'"
    else:policy="object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'"
    res.headers["Content-Security-Policy"]=policy
    return res

async def bounded(req,n):
    size=req.headers.get("content-length","")
    if size and (not size.isdecimal() or len(size)>15 or int(size)>n):content.fail("File or form is too large.",413)
    buf=bytearray()
    async for chunk in req.stream():
        if len(buf)+len(chunk)>n:content.fail("File or form is too large.",413)
        buf.extend(chunk)
    return bytes(buf)
async def form(req):
    if req.headers.get("content-type","").split(";")[0]!="application/json":content.fail("A dashboard form is required.",415)
    try:p=json.loads(await bounded(req,70000))
    except (ValueError,UnicodeError,RecursionError):content.fail("The form could not be read.")
    if not isinstance(p,dict):content.fail("The form could not be read.")
    return p
def user(req,write=False,change=False):
    with db(True) as c:return auth.actor(c,req,write,change)
def mutation(req,fn,*args):
    with db(True) as c:return fn(c,auth.actor(c,req,True),*args)
@app.get("/admin/")
def admin(req:Request):
    try:user(req,change=True)
    except HTTPException as e:
        if e.status_code==401:return RedirectResponse("/admin/login",303)
        raise
    return FileResponse(UI/"admin.html")
@app.get("/admin/login")
def loginpage():return FileResponse(UI/"login.html")
@app.get("/admin/assets/{name}")
def asset(name:str):
    if name not in ("admin.css","admin.js","login.js","manage.js"):content.fail("File unavailable.",404)
    return FileResponse(UI/name)
@app.post("/api/login")
async def login(req:Request):
    p=await form(req)
    async with login_slots:
        token,info=await run_in_threadpool(auth.login,req,p.get("username"),p.get("password"))
    r=JSONResponse(info)
    r.set_cookie(auth.cookie_name(),token,httponly=True,secure=auth.origin().startswith("https:"),samesite="strict",max_age=28800,path="/");return r
@app.post("/api/logout")
def logout(req:Request):
    with db(True) as c:
        u=auth.actor(c,req,True,True);c.execute("DELETE FROM sessions WHERE token=?",(auth.hashed(req.cookies[auth.cookie_name()]),));log(c,u["id"],"Signed out")
    r=JSONResponse({"ok":True});r.delete_cookie(auth.cookie_name(),path="/",secure=auth.origin().startswith("https:"),httponly=True,samesite="strict");return r
@app.get("/api/session")
def session(req:Request):
    u=user(req,change=True);return {k:u[k] for k in ("id","name","role","csrf","must_change")}
@app.post("/api/password")
async def password(req:Request):
    p=await form(req)
    def update():
        with db(True) as c:
            u=auth.actor(c,req,True,True);old=p.get("current","");new=p.get("password");auth.password_rule(new)
            if not isinstance(old,str) or len(old)>160 or not password_ok(old,c.execute("SELECT password FROM users WHERE id=?",(u["id"],)).fetchone()[0]):content.fail("The current password is incorrect.",403)
            if old==new:content.fail("Choose a new passphrase.")
            c.execute("UPDATE users SET password=?,must_change=0 WHERE id=?",(password_hash(new),u["id"]));c.execute("DELETE FROM sessions WHERE user=?",(u["id"],));log(c,u["id"],"Changed password",u["id"])
        return {"ok":True}
    return await run_in_threadpool(update)

def activities(c,n):
    return [dict(x) for x in c.execute("""SELECT a.time,a.action,a.subject,a.label,coalesce(u.name,'System') actor FROM audit a
            LEFT JOIN users u ON u.id=a.actor ORDER BY a.id DESC LIMIT ?""",(n,))]
@app.get("/api/workspace")
def workspace(req:Request):
    with db(True) as c:
        auth.actor(c,req)
        rows=[dict(x) for x in c.execute("""SELECT id,kind,rev,deleted,updated,published,json_extract(draft,'$.title') title,
            json_extract(draft,'$.section') section,json_extract(draft,'$.categories') categories,json_extract(draft,'$.image') image,
            json_extract(draft,'$.homepage') homepage,json_extract(draft,'$.homeOrder') homeOrder,live IS NOT NULL is_live,
            (live IS NULL OR live!=draft) has_draft FROM records ORDER BY updated DESC,rowid""")]
        for r in rows:r["categories"]=json.loads(r["categories"] or "[]")
        return {"items":rows,"categories":[dict(x) for x in c.execute("SELECT * FROM categories ORDER BY kind,position,id")],
            "kinds":KINDS,"roles":ROLES,"sections":content.SCOPE,"sectionNames":{**{v[1]:k for k,v in SLOTS.items()},**SERVICE_GROUPS},"parishes":content.PARISHES,"activity":activities(c,12)}
@app.get("/api/activity")
def activity(req:Request):
    with db(True) as c:auth.actor(c,req);return activities(c,1000)
@app.get("/api/records/{rid}")
def record(req:Request,rid:str):
    with db(True) as c:
        auth.actor(c,req);r=content.row_for(c,rid);orig=json.loads(r["original"])
        history=[dict(v) for v in c.execute("""SELECT v.rev,v.time,v.action,coalesce(u.name,'System') actor FROM versions v LEFT JOIN users u ON u.id=v.actor WHERE record=? ORDER BY rev DESC""",(rid,))]
        return {"id":rid,"kind":r["kind"],"revision":r["rev"],"fields":json.loads(r["draft"]),"deleted":bool(r["deleted"]),"live":r["live"] is not None,
            "draft":r["draft"]!=r["live"],"history":history,"fixedField":bool(orig.get("xpath")),"linkedField":orig.get("tag")=="a","homeIntro":bool(orig.get("homeIntro"))}
@app.post("/api/records")
async def create(req:Request):
    p=await form(req);return {"id":await run_in_threadpool(mutation,req,content.create_record,p.get("kind"),p.get("fields"))}
@app.post("/api/records/{rid}/{action}")
async def edit(req:Request,rid:str,action:str):
    p=await form(req);await run_in_threadpool(mutation,req,content.transition,rid,action,p);return {"id":rid}
@app.post("/api/categories")
async def category(req:Request):return {"id":await run_in_threadpool(mutation,req,content.category_action,await form(req))}
@app.get("/api/users")
def users(req:Request):
    with db(True) as c:
        content.require(auth.actor(c,req)["role"],("admin",));return [dict(x) for x in c.execute("SELECT id,username,name,role,active,must_change FROM users ORDER BY name")]
@app.post("/api/users")
async def users_action(req:Request):
    await run_in_threadpool(mutation,req,auth.manage_user,await form(req));return {"ok":True}
@app.get("/api/media")
def media(req:Request):
    with db(True) as c:
        auth.actor(c,req);items=[dict(x,uses=[]) for x in c.execute("SELECT id,name,mime,bytes,created FROM media ORDER BY created DESC,rowid DESC")]
        lookup={m["id"]:m for m in items}
        for r in c.execute("SELECT id,draft,live FROM records"):
            d=json.loads(r["draft"])
            for m in content.keys_of_media(d)|content.keys_of_media(json.loads(r["live"] or "{}")):
                if m in lookup:lookup[m]["uses"].append({"id":r["id"],"title":d["title"]})
        return items
@app.post("/api/media")
async def upload(req:Request,name:str,cover:bool=False):
    u=await run_in_threadpool(user,req,True);content.require(u["role"],("admin","manager","editor"))
    async with upload_slots:
        data=await bounded(req,files.MAX_FILE);ready=await run_in_threadpool(files.prepare,data,name,cover)
        def save(c,u):
            content.require(u["role"],("admin","manager","editor"));return files.store_upload(c,ready,u["id"])
        return await run_in_threadpool(mutation,req,save)
@app.post("/api/media/{mid}/remove")
def remove(req:Request,mid:str):
    with db(True) as c:
        u=auth.actor(c,req,True);content.require(u["role"],("admin","manager"));f=c.execute("SELECT name FROM media WHERE id=?",(mid,)).fetchone()
        if not f:content.fail("File not found.",404)
        if c.execute("SELECT 1 FROM versions WHERE json_extract(value,'$.attachment')=? OR json_extract(value,'$.image')=? LIMIT 1",(mid,mid)).fetchone() or c.execute("SELECT 1 FROM aliases WHERE media=?",(mid,)).fetchone():content.fail("An item, an earlier version or an original link uses this file.",409)
        c.execute("DELETE FROM media WHERE id=?",(mid,));log(c,u["id"],"Removed unused file",mid,f[0]);return {"ok":True}

def deliver(req,mid,private=False):
    with db() as c:
        if not private and not c.execute("SELECT 1 FROM live_assets WHERE media=? LIMIT 1",(mid,)).fetchone():content.fail("File unavailable.",404)
        f=c.execute("SELECT rowid,name,mime,bytes FROM media WHERE id=?",(mid,)).fetchone()
    if not f:content.fail("File unavailable.",404)
    total=f["bytes"];start=0;end=total-1;status=200
    headers={"Accept-Ranges":"bytes","Cache-Control":"no-store","Content-Disposition":("attachment" if req.query_params.get("download")=="1" else "inline")+"; filename*=UTF-8''"+quote(f["name"],safe="")}
    if req.headers.get("range"):
        m=re.fullmatch(r"bytes=(\d{0,16})-(\d{0,16})",req.headers["range"])
        if not m or not any(m.groups()):return Response(status_code=416,headers={"Content-Range":f"bytes */{total}"})
        if m[1]:start=int(m[1]);end=min(int(m[2]),end) if m[2] else end
        else:start=max(0,total-int(m[2]))
        if start>end:return Response(status_code=416,headers={"Content-Range":f"bytes */{total}"})
        status=206;headers["Content-Range"]=f"bytes {start}-{end}/{total}"
    headers["Content-Length"]=str(end-start+1)
    if req.method=="HEAD":return Response(media_type=f["mime"],status_code=status,headers=headers)
    def stream():
        c=connect(streamed=True)
        try:
            with c.blobopen("media","data",f["rowid"],readonly=True) as blob:
                blob.seek(start);left=end-start+1
                while left:
                    data=blob.read(min(left,262144))
                    if not data:break
                    left-=len(data);yield data
        finally:c.close()
    return StreamingResponse(stream(),media_type=f["mime"],status_code=status,headers=headers)
@app.api_route("/files/{mid}",methods=["GET","HEAD"])
def getfile(req:Request,mid:str):return deliver(req,mid)
@app.api_route("/admin/files/{mid}",methods=["GET","HEAD"])
def private_file(req:Request,mid:str):
    user(req);return deliver(req,mid,True)
@app.get("/admin/read/{mid}")
def private_reader(req:Request,mid:str):
    user(req)
    if not re.fullmatch("[a-f0-9]{64}",mid):content.fail("File unavailable.",404)
    raw=public.source("pdf-reader.html").replace("<head>","<head><base href='/'>").replace("const file=q.get('file')||'';","const file='/admin/files/"+mid+"';")
    raw=re.sub(r"const safe=.*?;\n","const safe=true;\n",raw,count=1)
    return HTMLResponse(raw.replace("new URL('./',location.href)","new URL('/',location.href)").replace("workerSrc='./","workerSrc='/"))
@app.get("/admin/page-map/")
def page_map(req:Request):
    user(req)
    return HTMLResponse(public.snapshot(page_map=True)["index.html"])
@app.get("/admin/preview/{rid}/")
def preview(req:Request,rid:str):
    user(req)
    with db() as c:
        if content.row_for(c,rid)["deleted"]:content.fail("Recover this item before previewing.",409)
    return HTMLResponse(public.snapshot(rid)["index.html"])
@app.get("/admin/preview-data/{rid}/{name}")
def preview_data(req:Request,rid:str,name:str):
    user(req)
    if name not in ("research-catalogue.json","repository-content.json","pdf-library.json"):content.fail("Unknown catalogue.",404)
    return public.snapshot(rid)[name]
@app.get("/api/backups")
def backups(req:Request):
    content.require(user(req)["role"],("admin",));return [{"name":p.name,"bytes":p.stat().st_size} for p in sorted(maintenance.backup_dir().glob("repository-*.sqlite3"),reverse=True)]
@app.post("/api/backups")
def backup(req:Request):
    u=user(req,True);content.require(u["role"],("admin",));return {"name":maintenance.backup(u["id"])}
@app.get("/admin/backups/{name}")
def backup_file(req:Request,name:str):
    u=user(req);content.require(u["role"],("admin",))
    path=maintenance.backup_dir()/name
    if not re.fullmatch(r"repository-\d{8}T\d{6}Z-[0-9a-f]{8}\.sqlite3",name) or not path.is_file():content.fail("Backup not found.",404)
    with db(True) as c:log(c,u["id"],"Downloaded backup",name,name)
    return FileResponse(path,filename=name,media_type="application/octet-stream")
@app.get("/r/{rid}")
def stable(rid:str):
    with db() as c:
        if not c.execute("SELECT 1 FROM records WHERE id=?",(rid,)).fetchone():
            aliases=c.execute("SELECT value FROM settings WHERE key='print-field-aliases'").fetchone()
            if aliases:
                rid=json.loads(aliases[0]).get(rid,rid)
        r=content.row_for(c,rid)
        if not r["live"]:content.fail("This item is unavailable.",404)
    target=public.snapshot()["routes"].get(rid)
    if not target:content.fail("This item is unavailable.",404)
    return RedirectResponse(target,307,headers={"Cache-Control":"no-store"})
@app.get("/cms-generation")
def generation():
    with db() as c:return Response(c.execute("SELECT value FROM settings WHERE key='generation'").fetchone()[0],headers={"Cache-Control":"no-store"})
@app.api_route("/{path:path}",methods=["GET","HEAD"])
def site(req:Request,path:str):
    name=path or "index.html"
    if name in ("index.html","research-catalogue.json","repository-content.json","pdf-library.json","shanille-refinements.js"):
        value=public.snapshot()[name];headers={"Cache-Control":"no-cache, must-revalidate"}
        if isinstance(value,dict):return JSONResponse(value,headers=headers)
        return Response(value,media_type="text/html" if name=="index.html" else "text/javascript",headers=headers)
    if name=="cms-public.js":return FileResponse(UI/"public.js",headers={"Cache-Control":"no-cache"})
    if name=="service-worker.js":
        raw=public.source(name).replace("hstu-resource-centre-v20261116-official-share-url-v1","hstu-institutional-cms-v1")
        marker='  const url=new URL(event.request.url);'
        raw=raw.replace(marker,marker+r"""
  if(url.origin!==self.location.origin)return;
  if(!/^\/(?:$|index\.html$|health-snake\.html$|manifest\.webmanifest$|hstu-[\w-]+\.png$|(?:shanille-refinements\.js|cms-public\.js|research-catalogue\.json|repository-content\.json|pdf-library\.json)$|vendor\/|scripts\/clinical-reference-bundle\.js$)/.test(url.pathname))return;
""")
        return Response(raw,media_type="text/javascript",headers={"Cache-Control":"no-cache","Service-Worker-Allowed":"/"})
    if name.startswith(("documents/pdf-library/","media/pdf-previews/","media/repository/")) or re.fullmatch(r"(archive|campaign)-\d+\.webp",name):
        proj=public.snapshot();mid=proj["aliases"].get(name) or proj["previews"].get(name)
        if mid:return deliver(req,mid)
    with db() as c:alias=c.execute("SELECT media FROM aliases WHERE path=?",(name,)).fetchone()
    if alias:return deliver(req,alias[0])
    allowed=name in ("pdf-reader.html","health-snake.html","manifest.webmanifest","scripts/clinical-reference-bundle.js","final-refinements-930.js","download") or re.fullmatch(r"hstu-[\w-]+\.png",name) or name.startswith(("vendor/pdfjs/","media/embedded-assets/","media/repository/"))
    path=(ROOT/name).resolve()
    if not allowed or not path.is_relative_to(ROOT) or any(p.startswith(".") for p in Path(name).parts) or not path.is_file():content.fail("Page or file unavailable.",404)
    return FileResponse(path)
