"""Validate structured edits and apply draft/public transitions atomically."""
import json
import re
from urllib.parse import urlsplit
from fastapi import HTTPException
from .legacy import SERVICE_GROUPS, SLOTS
from .store import KINDS, ROLES, cat, changed, dump, expose, keys_of_media, log, now, uid, version

def fail(message,status=400):
    raise HTTPException(status,message)

def text(value,limit=500,required=False):
    if not isinstance(value,str) or len(value)>limit or any(ord(ch)<32 and ch not in "\t\n\r" for ch in value):
        fail("This field contains unsupported text or exceeds its length limit.")
    if "<" in value:
        fail("Enter plain text without HTML tags.")
    if required and not value.strip():
        fail("Enter a value for each required field.")
    return value.strip()

def web_url(value):
    if not value:
        return ""
    if any(ch.isspace() or ch in "\\<>\"'\x00" for ch in value):
        fail("Enter a full web address.")
    url=urlsplit(value)
    if url.scheme not in ("https","http") or not url.hostname or url.username or url.password:
        fail("Links must start with https:// or http:// and contain a website address.")
    return value

VIEWS=["home","research","reports","capacity","resources","gallery","services","data-audit"]
FIELDS={"title":1100,"description":16000,"authors":2000,"year":32,"edition":450,"date":32,"keywords":2000,
        "source":1100,"doi":350,"url":2500,"alt":900,"parish":80,"address":1300,"section":100,
        "citation":4000,"geography":200,"button":120,"list":6000,"album":200}
SCOPE={"publication":[v[1] for v in SLOTS.values() if v[0]=="publication"],
       "poster":["resources.presentationsPosters","presentations","print"],
       "service":list(SERVICE_GROUPS),"resource":[v[1] for v in SLOTS.values() if v[0]=="resource"]+["learning","references","additional","library"],
       "page":VIEWS,"home":["home"],"gia":VIEWS}
DEFAULTS={"publication":"reports.national","poster":"resources.presentationsPosters","page":"resources","home":"home",
          "resource":"additional","service":"TREATMENT_SITES","gia":"resources"}
PARISHES=["Kingston & St. Andrew","St. Thomas","Portland","St. Mary","St. Ann","Trelawny","St. James","Hanover",
          "Westmoreland","St. Elizabeth","Manchester","Clarendon","St. Catherine"]
def validate(c,kind,patch,old,original,publication=False):
    if kind not in KINDS or not isinstance(patch,dict):
        fail("Choose a supported content type.")
    data=dict(old)
    for key,value in patch.items():
        if key in FIELDS:
            data[key]=text(value,FIELDS[key],key=="title")
        elif key in ("position","homeOrder"):
            if type(value)!=int or not 0<=value<=10000000:
                fail("Position must be a whole number from 0 to 10,000,000.")
            data[key]=value
        elif key in ("gallery","homepage","featured"):
            if type(value)!=bool:
                fail("Choose yes or no.")
            data[key]=value
        elif key in ("attachment","image"):
            if not isinstance(value,str):
                fail("Choose a file from the media library.")
            if value:
                row=c.execute("SELECT mime FROM media WHERE id=?",(value,)).fetchone()
                if not row or (key=="image" and not row[0].startswith("image/")) or (key=="attachment" and row[0]!="application/pdf"):
                    fail("Choose the correct file type from the media library.")
            data[key]=value
        elif key=="categories":
            if not isinstance(value,list) or len(value)>40 or any(not isinstance(x,str) for x in value):
                fail("Choose valid categories.")
            for ident in value:
                if not c.execute("SELECT 1 FROM categories WHERE id=? AND kind=?",(ident,kind)).fetchone():
                    fail("This category is no longer available. Choose another.")
            data[key]=list(dict.fromkeys(value))
        else:
            fail("This field is managed by the application.")
    text(data.get("title",""),1100,True)
    if data.get("url") and (data.get("url")!=old.get("url") or not original):
        web_url(data["url"])
    section=data.setdefault("section",DEFAULTS.get(kind,""))
    if kind in SCOPE and section not in SCOPE[kind]:
        fail("Select a destination on the public website.")
    if (original.get("xpath") or original.get("homeIntro")) and section!=old.get("section",section):
        fail("This field belongs to its existing page.")
    if kind=="service" and data.get("parish") and data["parish"] not in PARISHES and data["parish"]!=old.get("parish"):
        fail("Choose a parish from the directory.")
    if publication:
        if kind in ("manual","publication","poster") and not data.get("categories"):
            fail("Choose a category before publishing.")
        if kind in {"manual","publication"} and not (data.get("attachment") or (original and data.get("url"))):
            fail("Add a PDF before publishing.")
        if kind=="research" and not ((data.get("url") or data.get("attachment")) and data.get("categories")):
            fail("Research needs a source link or PDF and at least one research theme.")
        if kind=="poster" and not (data.get("attachment") or data.get("image") or data.get("url")):
            fail("Add an image, PDF or source link for this material.")
        if kind=="photo" and not (data.get("image") and data.get("alt") and (data.get("homepage") or data.get("gallery"))):
            fail("Choose an image, describe it for screen readers and select where it should appear.")
        if kind=="service" and not (data.get("parish") and data.get("address")):
            fail("A service needs a parish and an address.")
        if kind in ("resource","gia") and not (data.get("url") or data.get("attachment") or data.get("description")):
            fail("Add a description, document or web link before publishing.")
    return data

def require(role,allowed):
    if role not in allowed:
        fail("Your account does not have permission for that action.",403)

def row_for(c,rid):
    row=c.execute("SELECT * FROM records WHERE id=?",(rid,)).fetchone()
    if not row:
        fail("This item could not be found.",404)
    return row

def create_record(c,actor,kind,fields):
    require(actor["role"],("admin","manager","editor"))
    if kind not in KINDS:
        fail("Choose a content type.")
    defaults={"categories":[],"attachment":"","image":"","url":"","keywords":"","source":"","description":"",
              "section":DEFAULTS.get(kind,""),"position":1000,"homeOrder":1000,"gallery":kind=="photo","homepage":False}
    data=validate(c,kind,fields,defaults,{})
    rid=uid()
    c.execute("INSERT INTO records(id,kind,original,draft,updated) VALUES(?,?,'{}',?,?)",(rid,kind,dump(data),now()))
    version(c,rid,1,data,"Created draft",actor["id"])
    return rid

def transition(c,actor,rid,action,payload):
    row=row_for(c,rid)
    editors=("admin","manager","editor")
    require(actor["role"],editors if action in ("save","version") else ("admin","manager"))
    if payload.get("revision")!=row["rev"]:
        fail("Another member of staff changed this item. Reopen it to see the latest version.",409)
    if bool(row["deleted"])!=(action=="recover"):
        fail("This action is unavailable for an item in its current state.",409)
    data=json.loads(row["draft"]); orig=json.loads(row["original"]);live=row["live"]
    deleted=row["deleted"]; pub=row["published"]
    if action=="save":
        data=validate(c,row["kind"],payload.get("fields",{}),data,orig)
        label="Saved draft"
    elif action=="publish":
        data=validate(c,row["kind"],{},data,orig,True)
        if row["kind"]=="research" and data.get("url"):
            duplicate=c.execute("""SELECT id FROM records WHERE kind='research' AND id<>? AND live IS NOT NULL
                AND rtrim(json_extract(live,'$.url'),'/')=rtrim(?,'/')""",(rid,data["url"])).fetchone()
            if duplicate:
                fail("A published research record already uses that source link.",409)
        live=dump(data);pub=now();label="Published";expose(c,rid,data)
    elif action in ("unpublish","delete"):
        live=None;pub=None;deleted=int(action=="delete");label="Moved to recycle bin" if deleted else "Unpublished"
        expose(c,rid,None)
    elif action=="recover":
        deleted=0;label="Recovered as draft"
    elif action=="version":
        previous=c.execute("SELECT value FROM versions WHERE record=? AND rev=?",(rid,payload.get("version"))).fetchone()
        if not previous:
            fail("This version could not be found.",404)
        data=json.loads(previous[0]);label="Restored version as draft"
    else:
        fail("Unknown action.",404)
    rev=row["rev"]+1
    c.execute("UPDATE records SET draft=?,live=?,deleted=?,rev=?,updated=?,published=? WHERE id=?",
              (dump(data),live,deleted,rev,now(),pub,rid))
    version(c,rid,rev,data,label,actor["id"])

def category_action(c,actor,p):
    require(actor["role"],("admin","manager"))
    action=p.get("action")
    if action=="create":
        kind=p.get("kind");label=text(p.get("label"),100,True)
        if kind not in KINDS:
            fail("Choose the content collection.")
        if c.execute("SELECT 1 FROM categories WHERE kind=? AND label=?",(kind,label)).fetchone():
            fail("That category already exists.",409)
        ident=cat(c,kind,label)
    else:
        ident=p.get("id")
        row=c.execute("SELECT kind,label FROM categories WHERE id=?",(ident,)).fetchone()
        if not row:
            fail("Category not found.",404)
        label=row["label"]
        if action=="rename":
            label=text(p.get("label"),100,True)
            if c.execute("SELECT 1 FROM categories WHERE kind=? AND label=? AND id<>?",(row["kind"],label,ident)).fetchone():
                fail("That name is already used.",409)
            c.execute("UPDATE categories SET label=? WHERE id=?",(label,ident))
        elif action=="delete":
            # Keep relationships valid in published content, drafts, recycle bin and restorable historical versions.
            used=c.execute("""SELECT 1 FROM versions v,json_each(v.value,'$.categories') j WHERE j.value=? LIMIT 1""",(ident,)).fetchone()
            if used:
                fail("An item or a recoverable version uses this category. You can rename it.",409)
            c.execute("DELETE FROM categories WHERE id=?",(ident,))
        else:
            fail("Unknown category action.")
    changed(c);log(c,actor["id"],"Category "+action,ident,label)
    return ident
