#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


SCHEMA_URL = "https://opendataproducts.org/v4.1/schema/odps.json"

ALLOWED_VISIBILITY = {
    "private",
    "invitation",
    "organisation",
    "dataspace",
    "public",
}

ALLOWED_STATUS = {
    "announcement",
    "draft",
    "development",
    "testing",
    "acceptance",
    "production",
    "sunset",
    "retired",
}

ALLOWED_TYPES = {
    "raw data",
    "derived data",
    "dataset",
    "reports",
    "analytic view",
    "3D visualisation",
    "algorithm",
    "decision support",
    "automated decision-making",
    "data-enhanced product",
    "data-driven service",
    "data-enabled performance",
    "bi-directional",
}

OPTIONAL_SECTIONS = (
    "contract",
    "SLA",
    "dataQuality",
    "pricingPlans",
    "license",
    "dataAccess",
    "dataHolder",
    "paymentGateways",
    "productStrategy",
)


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"No existe el archivo: {path.resolve()}")

    data = json.loads(path.read_text(encoding="utf-8-sig"))

    if not isinstance(data, dict):
        raise ValueError("La raíz del JSON debe ser un objeto.")

    return data


def save_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def recursive_find(node: Any, aliases: set[str]) -> Any:
    wanted = {alias.lower() for alias in aliases}

    if isinstance(node, dict):
        for key, value in node.items():
            if str(key).lower() in wanted and value not in (None, "", [], {}):
                return value

        for value in node.values():
            result = recursive_find(value, aliases)
            if result not in (None, "", [], {}):
                return result

    elif isinstance(node, list):
        for value in node:
            result = recursive_find(value, aliases)
            if result not in (None, "", [], {}):
                return result

    return None


def load_decisions(path: Path | None) -> dict[str, bool]:
    defaults = {
        "details": True,
        "useCases": True,
        **{section: True for section in OPTIONAL_SECTIONS},
    }

    if path is None:
        return defaults

    supplied = load_json(path)

    for key, value in supplied.items():
        if key in defaults:
            defaults[key] = bool(value)

    return defaults


def load_metadata(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    return load_json(path)


def build_details(
    args: argparse.Namespace,
    source: dict[str, Any],
    metadata: dict[str, Any],
) -> dict[str, Any]:
    metadata_details = metadata.get("details", {})
    if not isinstance(metadata_details, dict):
        metadata_details = {}

    details: dict[str, Any] = {
        "name": args.name or metadata_details.get("name"),
        "productID": args.product_id or metadata_details.get("productID"),
        "visibility": args.visibility or metadata_details.get("visibility"),
        "status": args.status or metadata_details.get("status"),
        "type": args.product_type or metadata_details.get("type"),
    }

    description = (
        args.description
        or metadata_details.get("description")
        or recursive_find(source, {"description", "summary"})
    )

    value_proposition = (
        args.value_proposition
        or metadata_details.get("valueProposition")
        or recursive_find(source, {"valueProposition", "value_proposition"})
    )

    if description:
        details["description"] = str(description)

    if value_proposition:
        details["valueProposition"] = str(value_proposition)

    for optional_key in (
        "created",
        "updated",
        "categories",
        "standards",
        "tags",
        "productVersion",
        "versionNotes",
        "issues",
        "contentSample",
        "logoURL",
        "outputFileFormats",
        "brandSlogan",
        "recommendedDataProducts",
    ):
        if optional_key in metadata_details:
            details[optional_key] = metadata_details[optional_key]

    return details


def validate_mandatory_values(details: dict[str, Any]) -> None:
    mandatory = (
        "name",
        "productID",
        "visibility",
        "status",
        "type",
    )

    missing = [
        key for key in mandatory
        if details.get(key) in (None, "")
    ]

    if missing:
        raise ValueError(
            "Faltan campos obligatorios de details: "
            + ", ".join(missing)
        )

    if details["visibility"] not in ALLOWED_VISIBILITY:
        raise ValueError(
            f"visibility no permitido: {details['visibility']!r}"
        )

    if details["status"] not in ALLOWED_STATUS:
        raise ValueError(
            f"status no permitido: {details['status']!r}"
        )

    if details["type"] not in ALLOWED_TYPES:
        raise ValueError(
            f"type no permitido: {details['type']!r}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Genera una instancia ODPS 4.1 válida en estructura."
    )

    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--decisions", type=Path)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--language", default="es")
    parser.add_argument("--name")
    parser.add_argument("--product-id")
    parser.add_argument("--visibility", choices=sorted(ALLOWED_VISIBILITY))
    parser.add_argument("--status", choices=sorted(ALLOWED_STATUS))
    parser.add_argument(
        "--type",
        dest="product_type",
        choices=sorted(ALLOWED_TYPES),
    )
    parser.add_argument("--description")
    parser.add_argument("--value-proposition")

    args = parser.parse_args()

    source = load_json(args.input)
    decisions = load_decisions(args.decisions)
    metadata = load_metadata(args.metadata)

    if not decisions.get("details", True):
        raise ValueError(
            "No puede generarse ODPS: details es obligatorio."
        )

    details = build_details(args, source, metadata)
    validate_mandatory_values(details)

    product: dict[str, Any] = {
        "details": {
            args.language: details,
        }
    }

    omitted: list[str] = []
    included: list[str] = ["details"]

    use_cases = metadata.get("useCases")
    if decisions.get("useCases", True):
        if use_cases not in (None, "", [], {}):
            product["details"][args.language]["useCases"] = use_cases
            included.append("details.<idioma>.useCases")
        else:
            omitted.append("details.<idioma>.useCases")

    for section in OPTIONAL_SECTIONS:
        if not decisions.get(section, True):
            continue

        value = metadata.get(section)

        if value not in (None, "", [], {}):
            product[section] = value
            included.append(section)
        else:
            omitted.append(section)

    document = {
        "schema": SCHEMA_URL,
        "version": "v4.1",
        "product": product,
    }

    save_json(document, args.output)

    report_path = args.output.with_name(
        args.output.stem + "_generation_report.json"
    )

    report = {
        "sourceIntermediate": str(args.input.resolve()),
        "metadataSource": (
            str(args.metadata.resolve())
            if args.metadata is not None
            else None
        ),
        "generatedODPS": str(args.output.resolve()),
        "includedSections": included,
        "omittedSections": omitted,
        "mandatoryFieldsChecked": [
            "schema",
            "version",
            "product",
            f"product.details.{args.language}.name",
            f"product.details.{args.language}.productID",
            f"product.details.{args.language}.visibility",
            f"product.details.{args.language}.status",
            f"product.details.{args.language}.type",
        ],
        "warning": (
            "Los bloques opcionales solo se incluyen desde --metadata. "
            "No se copian automáticamente desde datos tabulares para evitar "
            "crear estructuras ODPS incorrectas."
        ),
    }

    save_json(report, report_path)

    print(f"ODPS creado: {args.output.resolve()}")
    print(f"Informe de generación: {report_path.resolve()}")

    if omitted:
        print("Secciones omitidas: " + ", ".join(omitted))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
