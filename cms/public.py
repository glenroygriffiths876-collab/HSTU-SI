"""Build the eight approved public views from one committed snapshot."""
from collections import defaultdict
from functools import lru_cache
from html import escape
from pathlib import Path
from threading import Lock
from urllib.parse import quote
import json
from lxml import etree,html
from . import legacy
from .content import VIEWS
from .store import ROOT,db,state_dir

def node(tag,text="",**attrs):
    n=etree.Element(tag,{k:str(v) for k,v in attrs.items() if v is not None});n.text=text
    return n

def empty(n):
    for child in list(n):n.remove(child)
    n.text=None

def media(mid,private=False):
    return ("/admin/files/" if private else "/files/")+mid if mid else ""

def pdf_path(r):
    if not r.get("attachment"):return ""
    return r.get("_filePath") or r["_orig"].get("alias") or "documents/pdf-library/cms-"+r["_id"]+".pdf"

def cover(r,private=False):
    if not private and r.get("_previewPath"):
        return "/"+r["_previewPath"]
    return media(r.get("image"),private)

def preserve_document_paths(c,rows,manifest):
    """Keep audited public PDF identities. A replacement may diverge from a shared original."""
    originals={x["path"]:x["media"] for x in c.execute("SELECT path,media FROM aliases")}
    file_ids=defaultdict(set)
    cover_ids=defaultdict(set)
    for r in rows:
        if not r.get("attachment"):
            continue
        orig=r["_orig"];legacy_row=orig.get("legacy")
        source_url=legacy_row.get("url") if isinstance(legacy_row,dict) else None
        info=orig.get("pdf") or manifest.get(source_url or r.get("url")) or {}
        original_path=orig.get("alias") or info.get("local")
        if original_path:
            r["_filePath"]=original_path
            file_ids[original_path].add(r["attachment"])
        if info.get("preview") and r.get("image"):
            r["_previewPath"]=info["preview"]
            cover_ids[info["preview"]].add(r["image"])
    for r in rows:
        for key,groups,field in (("_filePath",file_ids,"attachment"),("_previewPath",cover_ids,"image")):
            path=r.get(key)
            if path and len(groups[path])>1 and originals.get(path)!=r.get(field):
                del r[key]

def href(r,private=False):
    if r.get("attachment"):
        if private:return "/admin/read/"+r["attachment"]+"?title="+quote(r["title"])
        return "/pdf-reader.html?file="+quote(pdf_path(r),safe="")+"&title="+quote(r["title"])
    return r.get("url") or media(r.get("image"),private) or "/#"+(r.get("section") if r.get("section") in VIEWS else "resources")

def setting(c,key):
    return json.loads(c.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()[0])

def load_rows(c,preview):
    cats={x["id"]:dict(x) for x in c.execute("SELECT * FROM categories ORDER BY kind,position,id")}
    rows=[];hidden=[]
    for x in c.execute("SELECT id,kind,original,live,draft,deleted,EXISTS(SELECT 1 FROM versions v WHERE v.record=records.id AND v.action='Published') published_edit FROM records"):
        orig=json.loads(x["original"]);v=x["draft"] if preview==x["id"] and not x["deleted"] else x["live"]
        if not v:
            if orig.get("xpath"):hidden.append(orig["xpath"])
            continue
        r=json.loads(v);r.update(_orig=orig,_id=x["id"],_kind=x["kind"],_released=bool(x["published_edit"]) or preview==x["id"])
        r["_labels"]=[cats[k]["label"] for k in r.get("categories",[]) if k in cats]
        rows.append(r)
    rows.sort(key=lambda r:(r.get("position",0),r["_id"]))
    return rows,hidden,cats

@lru_cache(maxsize=4)
def source(path):
    return (ROOT/path).read_text()

def resource_card(r,private):
    url=href(r,private)
    n=node("article",**{"class":"hstu-refine-card hstu-parity-card","data-cms-id":r["_id"],"data-cms-section":r.get("section",""),
        "data-cms-category":"|".join(r.get("categories",[])),"data-cms-search":" ".join(r.get(k,"") for k in ("keywords","authors","source","doi"))})
    if r.get("image"):
        a=node("a",href=url,target="_blank",rel="noopener noreferrer",**{"class":"hstu-pdf-preview-930","aria-label":"Open "+r["title"]})
        a.append(node("img",src=cover(r,private),loading="lazy",alt=r.get("alt") or "Cover of "+r["title"]));n.append(a)
    n.append(node("span"," · ".join(filter(None,[r.get("year",""),*r["_labels"]])),**{"class":"badge"}));n.append(node("h3",r["title"]))
    if r.get("description"):n.append(node("p",r["description"]))
    n.append(node("a",r["_orig"].get("label") or "Open resource →",href=url,target="_blank",rel="noopener noreferrer"))
    if not r["_orig"]:
        if r.get("attachment") or r.get("image"):
            n.append(node("a","Download",href=media(r.get("attachment") or r["image"],private)+"?download=1",download=""))
        n.append(node("button","Share",type="button",**{"class":"chip","data-cms-share":r["_id"]}))
    return n

def build(c,preview="",page_map=False):
    private=bool(preview) or page_map;rows,hidden,cats=load_rows(c,preview)
    kinds=defaultdict(list)
    for r in rows:kinds[r["_kind"]].append(r)
    themes=[v["label"] for v in cats.values() if v["kind"]=="research"]
    doc=html.fromstring(source("index.html"));scripts=doc.xpath("//script");byid=doc.get_element_by_id
    def script(marker):return next(n for n in scripts if marker in (n.text or ""))
    def classnodes(cls):return doc.xpath('//*['+legacy.classpath(cls)+']')
    field_nodes={xp:doc.xpath(xp) for xp in hidden+[r["_orig"]["xpath"] for r in kinds["page"] if r["_orig"].get("xpath")]}
    for xp in hidden:
        for n in field_nodes[xp]:n.getparent().remove(n)
    for r in kinds["page"]:
        orig=r["_orig"]
        for n in field_nodes.get(orig.get("xpath"),[]):
            if page_map:n.set("data-cms-field",r["_id"])
            if r["title"]!=orig["initial"]:empty(n);n.text=r["title"]
            if n.tag=="a" and r.get("url")!=orig.get("initialUrl"):n.set("href",r.get("url") or "#")
    repo=setting(c,"legacy-repository");catalogue=setting(c,"legacy-research");original_pdf=setting(c,"legacy-pdf")
    preserve_document_paths(c,rows,original_pdf)
    for k in ("capacityBuilding","dataAudit","operationalResearch"):repo[k]=[]
    for k in ("reports","resources"):repo[k]={part:[] for part in repo[k]}
    repo["managedSources"]=[];pdfmap={};aliases={};previews={}
    views={v[1]:v[2] for v in legacy.SLOTS.values()}
    research=[]
    for r in rows:
        url=r.get("url","");orig=r["_orig"];slot=r.get("section","");kind=r["_kind"];pic=cover(r,private)
        info=orig.get("pdf") or original_pdf.get(url) or {}
        if r.get("attachment"):
            alias=pdf_path(r);aliases[alias]=r["attachment"]
            aliases["documents/pdf-library/cms-"+r["_id"]+".pdf"]=r["attachment"]
            if r.get("_previewPath"):previews[r["_previewPath"]]=r["image"]
            if pic:previews["media/pdf-previews/"+Path(alias).stem+".webp"]=r["image"]
        if kind=="photo" and orig.get("path") and r.get("image"):
            aliases[orig["path"]]=r["image"]
            aliases[Path(orig["path"]).name]=orig.get("rootImage",r["image"]) if r["image"]==orig.get("imageId") else r["image"]
        if info or r.get("attachment"):
            key=url or pdf_path(r)
            if key and (key not in pdfmap or pdf_path(r)==info.get("local")):
                pdfmap[key]={**info,"source":key,"local":pdf_path(r),"preview":pic}
        if kind=="research":
            old=orig.get("legacy",{})
            research.append({**old,**{k:r.get(k,"") for k in ("title","authors","year","description","citation","doi","source","keywords","geography")},
                "id":r["_id"],"url":href(r,private),"coverImage":pic,"categories":r["_labels"],"category":next(iter(r["_labels"]),""),
                "objectiveNumbers":[themes.index(n)+1 for n in r["_labels"] if n in themes],
                "levels":old.get("levels",[]) if r.get("geography")==old.get("geography") else [r.get("geography","")]})
        view=views.get(slot,{"manual":"capacity","research":"research","photo":"gallery","service":"services","publication":"reports"}.get(kind,"resources"))
        if kind in ("gia","page","home"):view=slot
        if kind not in ("page","home") or not orig.get("xpath"):
            repo["managedSources"].append({"title":r["title"],"url":href(r,private),"group":view,"view":view,
                "description":r.get("description",""),"keywords":r.get("keywords",""),"authors":r.get("authors",""),"category":" · ".join(r["_labels"])})
        path=slot if slot.startswith(("reports.","resources.")) or slot in ("capacityBuilding","operationalResearch") else orig.get("jsonPath")
        if slot in ("dataAudit","dataGuides"):path="dataAudit"
        if path:
            target=repo;parts=path.split(".")
            for part in parts[:-1]:target=target.setdefault(part,{})
            target.setdefault(parts[-1],[]).append({**orig.get("legacy",{}),"title":r["title"],"url":url or href(r,private),"group":next(iter(r["_labels"]),view),
                "year":r.get("year",""),"authors":r.get("authors",""),"description":r.get("description","")})
    catalogue.update(records=research,recordCount=len(research),categoryAssignments=sum(len(r["categories"]) for r in research))
    main=script("const MANUALS=");manuals=[];local={};fallback={}
    for r in kinds["manual"]:
        old=r["_orig"].get("legacy",{})
        manuals.append({**old,"id":r["_id"],"title":r["title"],"subtitle":r.get("edition",""),"category":next(iter(r["_labels"]),"General"),
            "year":r.get("year",""),"note":r.get("description",""),"source":r.get("source",""),"status":" ".join([old.get("status",""),r.get("keywords","")]),
            "coverImage":cover(r,private),"url":r.get("url",""),"featured":r.get("featured",False),
            "accent":old.get("accent","#22634f"),"cover":old.get("cover","#f6faf7"),"cmsHref":href(r,private)})
        if r.get("attachment"):local[r["_id"]]=pdf_path(r)
        fallback[r["_id"]]=r.get("url","")
    filters=legacy.literal(main.text,"MANUAL_FILTERS");covered={n for f in filters for n in f.get("cats") or []}
    for v in cats.values():
        if v["kind"]=="manual" and v["label"] not in covered:filters.append({"key":v["id"],"label":escape(v["label"]),"cats":[v["label"]]})
    values={"MANUALS":manuals,"MANUAL_FILTERS":filters,"HSTU_LOCAL_MANUALS":local,"MANUAL_FALLBACKS":fallback}
    for group in legacy.SERVICE_GROUPS:
        values[group]=[[r.get("parish",""),r["title"],r.get("address",""),r.get("description","")] for r in kinds["service"] if r["section"]==group]
    values["TRAINING"]=[{**{"level":"jamaica","tone":"jasdis","logo":"HSTU","cost":"","costClass":"free","certClass":"cert","format":"Resource","meta":"","status":"","certificate":""},
        **r["_orig"].get("legacy",{}),"title":r["title"],"desc":r.get("description",""),"brand":r.get("source",""),"topics":r.get("keywords",""),
        "search":" ".join([r["title"],r.get("description",""),r.get("keywords","")]),"url":href(r,private)} for r in kinds["resource"] if r["section"]=="learning"]
    main.text=legacy.replace_literals(main.text,values).replace("if(!m)return '#';","if(!m)return '#'; if(m.cmsHref)return m.cmsHref;")
    empty(byid("locationList"))
    gallery=script("const HSTU_GALLERY=");photos=[r for r in kinds["photo"] if r.get("gallery")]
    labels=list(dict.fromkeys(["All",*[x["label"] for x in cats.values() if x["kind"]=="photo"]]))
    approved_gallery=legacy.literal(source("final-refinements-930.js"),"CAMPAIGN_CATEGORY")
    gs=[]
    for r in photos:
        labels_for_photo=r["_labels"] or ["Unclassified"]
        old_path=r["_orig"].get("path")
        effective_labels=labels_for_photo
        if old_path and not r["_released"] and Path(old_path).name not in approved_gallery:
            effective_labels=["Unclassified"]
        gs.append({"id":r["_id"],"title":r["title"],"alt":r.get("alt") or r["title"],
                   "caption":r.get("description",""),"category":labels_for_photo[0],"filters":effective_labels,
                   "album":r.get("album",""),"date":r.get("date","")})
    lookup={r["_id"]:media(r.get("image"),private) for r in photos}
    g=gallery.text;a=g.index("const HSTU_GALLERY=");b=g.index(" const thumb=",a)
    g=g[:a]+"const HSTU_GALLERY="+legacy.js(gs)+";const LOCAL_GALLERY_MEDIA="+legacy.js(lookup)+";\n"+g[b:]
    g=g.replace('data-gallery-index="\u0024{i}"','data-gallery-category="\u0024{esc(x.filters[0])}" data-gallery-filters="\u0024{esc(JSON.stringify(x.filters))}" data-album="\u0024{esc(x.album)}" data-gallery-index="\u0024{i}"').replace('alt="\u0024{esc(x.title)}"','alt="\u0024{esc(x.alt||x.title)}"').replace("lbImage.alt=x.title","lbImage.alt=x.alt||x.title").replace("x.category+' · HST Health Living'","[x.category,x.album,x.date,'HST Health Living'].filter(Boolean).join(' · ')")
    g=g.replace("lbTitle.textContent=x.title;", "lbTitle.textContent=x.title;const cap=lbTitle.parentElement.querySelector('[data-caption]')||document.createElement('span');cap.dataset.caption='';cap.textContent=x.caption||'';cap.hidden=!x.caption;lbTitle.after(cap);")
    a=g.index(" if(filters){");b=g.index(" function open(",a);gallery.text=g[:a]+g[b:]
    tracks=classnodes("hstu-collage-track");used=sorted((r for r in kinds["photo"] if r.get("homepage")),key=lambda r:(r.get("homeOrder",0),r["_id"]))
    order={img.get("src"):i*len(tracks)+col for col,t in enumerate(tracks) for i,img in enumerate(t.xpath(".//img")[:len(t)//2])}
    per={r["_orig"].get("path"):r for r in used}
    if set(per)==set(order) and all(order.get(r["_orig"].get("path"))==r.get("homeOrder") for r in used):
        for t in tracks:
            for img in t.xpath(".//img"):
                r=per[img.get("src")];img.set("src",media(r["image"],private));img.set("alt",r.get("alt") or r["title"]);img.set("title",r.get("description") or r["title"])
    else:
        for col,t in enumerate(tracks):
            empty(t)
            for r in (used[col::len(tracks)] or used[:1])*2:
                fig=node("figure",**{"class":"hstu-collage-tile"});fig.append(node("img",src=media(r.get("image"),private),alt=r.get("alt") or r["title"],title=r.get("description") or r["title"],loading="eager" if col==0 else "lazy"));t.append(fig)
    sections={n.findtext("h2"):n for n in classnodes("hstu-parity-group")}
    for heading,(_,slot,_) in legacy.SLOTS.items():
        sec=sections[heading]
        for d in sec.xpath("./details"):sec.remove(d)
        grid=sec.xpath('./div['+legacy.classpath("hstu-refine-grid")+']')[0];empty(grid)
        for r in rows:
            if r.get("section")==slot or (slot=="resources.presentationsPosters" and r.get("section") in ("presentations","print") and (not r["_orig"].get("legacyHidden") or r["_released"])):
                grid.append(resource_card(r,private))
    # Existing print links and the poster manager share one published record.
    for panel in classnodes("hstu-pdf-posters"):
        for link in panel.xpath("./a"):
            panel.remove(link)
        for r in kinds["poster"]:
            if r["section"]=="print":
                panel.append(node("a",r["title"],href=href(r,private),target="_blank",rel="noopener noreferrer"))
    for r in kinds["resource"]:
        if r["section"]=="additional":sections["Official HSTU Collections"].xpath("./div")[0].append(resource_card(r,private))
    refgrid=classnodes("external-ref-grid")[0];empty(refgrid)
    for r in kinds["resource"]:
        if r["section"]!="references":continue
        a=node("a",href=href(r,private),target="_blank",rel="noopener noreferrer",**{"class":"external-ref"})
        if r.get("image"):a.append(node("img",src=cover(r,private),alt="Cover of "+r["title"],loading="lazy",**{"class":"hstu-pdf-preview-image-930"}))
        for tag,t in [("small",next(iter(r["_labels"]),"")),("b",r["title"]),("span",r.get("description","")),("em","Open PDF →")]:a.append(node(tag,t))
        refgrid.append(a)
    for r in kinds["page"]+kinds["home"]:
        if r["_orig"].get("xpath") or r["_orig"].get("homeIntro"):continue
        block=node("section",**{"class":"wrap hstu-parity-group","data-cms-id":r["_id"]});block.append(node("h2",r["title"]))
        for p in r.get("description","").split("\n\n"):
            if p:block.append(node("p",p))
        if r.get("image"):block.append(node("img",src=media(r["image"],private),alt=r.get("alt") or r["title"],loading="lazy",style="max-width:100%;height:auto"))
        if r.get("list"):
            ul=node("ul")
            for line in r["list"].splitlines():ul.append(node("li",line))
            block.append(ul)
        if r.get("url"):block.append(node("a",r.get("button") or "Open resource",href=r["url"],**{"class":"btn green"}))
        byid("view-"+r["section"]).append(block)
    intro=next((r for r in kinds["home"] if r["_orig"].get("homeIntro")),None)
    paras=intro.get("description","").split("\n\n") if intro else []
    refine=script("const THEMES=");rt=legacy.replace_literals(refine.text,{"THEMES":[[i+1,n] for i,n in enumerate(themes)]})
    rt=rt.replace("heading.textContent='About the Research Data Repository';","heading.textContent="+legacy.js(intro["title"] if intro else "")+";")
    a=rt.index(" copy.innerHTML=");b=rt.index(" [...copyHost.querySelectorAll('p')]",a)
    rt=rt[:a]+" copy.innerHTML="+legacy.js("".join("<p>"+escape(p)+"</p>" for p in paras if p))+";\n"+rt[b:]
    rt=rt.replace("15 Thematic Research Areas",str(len(themes))+" Thematic Research Areas").replace("15 areas",str(len(themes))+" areas").replace("['All','HIV','STI','TB','PrEP']",legacy.js(labels))
    a=rt.index(" const known=CAMPAIGN_CATEGORY[file];");b=rt.index("\n}",a);rt=rt[:a]+" return card.dataset.galleryCategory||'Unclassified';"+rt[b:]
    rt=rt.replace("if(/poster/i.test(tidy(card.textContent)))","if(card.dataset.cmsSection ? card.dataset.cmsSection!=='presentations' : /poster/i.test(tidy(card.textContent)))")
    # The baseline installs a second copy of the phone menu after 450 ms. Keep an already-open menu and its focused child.
    rt=rt.replace("rebuildQuickAccess(); fixPrimaryNav(); splitResources();","rebuildQuickAccess(); if(!document.getElementById('hstuMobileMenu930')?.classList.contains('open'))fixPrimaryNav(); splitResources();")
    rt=rt.replace("setMobileMenuOpen(false);},450);","},450);")
    rt=rt.replace("category.toLowerCase()===galleryCategory.toLowerCase()", "JSON.parse(card.dataset.galleryFilters||'[]').some(label=>label.toLowerCase()===galleryCategory.toLowerCase())")
    rt=rt.replace("const show=catok&&qok;","const show=catok&&qok&&(!window.hstuManagedAlbum||card.dataset.album===window.hstuManagedAlbum);")
    refine.text=rt;early=script("const areas=");early.text=legacy.replace_literals(early.text,{"areas":themes}).replace("/poster/i.test(text(c))?posts:pres","(c.dataset.cmsSection ? c.dataset.cmsSection!=='presentations' : /poster/i.test(text(c)))?posts:pres")
    gia=script("async function buildIndex()");gia.text=gia.text.replace("flattenRepository(repository,map);","for(const x of repository.managedSources||[])add({...x,href:x.url,section:VIEW_NAMES[x.view]||x.view},map); delete repository.managedSources; flattenRepository(repository,map);")
    repo["about"]["paragraphs"]=paras;repo["about"]["researchAreas"]=themes
    ref=legacy.replace_literals(source("shanille-refinements.js"),{"DATA":[],"OBJECTIVES":themes})
    ref=ref.replace("n<=15","n<=OBJECTIVES.length").replace("if(recovered.length){","{").replace("'All 15 Strategic Objectives'","'All '+OBJECTIVES.length+' Strategic Objectives'").replace("r.citation,r.category,r.year","r.citation,r.description,r.keywords,r.doi,r.source,r.category,r.year")
    generation=c.execute("SELECT value FROM settings WHERE key='generation'").fetchone()[0];doc.set("data-cms-generation",generation)
    body=doc.xpath("//body")[0];body.append(node("script",legacy.js({"categories":list(cats.values()),"preview":private,"map":page_map,"focus":next(({"id":r["_id"],"kind":r["_kind"],"title":r["title"],"section":r.get("section","")} for r in rows if r["_id"]==preview),None)}),id="cms-options",type="application/json"));body.append(node("script",src="/cms-public.js",defer="defer"))
    if private:
        doc.xpath("//head")[0].insert(0,node("base",href="/"))
        for s in doc.xpath("//script[@src='shanille-refinements.js']"):s.attrib.pop("src");s.text=ref
        for s in doc.xpath("//script[not(@src) and not(@type='application/json')]"):
            value=s.text or ""
            for fn in (("research-catalogue.json","repository-content.json","pdf-library.json") if preview else ()):value=value.replace("fetch('"+fn,"fetch('/admin/preview-data/"+preview+"/"+fn)
            s.text=value.replace('navigator.serviceWorker.register("./service-worker.js")','Promise.resolve()')
    return {"index.html":html.tostring(doc,encoding="utf-8",method="html",doctype="<!DOCTYPE html>"),"research-catalogue.json":catalogue,
            "repository-content.json":repo,"pdf-library.json":{"by_url":pdfmap,"stats":{"pdf_urls_discovered":len(pdfmap),"localized":sum(bool(x.get("local")) for x in pdfmap.values())}},
            "shanille-refinements.js":ref,"aliases":aliases,"previews":previews,"routes":{r["_id"]:href(r,private) for r in rows}}

_cache={};_lock=Lock()
def snapshot(preview="",page_map=False):
    with db() as c:
        if preview or page_map:return build(c,preview,page_map)
        key=(str(state_dir()),c.execute("SELECT value FROM settings WHERE key='generation'").fetchone()[0])
        with _lock:
            if key not in _cache:
                value=build(c);_cache.clear();_cache[key]=value
            return _cache[key]
