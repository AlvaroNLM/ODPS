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


def normalize_language_value(value: Any, language: str) -> dict[str, str]:
    """
    ODPS utiliza objetos por idioma en campos como name y description.

    Ejemplos:
        "Descarga XLSX" -> {"es": "Descarga XLSX"}
        {"en": "XLSX download"} -> se conserva
    """
    if isinstance(value, dict):
        return {
            str(key): str(item)
            for key, item in value.items()
            if item not in (None, "")
        }

    if value in (None, ""):
        return {}

    return {language: str(value)}


def normalize_data_access_item(
    item: Any,
    language: str,
) -> dict[str, Any] | None:
    """
    Normaliza un acceso individual al formato DataAccessItem de ODPS.
    """
    if not isinstance(item, dict):
        return None

    normalized = dict(item)

    if "name" in normalized:
        normalized["name"] = normalize_language_value(
            normalized["name"],
            language,
        )

    if "description" in normalized:
        normalized["description"] = normalize_language_value(
            normalized["description"],
            language,
        )

    # Alias habituales.
    if "url" in normalized and "accessURL" not in normalized:
        normalized["accessURL"] = normalized.pop("url")

    if "documentation" in normalized and "documentationURL" not in normalized:
        normalized["documentationURL"] = normalized.pop("documentation")

    if "auth" in normalized and "authenticationMethod" not in normalized:
        normalized["authenticationMethod"] = normalized.pop("auth")

    return normalized


def normalize_data_access(
    value: Any,
    language: str,
) -> list[dict[str, Any]] | None:
    """Normaliza dataAccess como el array exigido por ODPS 4.1."""
    if value in (None, "", [], {}):
        return None

    if isinstance(value, list):
        result = [
            normalize_data_access_item(item, language)
            for item in value
        ]

        return [
            item
            for item in result
            if item is not None
        ] or None

    if isinstance(value, dict):
        # Admite también el formato incorrecto anterior:
        # {"default": {...}}
        if "default" in value:
            item = normalize_data_access_item(
                value["default"],
                language,
            )
            return [item] if item else None

        item = normalize_data_access_item(
            value,
            language,
        )
        return [item] if item else None

    return None

def normalize_data_holder(value: Any) -> dict[str, Any] | None:
    if value in (None, "", [], {}):
        return None

    if isinstance(value, list):
        value = value[0] if value else None

    if not isinstance(value, dict):
        return None

    normalized = dict(value)

    if "name" in normalized and "legalName" not in normalized:
        normalized["legalName"] = normalized.pop("name")

    if "website" in normalized and "URL" not in normalized:
        normalized["URL"] = normalized.pop("website")

    return normalized


def normalize_contract(value: Any) -> dict[str, Any] | None:
    if value in (None, "", [], {}):
        return None

    if isinstance(value, list):
        value = value[0] if value else None

    return dict(value) if isinstance(value, dict) else None


def normalize_object_section(value: Any) -> dict[str, Any] | None:
    if value in (None, "", [], {}):
        return None

    if isinstance(value, list):
        if not value:
            return None
        if len(value) == 1 and isinstance(value[0], dict):
            return dict(value[0])
        return {"items": value}

    return dict(value) if isinstance(value, dict) else None


def normalize_section(
    section: str,
    value: Any,
    language: str,
) -> Any:
    if section == "dataAccess":
        return normalize_data_access(value, language)

    if section == "dataHolder":
        return normalize_data_holder(value)

    if section == "contract":
        return normalize_contract(value)

    if section in {
        "SLA",
        "dataQuality",
        "pricingPlans",
        "license",
        "paymentGateways",
        "productStrategy",
    }:
        return normalize_object_section(value)

    return value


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
        key
        for key in mandatory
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
        description=(
            "Genera una instancia ODPS 4.1 y normaliza automáticamente "
            "los bloques opcionales más habituales."
        )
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

    details = build_details(
        args,
        source,
        metadata,
    )

    validate_mandatory_values(details)

    product: dict[str, Any] = {
        "details": {
            args.language: details,
        }
    }

    omitted: list[str] = []
    included: list[str] = ["details"]
    transformations: list[dict[str, str]] = []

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

        # Prioridad:
        # 1. metadata explícita
        # 2. búsqueda en el JSON intermedio
        raw_value = metadata.get(section)

        if raw_value in (None, "", [], {}):
            raw_value = recursive_find(source, {section})

        normalized_value = normalize_section(
            section,
            raw_value,
            args.language,
        )

        if normalized_value not in (None, "", [], {}):
            product[section] = normalized_value
            included.append(section)

            if raw_value != normalized_value:
                transformations.append(
                    {
                        "section": section,
                        "action": "normalized_to_odps_structure",
                    }
                )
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
        "transformations": transformations,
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
            "El script normaliza estructuras, pero la validación final sigue "
            "siendo responsabilidad de 03_validate_odps.py."
        ),
    }

    save_json(report, report_path)

    print(f"ODPS creado: {args.output.resolve()}")
    print(f"Informe de generación: {report_path.resolve()}")

    if transformations:
        print(
            "Secciones normalizadas: "
            + ", ".join(
                item["section"]
                for item in transformations
            )
        )

    if omitted:
        print(
            "Secciones omitidas: "
            + ", ".join(omitted)
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
