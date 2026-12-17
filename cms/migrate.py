"""One transactional, repeatable import of the approved, tracked release."""
from collections import Counter, defaultdict
import hashlib
import json
import mimetypes
from pathlib import Path
from urllib.parse import urlsplit
from lxml import html
from . import legacy
from .store import ROOT, add_media, cat, db, dump, expose, initialize, now

def reconcile_print_fields(c, report):
    """A print link is one editorial resource even when both import routes encounter it."""
    if "printFieldAliases" in report:
        return report
    duplicates=c.execute("""SELECT page.id field,poster.id poster,page.rev,page.original
        FROM records page JOIN records poster
          ON poster.origin='print/' || json_extract(page.original,'$.initialUrl')
        WHERE page.kind='page' AND poster.kind='poster' AND json_extract(poster.original,'$.legacyHidden')=1""").fetchall()
    aliases={};preserved=[]
    for field,poster,revision,original in duplicates:
        aliases[field]=poster
        if revision!=1 or c.execute("SELECT 1 FROM versions WHERE record=? AND action!='Imported'",(field,)).fetchone():
            preserved.append(field)
            continue
        c.execute("DELETE FROM live_assets WHERE record=?",(field,))
        c.execute("DELETE FROM versions WHERE record=?",(field,))
        c.execute("DELETE FROM records WHERE id=?",(field,))
        report["uniqueRecords"]-=1
        for tally in ("expected","inserted"):
            report[tally]["page"]-=1
        url=json.loads(original)["initialUrl"]
        ids=[key for key in report["sharedSourceUrls"].get(url,[]) if key!=field]
        if len(ids)<2:
            report["sharedSourceUrls"].pop(url,None)
        else:
            report["sharedSourceUrls"][url]=ids
    report["printFieldAliases"]=aliases
    report["preservedPilotEdits"]=preserved
    c.execute("INSERT OR REPLACE INTO settings VALUES('print-field-aliases',?)",(dump(aliases),))
    c.execute("INSERT OR REPLACE INTO settings VALUES('seed-report',?)",(dump(report),))
    return report

def seed():
    initialize()
    with db(write=True) as c:
        done=c.execute("SELECT value FROM settings WHERE key='seed-report'").fetchone()
        if done:
            return reconcile_print_fields(c,json.loads(done[0]))
        raw=(ROOT/"index.html").read_text()
        doc=html.fromstring(raw)
        source=legacy.read_json("repository-content.json")
        catalogue=legacy.read_json("research-catalogue.json")
        pdf=legacy.read_json("pdf-library.json")["by_url"]
        research_categories=legacy.literal((ROOT/"shanille-refinements.js").read_text(),"OBJECTIVES")
        for name in research_categories:
            cat(c,"research",name)
        report=Counter()
        paths={}
        by_source={}
        all_ids=set()
        def asset(path):
            clean=(path or "").removeprefix("./")
            if not clean:
                return ""
            if clean in paths:
                return paths[clean]
            local=(ROOT/clean).resolve()
            if not local.is_relative_to(ROOT) or not local.is_file():
                raise ValueError("Referenced repository file missing: "+clean)
            rawfile=local.read_bytes()
            mime=mimetypes.guess_type(clean)[0] or "application/octet-stream"
            ident,_=add_media(c,rawfile,local.name,mime)
            c.execute("INSERT OR IGNORE INTO aliases VALUES(?,?)",(clean,ident))
            paths[clean]=ident
            return ident
        def add(kind,origin,original,fields,ident=None):
            ident=ident or legacy.id_for(origin)
            if ident in all_ids:
                raise ValueError("Duplicate source identity "+origin)
            all_ids.add(ident)
            data={"title":"","description":"","categories":[],"position":report[kind]*10,"attachment":"","image":"","url":"","keywords":"","source":"","section":"",**fields}
            if isinstance(data["categories"],str):
                data["categories"]=[data["categories"]] if data["categories"] else []
            data["categories"]=[cat(c,kind,n) for n in data["categories"]]
            serial=dump(data)
            c.execute("INSERT INTO records(id,kind,origin,original,draft,live,updated,published) VALUES(?,?,?,?,?,?,?,?)",
                      (ident,kind,origin,dump(original),serial,serial,now(),now()))
            c.execute("INSERT INTO versions(record,rev,value,action,time) VALUES(?,1,?,'Imported',?)",(ident,serial,now()))
            expose(c,ident,data)
            if data["url"]:
                by_source.setdefault(data["url"],[]).append(ident)
            report[kind]+=1
            return ident
        def mapped(url):
            ref=pdf.get(url,{})
            return {"attachment":asset(ref.get("local")),"image":asset(ref.get("preview"))}
        for r in catalogue["records"]:
            add("research","research/"+r["id"],{"legacy":r},dict(title=r["title"],authors=r.get("authors",""),year=str(r.get("year","")),
                url=r["url"],categories=r.get("categories",[]),geography=r.get("geography",""),citation=r.get("citation",""),**mapped(r["url"])),r["id"])
        manuals=legacy.literal(raw,"MANUALS")
        local_manuals=legacy.literal(raw,"HSTU_LOCAL_MANUALS")
        fallback=legacy.literal(raw,"MANUAL_FALLBACKS")
        preview_by_pdf={v.get("local"):v.get("preview") for v in pdf.values() if v.get("local")}
        for m in manuals:
            orig=m["url"]
            url=orig if urlsplit(orig).scheme in ("http","https") else fallback.get(m["id"],"")
            add("manual","manual/"+m["id"],{"legacy":m,"alias":local_manuals[m["id"]]},dict(title=m["title"],description=m.get("note",""),
                year=m.get("year",""),edition=m.get("subtitle",""),source=m.get("source",""),url=url,categories=m["category"],
                attachment=asset(local_manuals[m["id"]]),image=asset(m.get("coverImage") or preview_by_pdf.get(local_manuals[m["id"]])),featured=m.get("featured",False)),m["id"])
        photo_paths={**legacy.literal(raw,"HSTU_ARCHIVE_MEDIA"),**legacy.literal(raw,"LOCAL_GALLERY_MEDIA")}
        tracks=[t.xpath('.//img') for t in doc.xpath('//*['+legacy.classpath("hstu-collage-track")+']')]
        home={img.get("src"):(i*len(tracks)+col,img.get("alt",""),img.get("loading","lazy"))
              for col,track in enumerate(tracks) for i,img in enumerate(track[:len(track)//2])}
        for i,g in enumerate(legacy.gallery_data(raw)):
            p=photo_paths[g["id"]]
            home_order,alt,loading=home.get(p,(i,g["title"],"lazy"))
            add("photo","photo/"+g["id"],{"legacy":g,"path":p,"loading":loading,"imageId":asset(p),"rootImage":asset(Path(p).name)},dict(title=g["title"],alt=alt,
                categories=g["category"],image=asset(p),gallery=True,homepage=p in home,homeOrder=home_order,position=i),g["id"])
        for group,label in legacy.SERVICE_GROUPS.items():
            for i,row in enumerate(legacy.literal(raw,group)):
                add("service",f"service/{group}/{i}",{"legacy":row},dict(title=row[1],parish=row[0],address=row[2],
                    description=row[3] if len(row)>3 else "",section=group,categories=label))
        for i,r in enumerate(legacy.literal(raw,"TRAINING")):
            add("resource",f"learning/{i}",{"legacy":r},dict(title=r["title"],section="learning",description=r["desc"],
                keywords=r.get("topics",""),url=r["url"],source=r.get("brand",""),categories="Learning"))
        grouped=defaultdict(list)
        def collect(node,path=""):
            if isinstance(node,list):
                for r in node:
                    if isinstance(r,dict) and "url" in r:
                        grouped[r["url"]].append((path,r))
            if isinstance(node,dict):
                for k,v in node.items():
                    collect(v,(path+"."+k).strip("."))
        collect(source)
        for sec in doc.xpath('//*['+legacy.classpath("hstu-parity-group")+']'):
            heading=sec.findtext("h2")
            kind,slot,_=legacy.SLOTS[heading]
            for card in sec.xpath('.//article'):
                url=card.xpath("string(.//a/@href)")
                title=card.findtext("h3") or legacy.text_of(card)
                matches=grouped.get(url,[])
                path,record=next(((k,r) for k,r in matches if r["title"]==title),matches[0] if matches else ("",{}))
                origin=slot+"/"+url+"/"+title
                # One canonical file can have distinct titles and placements in the approved site.
                add(kind,origin,{"legacy":record,"jsonPath":path,"slot":slot,"label":card.xpath("string(.//a)"),"badge":card.findtext("span") or "",
                    "pdf":pdf.get(url,{})},dict(title=title,year=str(record.get("year","")),url=url,section=slot,categories=heading,
                    authors=record.get("authors",""),**mapped(url)))
        for url,rows in grouped.items():
            if url not in by_source:
                path,r=rows[0]
                add("resource","json/"+path+"/"+url,{"legacy":r,"jsonPath":path},dict(title=r["title"],url=url,section="additional",
                    categories=r.get("group","Repository"),year=str(r.get("year","")),**mapped(url)))
        for card in doc.xpath('//a['+legacy.classpath("external-ref")+']'):
            url=card.get("href")
            add("resource","official/"+url,{"slot":"references","pdf":pdf.get(url,{})},dict(title=card.findtext("b") or "",description=card.findtext("span") or "",
                section="references",url=url,categories="Official national references",**mapped(url)))
        for link in doc.xpath('//*['+legacy.classpath("hstu-pdf-posters")+']/a'):
            add("poster","print/"+link.get("href"),{"slot":"print","legacyHidden":True},
                dict(title=legacy.text_of(link),section="print",url=link.get("href"),categories="Campaign print assets"))
        for url,info in pdf.items():
            if url not in by_source:
                add("resource","library/"+url,{"pdf":info,"manifestOnly":True},
                    dict(title=Path(urlsplit(url).path).stem.replace("-"," "),section="library",url=url,categories="PDF source index",**mapped(url)))
        for view,xpath,el in legacy.preserved_page_fields(doc):
            field=legacy.text_of(el)
            add("page","field/"+xpath,{"xpath":xpath,"tag":el.tag,"view":view,"initial":field,"initialUrl":el.get("href","")},
                dict(title=field,section=view,url=el.get("href",""),categories=view.title()))
        about=source["about"]["paragraphs"]
        add("home","home/introduction",{"homeIntro":True},dict(title="About the Research Data Repository",
            description="\n\n".join(about),section="home"),"home-introduction")
        # Register additional source mappings/aliases even when they share a resource with another collection.
        for url,info in pdf.items():
            for name in ("local","preview"):
                asset(info.get(name))
        # Legacy root-level photograph aliases point at the same assets used by the approved gallery.
        for loc in photo_paths.values():
            alias=Path(loc).name
            if (ROOT/alias).is_file():
                asset(alias)
        for kind,label in [("poster","Posters"),("publication","National Reports"),("gia","Repository help")]:
            cat(c,kind,label)
        counts={r[0]:r[1] for r in c.execute("SELECT kind,count(*) FROM records GROUP BY kind")}
        assert counts==dict(report) and counts["research"]==catalogue["recordCount"] and counts["photo"]==len(photo_paths)
        missing_json=[u for u in grouped if u not in by_source]
        missing_pdf=[u for u in pdf if u not in by_source]
        if missing_json or missing_pdf:
            raise ValueError("Unmapped source records")
        manifest={"baseline":legacy.BASELINE,"expected":dict(report),"inserted":counts,"uniqueRecords":len(all_ids),
            "sourceResearch":len(catalogue["records"]),"sourceAssignments":sum(len(r["categories"]) for r in catalogue["records"]),
            "pdfMappings":len(pdf),"localisedPdfs":sum(bool(x.get("local")) for x in pdf.values()),
            "mediaAliases":len(paths),"uniqueMedia":c.execute("SELECT count(*) FROM media").fetchone()[0],
            "gallery":len(photo_paths),"homepageUnique":len(home),"unmappedRepositoryUrls":missing_json,"unmappedPdfUrls":missing_pdf,
            "sharedSourceUrls":{url:ids for url,ids in by_source.items() if len(ids)>1}}
        c.execute("INSERT INTO settings VALUES('seed-report',?)",(dump(manifest),))
        c.execute("INSERT INTO settings VALUES('legacy-repository',?)",(dump(source),))
        c.execute("INSERT INTO settings VALUES('legacy-pdf',?)",(dump(pdf),))
        c.execute("INSERT INTO settings VALUES('legacy-research',?)",(dump({k:v for k,v in catalogue.items() if k!="records"}),))
        return reconcile_print_fields(c,manifest)
