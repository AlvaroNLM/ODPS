#!/usr/bin/env python3
from __future__ import annotations
import argparse, base64, csv, hashlib, json, mimetypes
from pathlib import Path
from typing import Any

def safe(v: Any) -> Any:
    if v is None or isinstance(v,(str,int,float,bool)): return v
    if isinstance(v,dict): return {str(k):safe(x) for k,x in v.items()}
    if isinstance(v,(list,tuple)): return [safe(x) for x in v]
    if hasattr(v,"isoformat"):
        try: return v.isoformat()
        except Exception: pass
    if hasattr(v,"item"):
        try: return v.item()
        except Exception: pass
    return str(v)

def digest(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""): h.update(b)
    return h.hexdigest()

def tabular(rows):
    cols=[]
    for r in rows:
        for k in r:
            if k not in cols: cols.append(k)
    return {"kind":"tabular","rowCount":len(rows),"columns":cols,"records":safe(rows)}

def extract(path: Path):
    s=path.suffix.lower()
    if s==".json": return json.loads(path.read_text(encoding="utf-8-sig"))
    if s in {".yaml",".yml"}:
        import yaml; return yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    if s in {".csv",".tsv"}:
        with path.open("r",encoding="utf-8-sig",newline="") as f:
            return tabular(list(csv.DictReader(f,delimiter="\t" if s==".tsv" else ",")))
    if s in {".xlsx",".xls"}:
        import pandas as pd
        sheets=pd.read_excel(path,sheet_name=None)
        return {"kind":"workbook","sheets":{str(n):tabular(df.where(df.notna(),None).to_dict("records")) for n,df in sheets.items()}}
    if s in {".txt",".md"}: return {"kind":"text","text":path.read_text(encoding="utf-8-sig")}
    if s in {".html",".htm"}:
        html=path.read_text(encoding="utf-8-sig")
        try:
            from bs4 import BeautifulSoup
            text=BeautifulSoup(html,"html.parser").get_text("\n",strip=True)
        except ImportError: text=html
        return {"kind":"html","html":html,"text":text}
    if s==".xml":
        import xml.etree.ElementTree as ET
        root=ET.parse(path).getroot()
        def cv(e):
            out={"@attributes":dict(e.attrib)} if e.attrib else {}
            children=list(e)
            if children:
                for c in children: out.setdefault(c.tag,[]).append(cv(c))
            if (e.text or "").strip(): out["#text"]=e.text.strip()
            return out
        return {root.tag:cv(root)}
    if s==".pdf":
        from pypdf import PdfReader
        r=PdfReader(str(path)); return {"kind":"pdf","pages":[{"page":i+1,"text":p.extract_text() or ""} for i,p in enumerate(r.pages)]}
    if s==".docx":
        from docx import Document
        d=Document(str(path)); return {"kind":"docx","paragraphs":[p.text for p in d.paragraphs]}
    raw=path.read_bytes()
    return {"kind":"binary","warning":"Sin adaptador semántico","base64Preview":base64.b64encode(raw[:4096]).decode()}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",type=Path); ap.add_argument("output",type=Path); a=ap.parse_args()
    if not a.input.is_file(): raise SystemExit(f"No existe: {a.input}")
    out={"source":{"path":str(a.input.resolve()),"name":a.input.name,"mime":mimetypes.guess_type(a.input.name)[0],"size":a.input.stat().st_size,"sha256":digest(a.input)},"content":safe(extract(a.input))}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(a.output.resolve())
if __name__=="__main__": main()
