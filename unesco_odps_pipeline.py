#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd
import requests

UNESCO_XLSX_URL = "https://whc.unesco.org/en/list/xlsx/"
UNESCO_LIST_URL = "https://whc.unesco.org/en/list/"
OUTPUT_DIR = Path("output")
CSV_PATH = OUTPUT_DIR / "unesco_world_heritage.csv"
PROFILE_PATH = OUTPUT_DIR / "unesco_dataset_profile.json"
ODPS_PATH = OUTPUT_DIR / "unesco_world_heritage_odps.json"
VALIDATION_PATH = OUTPUT_DIR / "unesco_odps_validation.json"


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def download_unesco_xlsx() -> bytes:
    response = requests.get(
        UNESCO_XLSX_URL,
        headers={"User-Agent": "Mozilla/5.0 ODPS-learning-example/1.0"},
        timeout=120,
    )
    response.raise_for_status()
    if response.content[:2] != b"PK":
        content_type = response.headers.get("content-type", "desconocido")
        raise RuntimeError(f"UNESCO no devolvió un XLSX válido. Content-Type: {content_type}")
    return response.content


def read_unesco_dataset(xlsx_bytes: bytes) -> pd.DataFrame:
    workbook = pd.ExcelFile(BytesIO(xlsx_bytes), engine="openpyxl")
    for sheet_name in workbook.sheet_names:
        frame = pd.read_excel(workbook, sheet_name=sheet_name)
        if not frame.dropna(how="all").empty:
            return frame
    raise RuntimeError("El XLSX no contiene hojas con datos.")


def normalize_name(value: Any) -> str:
    text = str(value).strip().lower()
    text = re.sub(r"[^0-9a-záéíóúüñ]+", "_", text).strip("_")
    return text or "unnamed_column"


def normalize_dataframe(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.dropna(axis=0, how="all").dropna(axis=1, how="all").copy()
    counts: dict[str, int] = {}
    columns: list[str] = []
    for original in result.columns:
        base = normalize_name(original)
        counts[base] = counts.get(base, 0) + 1
        columns.append(base if counts[base] == 1 else f"{base}_{counts[base]}")
    result.columns = columns
    for column in result.columns:
        if pd.api.types.is_object_dtype(result[column]):
            result[column] = result[column].map(lambda value: value.strip() if isinstance(value, str) else value)
    return result.reset_index(drop=True)


def infer_type(series: pd.Series) -> str:
    non_null = series.dropna()
    if non_null.empty:
        return "string"
    if pd.api.types.is_bool_dtype(non_null):
        return "boolean"
    if pd.api.types.is_integer_dtype(non_null):
        return "integer"
    if pd.api.types.is_float_dtype(non_null):
        return "number"
    if pd.api.types.is_datetime64_any_dtype(non_null):
        return "string"
    numeric = pd.to_numeric(non_null, errors="coerce")
    if numeric.notna().mean() >= 0.95:
        values = numeric.dropna().astype(float)
        if not values.empty and values.map(float.is_integer).mean() >= 0.95:
            return "integer"
        return "number"
    return "string"


def json_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def build_fields(frame: pd.DataFrame) -> list[dict[str, Any]]:
    fields: list[dict[str, Any]] = []
    for column in frame.columns:
        series = frame[column]
        fields.append({
            "name": column,
            "type": infer_type(series),
            "required": bool(series.notna().all()),
            "nullable": bool(series.isna().any()),
            "nullPercentage": round(float(series.isna().mean() * 100), 2),
            "examples": [json_value(v) for v in series.dropna().head(3)],
            "description": f"Columna '{column}' del listado oficial del Patrimonio Mundial de UNESCO.",
        })
    return fields


def build_profile(frame: pd.DataFrame, fields: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "generatedAt": now_utc(),
        "source": {
            "publisher": "UNESCO World Heritage Centre",
            "dataset": "World Heritage List",
            "landingPage": UNESCO_LIST_URL,
            "downloadUrl": UNESCO_XLSX_URL,
        },
        "dataset": {
            "rows": int(len(frame)),
            "columns": int(len(frame.columns)),
            "duplicateRows": int(frame.duplicated().sum()),
            "fields": fields,
        },
    }


def build_odps_candidate(frame: pd.DataFrame, fields: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "version": "4.1",
        "kind": "DataProduct",
        "product": {
            "details": {
                "en": {
                    "name": "UNESCO World Heritage List",
                    "productID": "unesco-world-heritage-list",
                    "description": "Tabular data product based on the official UNESCO World Heritage List.",
                    "valueProposition": "Provides a reusable tabular view of cultural, natural and mixed World Heritage properties.",
                    "type": "dataset",
                    "status": "active",
                    "visibility": "public",
                    "language": ["en"],
                    "tags": ["cultural-heritage", "unesco", "world-heritage", "open-data"],
                }
            },
            "dataAccess": {
                "default": {
                    "name": "Normalized CSV",
                    "description": "UTF-8 CSV generated from the official XLSX.",
                    "format": "text/csv",
                    "accessURL": str(CSV_PATH.resolve()),
                    "sourceURL": UNESCO_XLSX_URL,
                }
            },
            "dataContract": {
                "id": "unesco-world-heritage-tabular-contract",
                "version": "1.0.0",
                "schema": {
                    "type": "tabular",
                    "rowCountAtGeneration": int(len(frame)),
                    "fields": fields,
                },
            },
            "license": {
                "name": "UNESCO/WHC syndication terms apply",
                "url": "https://whc.unesco.org/en/syndication/",
                "note": "Review UNESCO/WHC terms before republication.",
            },
        },
    }


def validate_with_sdk(path: Path) -> dict[str, Any]:
    command = ["open-data-products", "validate", str(path), "--json"]
    try:
        process = subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return {
            "executed": False,
            "valid": False,
            "error": "No se encontró el comando 'open-data-products'. Instala el paquete en el entorno activo.",
            "command": command,
        }
    stdout = process.stdout.strip()
    stderr = process.stderr.strip()
    try:
        parsed_stdout: Any = json.loads(stdout) if stdout else None
    except json.JSONDecodeError:
        parsed_stdout = stdout
    return {
        "executed": True,
        "valid": process.returncode == 0,
        "exitCode": process.returncode,
        "command": command,
        "stdout": parsed_stdout,
        "stderr": stderr or None,
    }


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print("1/6 Descargando el XLSX oficial de UNESCO...")
    xlsx_bytes = download_unesco_xlsx()
    print("2/6 Leyendo y normalizando el dataset...")
    raw_frame = read_unesco_dataset(xlsx_bytes)
    frame = normalize_dataframe(raw_frame)
    print(f"    Filas: {len(frame)} | Columnas: {len(frame.columns)}")
    frame.to_csv(CSV_PATH, index=False, encoding="utf-8")
    print("3/6 Infiriendo el esquema...")
    fields = build_fields(frame)
    print("4/6 Guardando el perfil técnico...")
    save_json(build_profile(frame, fields), PROFILE_PATH)
    print("5/6 Generando la especificación ODPS JSON...")
    save_json(build_odps_candidate(frame, fields), ODPS_PATH)
    print("6/6 Validando con open-data-products...")
    validation = validate_with_sdk(ODPS_PATH)
    save_json(validation, VALIDATION_PATH)
    print("\nArchivos generados:")
    print(f"  Dataset:    {CSV_PATH.resolve()}")
    print(f"  Perfil:     {PROFILE_PATH.resolve()}")
    print(f"  ODPS:       {ODPS_PATH.resolve()}")
    print(f"  Validación: {VALIDATION_PATH.resolve()}")
    if validation.get("valid"):
        print("\nResultado: la especificación es válida.")
        return 0
    print("\nResultado: la especificación no ha superado la validación.")
    print("Revisa output/unesco_odps_validation.json.")
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except requests.RequestException as error:
        print(f"\nError de descarga: {error}", file=sys.stderr)
        raise SystemExit(1)
    except Exception as error:
        print(f"\nError: {type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
