"""Validate new uploads before storing them. Source files from the audited baseline are imported separately."""
from functools import partial
from io import BytesIO
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import warnings
from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject
from .content import fail
from .store import add_media, log

MAX_FILE=32*1024*1024
MAX_PIXELS=32_000_000
TYPES={".pdf":"application/pdf",".jpeg":"image/jpeg",".jpg":"image/jpeg",".png":"image/png",".webp":"image/webp"}
def clean_name(name):
    name=Path((name or "").replace("\\","/")).name
    return re.sub(r"[^\w.() -]","_",name)[:150]

def image_bytes(raw,ext):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as im:
                if im.width*im.height>MAX_PIXELS or Image.MIME.get(im.format)!=TYPES[ext] or getattr(im,"n_frames",1)!=1:
                    fail("Choose a still JPEG, PNG or WebP image under 32 megapixels.")
                im.verify()
            with Image.open(BytesIO(raw)) as im:
                pic=ImageOps.exif_transpose(im)
                pic.thumbnail((3200,3200))
                pic=pic.convert("RGBA" if "A" in pic.getbands() or "transparency" in pic.info else "RGB")
                out=BytesIO()
                pic.save(out,"WEBP",quality=91,method=4)
                return out.getvalue()
    except (OSError,ValueError,SyntaxError,Image.DecompressionBombWarning,Image.DecompressionBombError,UnidentifiedImageError):
        fail("This image is damaged or has an unsupported format.")

def check_pdf(raw):
    if not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF"):
        fail("The file is not a complete PDF.")
    try:
        reader=PdfReader(BytesIO(raw),strict=True)
        if reader.is_encrypted or not 1<=len(reader.pages)<=2000:
            fail("Choose an unencrypted PDF of 1 to 2,000 pages.")
        pending=[reader.trailer]; seen=set(); visited=0
        forbidden={"/JavaScript","/JS","/Launch","/EmbeddedFiles","/EmbeddedFile","/RichMedia","/XFA","/AA","/OpenAction",
                   "/SubmitForm","/ImportData","/GoToR","/Rendition","/Screen","/Sound","/Movie","/FileAttachment"}
        while pending:
            obj=pending.pop()
            if isinstance(obj,IndirectObject):
                key=(obj.idnum,obj.generation)
                if key in seen:
                    continue
                seen.add(key);obj=obj.get_object()
            visited+=1
            if visited>500000:
                fail("This PDF is too complex. Export a simplified copy.")
            if isinstance(obj,DictionaryObject):
                if forbidden.intersection(obj.keys()) or str(obj.get("/S","")) in forbidden or str(obj.get("/Subtype","")) in forbidden:
                    fail("This PDF contains embedded files or active features. Export a plain PDF.")
                pending.extend(obj.values())
            elif isinstance(obj,ArrayObject):
                pending.extend(obj)
    except Exception as error:
        from fastapi import HTTPException
        if isinstance(error,HTTPException):
            raise
        fail("The PDF could not be read. Export a new copy and try again.")

def thumbnail(raw):
    binary=shutil.which("pdftoppm")
    if not binary:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        (p/"input.pdf").write_bytes(raw)
        try:
            subprocess.run([binary,"-f","1","-l","1","-singlefile","-scale-to","900","-png",str(p/"input.pdf"),str(p/"cover")],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=12)
            return image_bytes((p/"cover.png").read_bytes(),".png")
        except (OSError,subprocess.SubprocessError):
            return None

def prepare(raw,name,want_cover):
    name=clean_name(name)
    ext=Path(name).suffix.lower()
    if ext not in TYPES or not 0<len(raw)<=MAX_FILE:
        fail("Choose a PDF, JPEG, PNG or WebP file of 32 MB or less.")
    if ext==".pdf":
        check_pdf(raw)
        return name,TYPES[ext],raw,thumbnail(raw) if want_cover else None
    return Path(name).stem+".webp","image/webp",image_bytes(raw,ext),None

def store_upload(c,prepared,actor):
    name,mime,raw,cover=prepared
    digest,duplicate=add_media(c,raw,name,mime,actor)
    cover_id=add_media(c,cover,Path(name).stem+"-cover.webp","image/webp",actor)[0] if cover else ""
    log(c,actor,"Reused file" if duplicate else "Uploaded file",digest,name)
    return {"id":digest,"name":name,"mime":mime,"duplicate":duplicate,"cover":cover_id}
