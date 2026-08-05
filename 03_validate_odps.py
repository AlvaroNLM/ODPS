#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen


DEFAULT_SCHEMA_URL = "https://opendataproducts.org/v4.1/schema/odps.json"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def fetch_schema(source: str) -> dict[str, Any]:
    local = Path(source)

    if local.is_file():
        schema = load_json(local)
        if not isinstance(schema, dict):
            raise ValueError("El esquema local debe ser un objeto JSON.")
        return schema

    request = Request(
        source,
        headers={"User-Agent": "ODPS-validator/2.0"},
    )

    with urlopen(request, timeout=60) as response:
        schema = json.loads(response.read().decode("utf-8"))

    if not isinstance(schema, dict):
        raise ValueError("El esquema remoto debe ser un objeto JSON.")

    return schema


def jsonschema_validation(
    document: Any,
    schema: dict[str, Any],
) -> dict[str, Any]:
    try:
        from jsonschema import Draft202012Validator, FormatChecker
    except ImportError as exc:
        raise RuntimeError(
            "Falta jsonschema. Instala: "
            "python -m pip install jsonschema"
        ) from exc

    validator = Draft202012Validator(
        schema,
        format_checker=FormatChecker(),
    )

    errors: list[dict[str, str]] = []

    for error in sorted(
        validator.iter_errors(document),
        key=lambda item: list(item.absolute_path),
    ):
        path = "$"

        for part in error.absolute_path:
            if isinstance(part, int):
                path += f"[{part}]"
            else:
                path += f".{part}"

        errors.append(
            {
                "path": path,
                "validator": str(error.validator),
                "message": error.message,
            }
        )

    return {
        "valid": not errors,
        "errors": errors,
    }


def sdk_validation(path: Path) -> dict[str, Any]:
    command = [
        "open-data-products",
        "validate",
        str(path),
        "--json",
    ]

    try:
        process = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return {
            "executed": False,
            "valid": False,
            "error": (
                "No se encontró el comando open-data-products. "
                "Instala el paquete en el entorno activo."
            ),
            "command": command,
        }

    stdout = process.stdout.strip()

    try:
        parsed_stdout: Any = json.loads(stdout) if stdout else None
    except json.JSONDecodeError:
        parsed_stdout = stdout

    return {
        "executed": True,
        "valid": process.returncode == 0,
        "exitCode": process.returncode,
        "stdout": parsed_stdout,
        "stderr": process.stderr.strip() or None,
        "command": command,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Valida ODPS con JSON Schema y con el SDK."
    )

    parser.add_argument("document", type=Path)
    parser.add_argument(
        "--schema",
        default=DEFAULT_SCHEMA_URL,
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("validation_report.json"),
    )

    args = parser.parse_args()

    if not args.document.is_file():
        raise FileNotFoundError(
            f"No existe el ODPS: {args.document.resolve()}"
        )

    document = load_json(args.document)
    schema = fetch_schema(args.schema)

    schema_result = jsonschema_validation(document, schema)
    sdk_result = sdk_validation(args.document)

    report = {
        "document": str(args.document.resolve()),
        "schema": args.schema,
        "jsonSchemaValidation": schema_result,
        "sdkValidation": sdk_result,
        "allValid": (
            schema_result["valid"]
            and sdk_result["valid"]
        ),
    }

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        "JSON Schema: "
        + ("VÁLIDO" if schema_result["valid"] else "NO VÁLIDO")
    )

    print(
        "SDK: "
        + ("VÁLIDO" if sdk_result["valid"] else "NO VÁLIDO")
    )

    if not schema_result["valid"]:
        for error in schema_result["errors"][:30]:
            print(
                f"- {error['path']} "
                f"[{error['validator']}]: "
                f"{error['message']}"
            )

    if sdk_result.get("stderr"):
        print(f"SDK stderr: {sdk_result['stderr']}")

    print(f"Informe: {args.report.resolve()}")

    return 0 if report["allValid"] else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(
            f"Error: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        raise SystemExit(1)
