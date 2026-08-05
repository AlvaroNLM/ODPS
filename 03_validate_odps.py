#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, subprocess
from pathlib import Path
from urllib.request import Request,urlopen

URL="https://opendataproducts.org/v4.1/schema/odps.json"

def load_schema(src):
    p=Path(src)
    if p.is_file(): return json.loads(p.read_text(encoding="utf-8-sig"))
    with urlopen(Request(src,headers={"User-Agent":"ODPS-validator/1.0"}),timeout=60) as r:
        return json.loads(r.read().decode())

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("document",type=Path); ap.add_argument("--schema",default=URL); ap.add_argument("--report",type=Path,default=Path("validation_report.json")); a=ap.parse_args()
    from jsonschema import Draft202012Validator,FormatChecker
    doc=json.loads(a.document.read_text(encoding="utf-8-sig")); schema=load_schema(a.schema)
    errs=[]
    for e in Draft202012Validator(schema,format_checker=FormatChecker()).iter_errors(doc):
        path="$"+"".join(f"[{x}]" if isinstance(x,int) else f".{x}" for x in e.absolute_path)
        errs.append({"path":path,"message":e.message,"validator":e.validator})
    cmd=["open-data-products","validate",str(a.document),"--json"]
    try:
        p=subprocess.run(cmd,capture_output=True,text=True,check=False)
        try: stdout=json.loads(p.stdout) if p.stdout.strip() else None
        except json.JSONDecodeError: stdout=p.stdout.strip()
        sdk={"executed":True,"valid":p.returncode==0,"exitCode":p.returncode,"stdout":stdout,"stderr":p.stderr.strip() or None}
    except FileNotFoundError:
        sdk={"executed":False,"valid":False,"error":"No se encontró open-data-products"}
    report={"jsonSchema":{"valid":not errs,"errors":errs},"sdk":sdk,"allValid":not errs and sdk["valid"]}
    a.report.parent.mkdir(parents=True,exist_ok=True); a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("JSON Schema:", "VÁLIDO" if not errs else "NO VÁLIDO")
    print("SDK:", "VÁLIDO" if sdk["valid"] else "NO VÁLIDO")
    for e in errs[:20]: print(f"- {e['path']}: {e['message']}")
    print("Informe:",a.report.resolve())
    raise SystemExit(0 if report["allValid"] else 2)
if __name__=="__main__": main()
