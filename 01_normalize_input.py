#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import mimetypes
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:
            pass
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    return str(value)


def infer_fields(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    names: list[str] = []
    seen: set[str] = set()

    for row in rows:
        for key in row:
            if key not in seen:
                names.append(key)
                seen.add(key)

    fields: list[dict[str, Any]] = []

    for name in names:
        values = [row.get(name) for row in rows]
        non_empty = [v for v in values if v not in (None, "")]
        observed = sorted({type(v).__name__ for v in non_empty})

        fields.append(
            {
                "name": name,
                "observedPythonTypes": observed,
                "nullable": len(non_empty) != len(values),
                "examples": json_safe(non_empty[:3]),
            }
        )

    return fields


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_yaml(path: Path) -> Any:
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError(
            "Falta PyYAML. Instala: python -m pip install pyyaml"
        ) from exc

    return yaml.safe_load(path.read_text(encoding="utf-8-sig"))


def read_csv_like(path: Path, delimiter: str) -> dict[str, Any]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter=delimiter))

    return {
        "kind": "tabular",
        "rowCount": len(rows),
        "fields": infer_fields(rows),
        "records": rows,
    }


def read_excel(path: Path) -> dict[str, Any]:
    try:
        import pandas as pd
    except ImportError as exc:
        raise RuntimeError(
            "Faltan pandas/openpyxl. Instala: "
            "python -m pip install pandas openpyxl"
        ) from exc

    sheets = pd.read_excel(path, sheet_name=None, engine="openpyxl")
    result: dict[str, Any] = {}

    for sheet_name, frame in sheets.items():
        frame = frame.where(frame.notna(), None)
        rows = [
            {str(k): json_safe(v) for k, v in row.items()}
            for row in frame.to_dict(orient="records")
        ]
        result[str(sheet_name)] = {
            "rowCount": len(rows),
            "fields": infer_fields(rows),
            "records": rows,
        }

    return {
        "kind": "workbook",
        "sheets": result,
    }


def read_html(path: Path) -> dict[str, Any]:
    html = path.read_text(encoding="utf-8-sig")

    try:
        from bs4 import BeautifulSoup
        text = BeautifulSoup(html, "html.parser").get_text("\n", strip=True)
    except ImportError:
        text = re.sub(r"<[^>]+>", " ", html)

    return {
        "kind": "document",
        "format": "html",
        "text": text,
        "rawHtml": html,
    }


def read_xml(path: Path) -> Any:
    import xml.etree.ElementTree as ET

    def convert(element: ET.Element) -> dict[str, Any]:
        result: dict[str, Any] = {}

        if element.attrib:
            result["@attributes"] = dict(element.attrib)

        children = list(element)
        text = (element.text or "").strip()

        if children:
            grouped: dict[str, list[Any]] = {}
            for child in children:
                grouped.setdefault(child.tag, []).append(convert(child))

            for tag, values in grouped.items():
                result[tag] = values[0] if len(values) == 1 else values

        if text:
            result["#text"] = text

        return result

    root = ET.parse(path).getroot()
    return {root.tag: convert(root)}


def read_pdf(path: Path) -> dict[str, Any]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "Falta pypdf. Instala: python -m pip install pypdf"
        ) from exc

    reader = PdfReader(str(path))
    pages = [
        {
            "page": index + 1,
            "text": page.extract_text() or "",
        }
        for index, page in enumerate(reader.pages)
    ]

    return {
        "kind": "document",
        "format": "pdf",
        "pageCount": len(pages),
        "pages": pages,
    }


def read_docx(path: Path) -> dict[str, Any]:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError(
            "Falta python-docx. Instala: python -m pip install python-docx"
        ) from exc

    document = Document(str(path))
    paragraphs = [paragraph.text for paragraph in document.paragraphs]
    tables = [
        [[cell.text for cell in row.cells] for row in table.rows]
        for table in document.tables
    ]

    return {
        "kind": "document",
        "format": "docx",
        "paragraphs": paragraphs,
        "tables": tables,
    }


def extract(path: Path) -> Any:
    suffix = path.suffix.lower()

    if suffix == ".json":
        return read_json(path)
    if suffix in {".yaml", ".yml"}:
        return read_yaml(path)
    if suffix == ".csv":
        return read_csv_like(path, ",")
    if suffix == ".tsv":
        return read_csv_like(path, "\t")
    if suffix == ".xlsx":
        return read_excel(path)
    if suffix in {".txt", ".md"}:
        return {
            "kind": "text",
            "text": path.read_text(encoding="utf-8-sig"),
        }
    if suffix in {".html", ".htm"}:
        return read_html(path)
    if suffix == ".xml":
        return read_xml(path)
    if suffix == ".pdf":
        return read_pdf(path)
    if suffix == ".docx":
        return read_docx(path)

    raw = path.read_bytes()

    return {
        "kind": "binary",
        "warning": (
            "No existe adaptador semántico para este formato. "
            "Se conservan metadatos y una muestra Base64."
        ),
        "base64Preview": base64.b64encode(raw[:4096]).decode("ascii"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Normaliza una entrada heterogénea a JSON."
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    if not args.input.is_file():
        raise FileNotFoundError(
            f"No existe el archivo de entrada: {args.input.resolve()}"
        )

    normalized = {
        "normalization": {
            "generatedAt": now_utc(),
            "sourcePath": str(args.input.resolve()),
            "fileName": args.input.name,
            "extension": args.input.suffix.lower(),
            "mimeType": mimetypes.guess_type(args.input.name)[0],
            "sizeBytes": args.input.stat().st_size,
            "sha256": sha256(args.input),
        },
        "content": json_safe(extract(args.input)),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"JSON intermedio creado: {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
