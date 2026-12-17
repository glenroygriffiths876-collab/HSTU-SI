"""Read the approved catalogue and embedded *data literals*, without executing JavaScript."""
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from lxml import html
import json5
from .store import ROOT

BASELINE = "4ad90ca5e9d89b96562dbbef32ba854a4e872cf7"
SERVICE_GROUPS = {"TREATMENT_SITES":"HIV treatment sites","PREP_SITES":"PrEP locations",
                  "HEALTH_CENTRES":"Public health centres","MOHW_BUILDINGS":"Ministry buildings","RHA_OFFICES":"Regional offices"}
SLOTS = {
    "National Reports":("publication","reports.national","reports"),
    "National Surveys & Studies":("publication","reports.nationalSurveysStudies","reports"),
    "Special Reports":("publication","reports.special","reports"),
    "HIV Epidemiological Reports":("publication","epidemiology","reports"),
    "Programme Training & Technical Learning":("resource","capacityBuilding","capacity"),
    "Operational Research":("resource","operationalResearch","research"),
    "Data Quality Audit Reports":("resource","dataAudit","data-audit"),
    "Data Systems Manuals & User Guides":("resource","dataGuides","data-audit"),
    "Presentations & Posters":("poster","resources.presentationsPosters","resources"),
    "Official HSTU Collections":("resource","resources.officialLinks","resources"),
    "Programme Information":("resource","programme","resources"),
}
def read_json(name):
    return json.loads((ROOT/name).read_text())

def id_for(origin):
    return hashlib.sha256(origin.encode()).hexdigest()[:32]

def classpath(cls):
    return 'contains(concat(" ",normalize-space(@class)," ")," '+cls+' ")'

@lru_cache(maxsize=128)
def literal_range(source,name):
    match=re.search(r"\bconst\s+"+re.escape(name)+r"\s*=\s*", source)
    if not match:
        raise ValueError("Missing approved data declaration "+name)
    start=match.end()
    stack=[]
    quote=None
    escaped=False
    for i in range(start,len(source)):
        ch=source[i]
        if quote:
            if escaped:
                escaped=False
            elif ch=="\\":
                escaped=True
            elif ch==quote:
                quote=None
        elif ch in "'\"":
            quote=ch
        elif ch in "[{":
            stack.append(ch)
        elif ch in "]}":
            stack.pop()
            if not stack:
                return start,i+1
    raise ValueError("Incomplete data declaration "+name)

def literal(source,name):
    a,b=literal_range(source,name)
    try:
        return json.loads(source[a:b])
    except ValueError:
        return json5.loads(source[a:b])

def js(value):
    return json.dumps(value,ensure_ascii=True,separators=(",",":")).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")

def replace_literals(source,values):
    spans=sorted([(literal_range(source,k),v) for k,v in values.items()],reverse=True)
    for (a,b),value in spans:
        source=source[:a]+js(value)+source[b:]
    return source

def gallery_data(source):
    result=literal(source,"HSTU_GALLERY")
    for group in re.findall(r"^\s*HSTU_GALLERY\.push\((.*?)\);\s*$",source,re.M):
        if group.startswith("..."):
            result.extend(json5.loads(group[3:]))
        else:
            result.append(json5.loads(group))
    return result

def text_of(el):
    return " ".join(el.text_content().split())

def preserved_page_fields(doc):
    """Atomic fields selected by the application. Staff never supply selectors or HTML."""
    excluded=["hstu-parity-card","external-ref","loc","hstu-collage-shell","hstu-purpose-section","hstu-arcade-home",
              "hstu-parity-more","training-toolbar","hstu-refine-controls","service-toolbar"]
    for section in doc.xpath('//section['+classpath("view")+']'):
        view=section.get("id")[5:]
        for el in section.xpath('.//h1|.//h2|.//h3|.//p|.//li|.//a[@href]|.//div[@class="eyebrow"]|.//strong|.//span[@class="subnote"]'):
            if not text_of(el) or any(any(cls in (p.get("class") or "").split() for cls in excluded) for p in [el,*el.iterancestors()]):
                continue
            if el.xpath('ancestor::*[@id="locationList" or @id="resources-presentations"]') or el.xpath('ancestor::div[@class="hstu-pdf-posters"]'):
                continue
            if el.xpath('ancestor::div[@class="home-hero"]') or el.tag=="a" and el.xpath('.//img|.//svg'):
                continue
            if any(t.tag in ("script","button","input","svg") for t in el.iterdescendants()):
                continue
            # The original scripts recreate these UI headings and controls. Their copy belongs to the application.
            if el.tag in ("h2","h3") and el.getparent().get("class","").find("hstu-parity-group")>=0:
                continue
            yield view,doc.getroottree().getpath(el),el
