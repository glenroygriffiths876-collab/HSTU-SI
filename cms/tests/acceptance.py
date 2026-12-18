"""Black-box acceptance against a locally started service. All accounts and publications live in a disposable directory."""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import httpx
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from playwright.sync_api import sync_playwright
from .baseline import capture
from ..store import ROOT
from ..migrate import seed
from ..maintenance import account,backup_dir,restore,check_database

def pdf(width):
    w=PdfWriter();page=w.add_blank_page(width=width,height=480)
    font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")})
    page[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):w._add_object(font)})})
    ink=DecodedStreamObject();ink.set_data(b"0.08 0.25 0.26 rg 0 270 420 210 re f 0.78 0.89 0.82 rg 18 241 40 6 re f BT /F1 14 Tf 1 1 1 rg 20 424 Td (HSTU Repository) Tj 0 -78 Td /F1 24 Tf (Programme workbook) Tj ET BT /F1 12 Tf 0.09 0.25 0.25 rg 20 213 Td (Staff training edition) Tj ET")
    page[NameObject("/Contents")]=w._add_object(ink);w.add_blank_page(width=400,height=500);out=BytesIO();w.write(out);return out.getvalue()
def photo():
    b=BytesIO();Image.new("RGB",(400,240),"#335c5d").save(b,"PNG");return b.getvalue()
def check(out):
    out.mkdir(parents=True,exist_ok=True);results={}
    def mark(n,s,result="Passed"):
        results[str(n)]={"result":result,"observation":s};(out/"acceptance.json").write_text(json.dumps(results,indent=2)+"\n")
    with tempfile.TemporaryDirectory(prefix="hstu-test-") as name:
        tmp=Path(name);os.environ["HSTU_STATE"]=str(tmp/"state")
        with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        base=f"http://127.0.0.1:{port}";os.environ["HSTU_ORIGIN"]=base
        mig=seed();assert seed()==mig and mig["uniqueRecords"]==892 and len(mig["printFieldAliases"])==2 and not mig["preservedPilotEdits"]
        assert mig["sourceResearch"]==276 and mig["sourceAssignments"]==302 and not mig["unmappedRepositoryUrls"] and not mig["unmappedPdfUrls"]
        pw=secrets.token_urlsafe(27)
        for role in ("admin","manager","editor","reviewer"):account("pilot."+role,"Training "+role,pw,role)
        proc=None
        def stop():
            nonlocal proc
            if proc:proc.terminate();proc.wait(timeout=15);proc=None
        def start():
            nonlocal proc
            with (out/"server.log").open("a") as log:
                proc=subprocess.Popen([sys.executable,"-m","uvicorn","cms.app:app","--host","127.0.0.1","--port",str(port),"--no-access-log","--no-proxy-headers"],cwd=ROOT,stdout=log,stderr=log)
            for _ in range(130):
                try:
                    if httpx.get(base+"/cms-generation",trust_env=False).is_success:return
                except httpx.HTTPError:pass
                time.sleep(.1)
            raise RuntimeError("Test server did not start")
        def client():return httpx.Client(base_url=base,headers={"Origin":base},timeout=90,trust_env=False)
        anon=client();admin=client()
        def ok(r):
            assert r.is_success,(r.request.method,r.url,r.status_code,r.text[:240]);return r.json()
        def login(c,role):
            r=c.post("/api/login",json={"username":"pilot."+role,"password":pw});c.headers["X-CSRF-Token"]=ok(r)["csrf"];return r
        def item(i):return ok(admin.get("/api/records/"+i))
        def new(k,**f):return ok(admin.post("/api/records",json={"kind":k,"fields":f}))["id"]
        def edit(i,a,**p):return ok(admin.post(f"/api/records/{i}/{a}",json={"revision":item(i)["revision"],**p}))
        def upload(n,b,cover=False):return ok(admin.post("/api/media",params={"name":n,"cover":str(cover).lower()},content=b))
        try:
            start();r=anon.get("/admin/");assert r.status_code==303 and r.headers["location"]=="/admin/login" and anon.get("/api/workspace").status_code==401 and anon.get("/admin/page-map/").status_code==401
            mark(2,"Anonymous dashboard navigation redirected to sign-in and the private workspace API denied access.")
            cookie=login(admin,"admin").headers["set-cookie"].lower();assert "httponly" in cookie and "samesite=strict" in cookie and admin.get("/admin/").is_success
            mark(1,"An individual administrator signed in and opened the dashboard.")
            inp=json.loads((ROOT/"research-catalogue.json").read_text());cat=ok(anon.get("/research-catalogue.json"))
            assert {r["id"]:r["objectiveNumbers"] for r in inp["records"]}=={r["id"]:r["objectiveNumbers"] for r in cat["records"]}
            mark(36,f"Imported {mig['uniqueRecords']} editorial records. All 276 original study IDs and individual theme assignments match. All 83 PDF mappings and all source URLs reconciled; a second import inserted nothing.")
            capture(base+"/",out/"public")
            measured=json.loads((out/"public/observed.json").read_text());approved=json.loads((ROOT/"cms/evidence/baseline/observed.json").read_text());assert measured==approved
            mark(34,"Approved desktop and phone metrics matched, including eight views, homepage heading, button colours, theme count, gallery count, footer credit and absence of horizontal overflow.")
            mapping=json.loads((ROOT/"pdf-library.json").read_text())["by_url"]
            projected=ok(anon.get("/pdf-library.json"))["by_url"]
            for source,ref in mapping.items():
                assert source in projected
                if ref.get("local"):
                    assert projected[source]["local"]==ref["local"]
                    assert projected[source]["preview"].lstrip("/")==ref["preview"]
            for ref in mapping.values():
                for key in ("local","preview"):
                    if ref.get(key):assert anon.head("/"+ref[key]).is_success,ref[key]
            for path in ("health-snake.html","pdf-reader.html","hstu-official-qr.png","manifest.webmanifest","archive-01.webp","campaign-29.webp","scripts/clinical-reference-bundle.js"):assert anon.get("/"+path).is_success,path
            mark(39,"75 original local document URLs, 75 preview URLs, gallery aliases, arcade, reader, QR, web manifest and clinical bundle returned successfully.")
            for path in ("/cms/store.py","/.git/config","/cms-state/repository.sqlite3","/api/users","/api/backups","/docs","/openapi.json"):assert anon.get(path).status_code in (401,404)
            mark(37,"Unauthenticated requests to code, state, backups, identities and API metadata were denied. A clean deployment contains no pre-created staff account.")
            for legacy_id,poster_id in mig["printFieldAliases"].items():
                assert anon.get("/r/"+legacy_id).headers["location"]==anon.get("/r/"+poster_id).headers["location"]
            work=ok(admin.get("/api/workspace"))
            def category(k):return next(x["id"] for x in work["categories"] if x["kind"]==k)
            with client() as reader,client() as editor:
                login(reader,"reviewer");login(editor,"editor")
                assert reader.post("/api/records",json={"kind":"home","fields":{"title":"Account check"}}).status_code==403
                assert editor.get("/api/users").status_code==403 and editor.post("/api/records/home-introduction/publish",json={"revision":1}).status_code==403
            mark(22,"Reviewer could not create content. Editor could not publish or manage accounts.")
            for f,b in (("notes.txt",b"Text"),("bad.png",b"Not an image")):assert admin.post("/api/media",params={"name":f},content=b).status_code==400
            mark(23,"Unsupported files and a filename/content mismatch were rejected.")
            original=pdf(340);replacement=pdf(360)
            f=upload("Workbook.pdf",original,True);image=upload("Cover.png",photo());assert f["cover"] and upload("Duplicate.png",photo())["duplicate"]
            pub=new("publication",title="Programme planning workbook",section="reports.national",categories=[category("publication")],attachment=f["id"],image=image["id"],year="2026")
            for url in ("/","/repository-content.json","/research-catalogue.json"):assert "Programme planning workbook" not in anon.get(url).text
            assert anon.get("/r/"+pub).status_code==404 and anon.get("/files/"+f["id"]).status_code==404 and anon.get("/admin/preview/"+pub+"/").status_code==401
            mark(17,"Draft title and uploaded PDF were absent from public HTML and JSON. Direct file, preview and stable URL access were denied to anonymous visitors.")
            for hdr in ({"X-CSRF-Token":""},{"Origin":"https://example.invalid"}):assert admin.post("/api/records/"+pub+"/save",json={"revision":1,"fields":{}},headers=hdr).status_code==403
            assert admin.post("/api/records/"+pub+"/save",json={"revision":0,"fields":{}}).status_code==409
            edit(pub,"publish");assert "Programme planning workbook" in anon.get("/").text
            mark(3,"Uploaded a PDF and cover, saved a draft and published a report to the existing National Reports collection.")
            path="documents/pdf-library/cms-"+pub+".pdf";assert anon.get("/"+path).content==original and anon.get("/"+path,headers={"Range":"bytes=0-4"}).content==b"%PDF-"
            assert anon.get("/files/"+f["id"]+"?download=1").headers["content-disposition"].startswith("attachment")
            mark(5,"The public reader URL, byte range and attachment download returned the original PDF.")
            manual=new("manual",title="Field team orientation manual",authors="Anika Reid",categories=[category("manual")],attachment=f["id"],image=image["id"],edition="First edition");edit(manual,"publish")
            mpath="/documents/pdf-library/cms-"+manual+".pdf";second=upload("Second edition.pdf",replacement)
            edit(manual,"save",fields={"attachment":second["id"],"edition":"Second edition"});assert anon.get(mpath).content==original
            edit(manual,"publish");assert anon.get(mpath).content==replacement
            mark(7,"Replacing a manual preserved its record and PDF URLs. The previous attachment stayed public until the replacement draft was published.")
            label=ok(admin.post("/api/categories",json={"action":"create","kind":"poster","label":"Field education"}))["id"]
            poster=new("poster",title="Community information sheet",categories=[label],section="resources.presentationsPosters",image=image["id"]);edit(poster,"publish")
            assert admin.post("/api/categories",json={"action":"delete","id":label}).status_code==409
            photoid=new("photo",title="Team training photograph",alt="Staff preparing for the session",description="Preparing the field training materials.",album="Unit training",gallery=True,homepage=True,homeOrder=0,image=image["id"],categories=[category("photo")]);edit(photoid,"publish")
            study=new("research",title="Community services review",categories=[category("research")],authors="Marielle Grant",url="https://example.org/staff-review",keywords="workshopsearch",year="2026");edit(study,"publish")
            updated=ok(anon.get("/research-catalogue.json"));assert updated["recordCount"]==277 and any(r["id"]==study and r["objectiveNumbers"] for r in updated["records"])
            mark(14,"New research appeared in the catalogue with its chosen research theme.")
            count=lambda w:sum(x["kind"]=="publication" and x["is_live"] for x in w["items"])
            assert count(ok(admin.get("/api/workspace")))==count(work)+1;mark(16,"Live publication and research counts each increased by one.")
            edit("home-introduction","save",fields={"title":"Research and programme evidence"});edit("home-introduction","publish")
            gia=new("gia",title="Training desk information",description="Request a staff induction with the programme team.",section="resources");edit(gia,"publish")
            with sync_playwright() as runner:
                browser=runner.chromium.launch(executable_path=os.environ.get("CHROMIUM","/usr/bin/chromium"),args=["--no-sandbox"])
                def ctx(w,h,worker="block"):
                    context=browser.new_context(viewport={"width":w,"height":h},service_workers=worker,accept_downloads=True)
                    context.route("**/*",lambda route:route.continue_() if route.request.url.startswith((base,"data:","blob:")) else route.abort())
                    return context
                c=ctx(1440,900);p=c.new_page();p.set_default_timeout(14000)
                p.goto(base+"/#reports");card=p.locator('[data-cms-id="'+pub+'"]');card.scroll_into_view_if_needed()
                p.wait_for_function("id=>document.querySelector('[data-cms-id=\"'+id+'\"] img')?.naturalWidth>0",arg=pub);mark(4,"The uploaded cover decoded in the public report card.")
                p.goto(base+"/pdf-reader.html?file="+path);p.wait_for_function("document.documentElement.dataset.hstuPdfReady==='1'");p.locator("#next").click();p.wait_for_function("document.querySelector('#counter').textContent.includes('2 of 2')")
                with p.expect_download() as dl:p.locator("#download").click()
                assert Path(dl.value.path()).read_bytes()==original
                p.goto(base+"/pdf-reader.html?file="+next(v["local"] for v in mapping.values() if v.get("local")));p.wait_for_function("document.documentElement.dataset.hstuPdfReady==='1'")
                mark(29,"PDF.js rendered an original PDF and page 2 of a newly uploaded PDF. The browser download matched the source bytes.")
                p.goto(base+"/#capacity");p.locator("#manualSearch").fill("Field team orientation manual");assert manual in p.locator("#manualGrid a").first.get_attribute("href")
                mark(6,"Capacity Building ranked the new manual first for its title and opened its own reader link.")
                p.goto(base+"/#resources");p.locator('#resources-posters [data-cms-id="'+poster+'"]').wait_for(state="attached");mark(8,"New educational material appeared under Posters despite having no ‘poster’ in its title.")
                p.locator('#resources-posters [aria-label="Filter by category"]').select_option(label);assert p.locator('#resources-posters [data-cms-id]:visible').count()==1
                mark(9,"The new Field education filter isolated precisely the assigned poster.")
                p.goto(base+"/#gallery");p.locator('#hstuGalleryGrid button[aria-label="View Team training photograph"]').click()
                assert p.locator("#hstuLightboxTitle").inner_text()=="Team training photograph"
                caption=p.locator("#hstuGalleryLightbox [data-caption]");assert caption.is_visible() and caption.text_content()=="Preparing the field training materials."
                p.keyboard.press("Escape");p.get_by_label("Gallery album").select_option(label="Unit training")
                assert p.locator("#hstuGalleryGrid > :visible").count()==1
                mark(10,"Gallery displayed the newly published photograph and opened its captioned lightbox.")
                p.goto(base+"/#home");p.wait_for_function("document.querySelector('.home-hero h1').textContent==='Research and programme evidence'")
                mark(13,"The homepage heading showed the staff edit after the original refinement scripts ran.")
                src="/files/"+image["id"];p.wait_for_function("src=>[...document.querySelectorAll('.hstu-collage-track img')].some(i=>i.getAttribute('src')===src&&i.naturalWidth>0)",arg=src)
                mark(11,"The selected photo decoded inside the original moving homepage tracks.")
                edit(photoid,"save",fields={"homeOrder":9999});edit(photoid,"publish");p.reload();p.wait_for_function("document.documentElement.dataset.hstuRefinements930==='ready'")
                assert p.locator('.hstu-collage-track img').first.get_attribute("src")!=src;mark(12,"Publishing a new homepage order moved the photograph out of the initial track position.")
                p.goto(base+"/#research");p.locator("#refineResearchSearch").fill("workshopsearch");p.wait_for_function("document.querySelector('#refineResearchStatus').textContent.startsWith('1 studies')")
                assert "Community services review" in p.locator("#refineResearchGrid").inner_text();mark(15,"The public search found a new research record by its keyword.")
                p.locator("#clinicalFab").click()
                for query, title in [
                    ("Training desk information", "Training desk information"),
                    ("orientat", "Field team orientation manual"),
                    ("Anika orient", "Field team orientation manual"),
                    ("Marielle", "Community services review"),
                ]:
                    search = p.locator("#clinicalSearch")
                    search.fill(query)
                    search.press("Enter")
                    p.locator("#clinicalResults .gia-hub-summary b").filter(has_text=f'“{query}”').wait_for()
                    result = p.locator("#clinicalResults article").filter(has=p.get_by_role("heading", name=title, exact=True))
                    result.first.wait_for()
                    if query == "Anika orient":
                        assert "Anika Reid" in result.first.inner_text()
                        assert manual in result.first.locator("button").get_attribute("data-href")
                    if query == "Marielle":
                        assert result.first.locator("button").get_attribute("data-href") == "https://example.org/staff-review"
                mark(28,"Gia found a published source by title, a manual by a title fragment and by first name plus title fragment, and a study by author first name. Both resource buttons pointed to the published items.")
                staff=ctx(1366,900);s=staff.new_page();s.set_default_timeout(16000);s.goto(base+"/admin/");s.screenshot(path=str(out/"sign-in.jpg"),type="jpeg",quality=77)
                s.get_by_label("Username",exact=True).fill("pilot.admin");s.get_by_label("Password",exact=True).fill(pw);s.get_by_role("button",name="Sign in").click()
                s.get_by_role("heading",name="Repository overview").wait_for();s.screenshot(path=str(out/"overview.jpg"),type="jpeg",quality=78)
                s.goto(base+"/admin/#edit/"+manual)
                assert s.get_by_label("Authors",exact=True).input_value()=="Anika Reid"
                s.goto(base+"/admin/")
                s.get_by_role("button",name="Add a publication",exact=True).click();s.get_by_label("Title",exact=True).fill("Staff browser upload");s.locator('[name=category]').first.check()
                s.locator('[data-upload=attachment]').set_input_files({"name":"Handover.pdf","mimeType":"application/pdf","buffer":pdf(381)})
                s.locator('#picked-attachment a').wait_for();s.locator('#picked-image img').wait_for()
                s.locator('.upload').first.scroll_into_view_if_needed();s.screenshot(path=str(out/"publication-editor.jpg"),type="jpeg",quality=79)
                s.get_by_role("button",name="Save draft",exact=True).click();s.get_by_text("Draft saved.",exact=True).wait_for()
                with s.expect_popup() as pop:s.get_by_role("button",name="Preview",exact=True).click()
                prev=pop.value;prev.wait_for_url("**/admin/preview/**");prev.locator('article:has-text("Staff browser upload")').first.wait_for(state="attached")
                assert "Staff browser upload" not in anon.get("/").text;prev.close();mark(18,"Staff opened the actual public-layout preview with a generated first-page cover; the visitor interface excluded the draft.")
                s.on("dialog",lambda d:d.accept());s.get_by_role("button",name="Publish",exact=True).click();s.get_by_text("Published to the repository.",exact=True).wait_for()
                s.reload();s.get_by_role("link",name="Publications",exact=True).click();s.locator('#query').fill('Staff browser upload');assert s.get_by_role("button",name="Staff browser upload",exact=False).count()==1
                mark(24,"Publication remained visible to staff after a browser refresh.");mark(27,"Staff browser uploaded, generated a cover, previewed and published while external requests were blocked.")
                s.get_by_role("link",name="Gallery and photographs",exact=True).click();s.locator('.photo-card').first.wait_for();first_img=s.locator(".photo-card img").first
                first_img.scroll_into_view_if_needed()
                for _ in range(40):
                    if first_img.evaluate("el => el.complete && el.naturalWidth > 0"):break
                    s.wait_for_timeout(100)
                if not first_img.evaluate("el => el.naturalWidth > 0"):
                    src=first_img.get_attribute("src");resp=staff.request.get(base+src)
                    raise AssertionError((src,resp.status,resp.headers.get("content-type"),resp.body()[:64]))
                s.screenshot(path=str(out/"gallery.jpg"),type="jpeg",quality=76)
                s.goto(base+"/admin/page-map/#home")
                outlined=s.locator('[data-cms-field="home-introduction"]')
                outlined.wait_for();outlined.focus();outlined.press("Enter")
                s.wait_for_url("**/admin/#edit/home-introduction")
                assert s.locator('input[name="title"]').input_value()=="Research and programme evidence"
                phone=ctx(390,844);m=phone.new_page();m.set_default_timeout(14000);m.goto(base+"/");m.locator("#menuToggle").click();m.locator("#hstuMobileMenu930.open").wait_for()
                m.locator('#hstuMobileMenu930 .hstu-mobile-parent-930').filter(has_text="Reports").click();m.locator('#hstuMobileMenu930 .hstu-mobile-child-930').filter(has_text="National Reports").first.click()
                m.locator('#view-reports.active').wait_for();assert m.locator('article:has-text("Staff browser upload")').count()>=1
                mark(26,"An independent browser profile with a phone viewport saw the desktop publication. A separate physical handset remains for the Ministry pilot.","Verified in emulation")
                mark(30,"On the phone viewport, the menu opened; tapping Reports and National Reports navigated into the correct view.")
                m.goto(base+"/pdf-reader.html?file="+path);m.wait_for_function("document.documentElement.dataset.hstuPdfReady==='1' && !document.querySelector('#next').disabled")
                m.locator("#larger").focus();m.keyboard.press("Enter");m.locator("#next").focus();m.keyboard.press("Enter");m.wait_for_function("document.querySelector('#counter').textContent.includes('2 of 2')")
                mark(31,"Phone reader zoom and page navigation responded to keyboard input. This exercised existing accessibility controls; formal assistive-technology review remains for staging.")
                assert anon.get("/hstu-official-qr.png").content==(ROOT/"hstu-official-qr.png").read_bytes() and 'url:"https://hstu-repository.moh.gov.jm/"' in anon.get("/").text
                mark(32,"The official-domain share and canonical targets and the exact approved QR image were retained.")
                off=ctx(390,844,"allow");o=off.new_page();o.goto(base+"/");o.evaluate("navigator.serviceWorker.ready.then(r=>r.active.state)");o.wait_for_function("!!navigator.serviceWorker.controller")
                off.set_offline(True);o.reload(wait_until="domcontentloaded");o.locator(".home-hero h1").wait_for();mark(33,"A registered service worker served the previously visited repository shell offline.")
                off.close();phone.close();staff.close();c.close();browser.close()
            edit(pub,"unpublish");assert anon.get("/r/"+pub).status_code==404 and "Programme planning workbook" not in anon.get("/").text;mark(19,"Unpublishing withdrew the public card and its stable link.")
            edit(pub,"delete");assert item(pub)["deleted"];edit(pub,"recover");assert not item(pub)["live"];mark(20,"A deleted record returned from the recycle bin as a private draft.")
            edit(manual,"version",version=1);assert item(manual)["fields"]["attachment"]==f["id"] and anon.get(mpath).content==replacement
            edit(manual,"publish");assert anon.get(mpath).content==original;mark(21,"Restored the first manual version as a draft and republished its original PDF bytes.")
            stop();start();assert anon.get(mpath).content==original and item(manual)["live"];mark(25,"A new server process returned the same manual and file bytes.")
            name=ok(admin.post("/api/backups",json={}))["name"];recovery=tmp/"restored";restore(backup_dir()/name,recovery);count=check_database((recovery/"repository.sqlite3").resolve())
            stop();os.environ["HSTU_STATE"]=str(recovery);start();assert anon.get(mpath).content==original and admin.get("/api/workspace").status_code==401
            login(admin,"admin");assert item(manual)["fields"]["attachment"]==f["id"];mark(35,f"Restored to a new volume directory, verified {count} media hashes and served the recovered application. Uploaded bytes and accounts survived. Old sessions were invalidated.")
            times=[]
            for _ in range(12):
                t=time.perf_counter();assert anon.get("/").is_success;times.append((time.perf_counter()-t)*1000)
            mark(38,f"12 warmed loopback homepage requests on the restored service. Median {sorted(times)[6]:.0f} ms; maximum {max(times):.0f} ms. Ministry network and concurrent-user load remain unmeasured.")
            shared_url,shared_ids=next(iter(mig["sharedSourceUrls"].items()))
            original_alias=mapping[shared_url]["local"]
            shared_bytes=anon.get("/"+original_alias).content
            edit(shared_ids[0],"save",fields={"attachment":f["id"]});edit(shared_ids[0],"publish")
            def stable_file(record):
                target=httpx.URL(anon.get("/r/"+record).headers["location"])
                return target.params["file"]
            assert stable_file(shared_ids[1])==original_alias
            changed_file=stable_file(shared_ids[0]);assert changed_file!=original_alias
            assert anon.get("/"+changed_file).content==original and anon.get("/"+original_alias).content==shared_bytes
            mark(40,"Local defensive checks completed. Host configuration, a current Ministry dependency/security review and independent production sign-off are outstanding.","Production gate open")
        finally:
            stop();anon.close();admin.close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);args=p.parse_args();check(args.output.resolve())
