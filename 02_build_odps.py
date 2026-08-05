#!/usr/bin/env python3
"""
02_build_odps.py

Convierte un JSON intermedio en una instancia ODPS 4.1.

Uso:

python .\02_build_odps.py `
  .\data_dst\unesco\ich001_full_information.json `
  .\data_dst\unesco\ich001_dataproduct.json `
  --decisions .\decisions.json `
  --name "Patrimonio cultural inmaterial UNESCO" `
  --product-id "unesco-ich-001" `
  --visibility public `
  --status draft `
  --type dataset `
  --description "Listado de elementos de patrimonio cultural inmaterial de UNESCO."
"""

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

OPTIONAL_COMPONENTS = (
    "dataHolder",
    "dataAccess",
    "dataQuality",
    "SLA",
    "license",
    "contract",
    "productStrategy",
    "pricingPlans",
    "paymentGateways",
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genera una instancia ODPS 4.1 desde un JSON intermedio."
    )

    parser.add_argument(
        "input",
        type=Path,
        help="JSON intermedio generado por 01_normalize_input.py.",
    )

    parser.add_argument(
        "output",
        type=Path,
        help="Ruta del JSON ODPS de salida.",
    )

    parser.add_argument(
        "--decisions",
        type=Path,
        default=Path("decisions.json"),
        help="Archivo con las decisiones sobre bloques opcionales.",
    )

    parser.add_argument(
        "--language",
        default="es",
        help="Idioma ISO 639-1 para product.details. Por defecto: es.",
    )

    parser.add_argument("--name", required=True)
    parser.add_argument("--product-id", required=True)

    parser.add_argument(
        "--visibility",
        required=True,
        choices=sorted(ALLOWED_VISIBILITY),
    )

    parser.add_argument(
        "--status",
        required=True,
        choices=sorted(ALLOWED_STATUS),
    )

    parser.add_argument(
        "--type",
        dest="product_type",
        required=True,
        choices=sorted(ALLOWED_TYPES),
    )

    parser.add_argument("--description")
    parser.add_argument("--value-proposition")

    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"No existe el archivo: {path}")

    data = json.loads(path.read_text(encoding="utf-8-sig"))

    if not isinstance(data, dict):
        raise ValueError("La raíz del JSON debe ser un objeto.")

    return data


def save_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )


def recursive_find(node: Any, aliases: set[str]) -> Any:
    """
    Busca recursivamente la primera clave coincidente con contenido no vacío.
    """
    normalized_aliases = {alias.lower() for alias in aliases}

    if isinstance(node, dict):
        for key, value in node.items():
            if (
                str(key).lower() in normalized_aliases
                and value not in (None, "", [], {})
            ):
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


def load_decisions(path: Path) -> dict[str, bool]:
    defaults = {
        "details": True,
        "useCases": True,
        **{component: True for component in OPTIONAL_COMPONENTS},
    }

    if not path.is_file():
        return defaults

    supplied = load_json(path)

    for key, value in supplied.items():
        if key in defaults:
            defaults[key] = bool(value)

    return defaults


def build_details(
    args: argparse.Namespace,
    source: dict[str, Any],
) -> dict[str, Any]:
    details: dict[str, Any] = {
        "name": args.name,
        "productID": args.product_id,
        "visibility": args.visibility,
        "status": args.status,
        "type": args.product_type,
    }

    description = args.description or recursive_find(
        source,
        {"description", "summary"},
    )

    value_proposition = args.value_proposition or recursive_find(
        source,
        {"valueProposition", "value_proposition"},
    )

    if description:
        details["description"] = str(description)

    if value_proposition:
        details["valueProposition"] = str(value_proposition)

    return details


def add_optional_sections(
    product: dict[str, Any],
    source: dict[str, Any],
    decisions: dict[str, bool],
    language: str,
) -> list[str]:
    omitted: list[str] = []

    use_cases = recursive_find(
        source,
        {"useCases", "use_cases"},
    )

    if decisions.get("useCases", True):
        if use_cases not in (None, "", [], {}):
            product["details"][language]["useCases"] = use_cases
        else:
            omitted.append("details.<idioma>.useCases")

    for component in OPTIONAL_COMPONENTS:
        if not decisions.get(component, True):
            continue

        value = recursive_find(
            source,
            {component},
        )

        if value not in (None, "", [], {}):
            product[component] = value
        else:
            omitted.append(component)

    return omitted


def validate_required_before_write(
    document: dict[str, Any],
    language: str,
) -> None:
    required_root = {
        "schema",
        "version",
        "product",
    }

    missing_root = [
        key
        for key in required_root
        if key not in document
    ]

    if missing_root:
        raise ValueError(
            "Faltan campos obligatorios en la raíz: "
            + ", ".join(sorted(missing_root))
        )

    details = (
        document.get("product", {})
        .get("details", {})
        .get(language, {})
    )

    required_details = {
        "name",
        "productID",
        "visibility",
        "status",
        "type",
    }

    missing_details = [
        key
        for key in required_details
        if details.get(key) in (None, "")
    ]

    if missing_details:
        raise ValueError(
            f"Faltan campos obligatorios en product.details.{language}: "
            + ", ".join(sorted(missing_details))
        )


def main() -> int:
    args = parse_arguments()

    source = load_json(args.input)
    decisions = load_decisions(args.decisions)

    if not decisions.get("details", True):
        raise ValueError(
            "No puede generarse un ODPS válido porque details es obligatorio."
        )

    details = build_details(
        args,
        source,
    )

    product: dict[str, Any] = {
        "details": {
            args.language: details,
        }
    }

    omitted = add_optional_sections(
        product=product,
        source=source,
        decisions=decisions,
        language=args.language,
    )

    document = {
        "schema": SCHEMA_URL,
        "version": "v4.1",
        "product": product,
    }

    validate_required_before_write(
        document,
        args.language,
    )

    save_json(
        document,
        args.output,
    )

    generation_report = {
        "sourceIntermediate": str(args.input.resolve()),
        "generatedODPS": str(args.output.resolve()),
        "omittedBecauseUnavailable": omitted,
        "includedProductSections": sorted(product.keys()),
        "requiredFieldsChecked": {
            "root": [
                "schema",
                "version",
                "product",
            ],
            f"product.details.{args.language}": [
                "name",
                "productID",
                "visibility",
                "status",
                "type",
            ],
        },
        "warning": (
            "La validación estructural no garantiza que los metadatos "
            "de negocio sean verdaderos. Deben revisarse con una fuente "
            "autorizada o con el responsable del producto."
        ),
    }

    report_path = args.output.with_name(
        args.output.stem
        + "_generation_report.json"
    )

    save_json(
        generation_report,
        report_path,
    )

    print(f"ODPS creado: {args.output.resolve()}")
    print(f"Informe de generación: {report_path.resolve()}")

    if omitted:
        print(
            "Componentes opcionales omitidos: "
            + ", ".join(omitted)
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
