#!/usr/bin/env python3
"""
Lee un documento ODPS en formato JSON, lo valida y muestra:

- Tipo de especificación detectado.
- Información general del producto.
- Especificación completa.
- Contrato de datos.
- Esquemas de datasets encontrados.
- Campos o columnas del dataset.
- Métodos de acceso.
- Referencias externas.

Instalación:
    python -m pip install open-data-products

Uso:
    python inspect_dataset.py producto.json

Salida JSON:
    python inspect_dataset.py producto.json --json

Guardar el informe:
    python inspect_dataset.py producto.json --output informe.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from open_data_products import (
    detect_document,
    explain_document,
    load_document,
    resolve_references,
    validate_document,
)


SCHEMA_KEYS = {
    "schema",
    "schemas",
    "spec",
    "specification",
    "fields",
    "columns",
    "properties",
    "dataContract",
    "dataContracts",
    "contract",
    "contracts",
}


def parse_arguments() -> argparse.Namespace:
    """Procesa los argumentos de la línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Inspecciona una especificación ODPS en JSON y extrae "
            "la definición de sus datasets."
        )
    )

    parser.add_argument(
        "file",
        type=Path,
        help="Ruta al archivo ODPS JSON.",
    )

    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Imprime todo el resultado como JSON.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        help="Guarda el informe completo en un archivo JSON.",
    )

    parser.add_argument(
        "--no-full-document",
        action="store_true",
        help="No incluye el documento ODPS completo en el informe.",
    )

    return parser.parse_args()


def load_raw_json(file_path: Path) -> dict[str, Any]:
    """
    Lee el JSON original.

    Esta copia se conserva para asegurar que el informe pueda incluir
    absolutamente todos los campos del documento de entrada.
    """
    try:
        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError as error:
        raise ValueError(f"No existe el archivo: {file_path}") from error
    except PermissionError as error:
        raise ValueError(
            f"No tienes permisos para leer el archivo: {file_path}"
        ) from error
    except json.JSONDecodeError as error:
        raise ValueError(
            "El archivo no contiene un JSON válido. "
            f"Error en línea {error.lineno}, columna {error.colno}: "
            f"{error.msg}"
        ) from error

    if not isinstance(data, dict):
        raise ValueError(
            "El documento ODPS debe tener un objeto JSON en la raíz."
        )

    return data


def to_serializable(value: Any) -> Any:
    """
    Convierte objetos del SDK, dataclasses y otras estructuras
    en valores compatibles con JSON.
    """
    if value is None:
        return None

    if isinstance(value, (str, int, float, bool)):
        return value

    if isinstance(value, Path):
        return str(value)

    if isinstance(value, dict):
        return {
            str(key): to_serializable(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple, set)):
        return [to_serializable(item) for item in value]

    if hasattr(value, "to_dict") and callable(value.to_dict):
        return to_serializable(value.to_dict())

    if hasattr(value, "__dict__"):
        return {
            key: to_serializable(item)
            for key, item in vars(value).items()
            if not key.startswith("_")
        }

    return str(value)


def get_first(
    data: dict[str, Any],
    *keys: str,
    default: Any = None,
) -> Any:
    """Obtiene el primer campo presente entre varias alternativas."""
    for key in keys:
        if key in data:
            return data[key]

    return default


def find_product_container(
    document: dict[str, Any],
) -> dict[str, Any]:
    """
    Localiza el objeto principal del producto.

    Admite distintas estructuras que pueden encontrarse según
    la versión o procedencia del documento.
    """
    candidates = (
        "product",
        "dataProduct",
        "data_product",
        "productDetails",
    )

    for key in candidates:
        value = document.get(key)

        if isinstance(value, dict):
            return value

    return document


def select_language(value: Any, language: str = "es") -> Any:
    """
    Selecciona un texto traducido.

    Prioridad:
    1. Idioma solicitado.
    2. Inglés.
    3. Primer valor disponible.
    """
    if not isinstance(value, dict):
        return value

    if language in value:
        return value[language]

    if "en" in value:
        return value["en"]

    if value:
        return next(iter(value.values()))

    return None


def extract_product_details(
    document: dict[str, Any],
) -> dict[str, Any]:
    """Extrae un resumen de la información principal del producto."""
    product = find_product_container(document)

    details = get_first(
        product,
        "details",
        "productDetails",
        "metadata",
        default=product,
    )

    if not isinstance(details, dict):
        details = product

    # Algunas versiones almacenan los detalles por idioma.
    if "en" in details and isinstance(details["en"], dict):
        details = details["en"]
    elif "es" in details and isinstance(details["es"], dict):
        details = details["es"]

    return {
        "id": get_first(
            details,
            "productID",
            "productId",
            "product_id",
            "id",
        ),
        "name": select_language(
            get_first(details, "name", "title")
        ),
        "description": select_language(
            get_first(details, "description", "valueProposition")
        ),
        "type": get_first(
            details,
            "type",
            "productType",
            "kind",
        ),
        "status": get_first(
            details,
            "status",
            "lifecycleStatus",
        ),
        "version": get_first(
            details,
            "productVersion",
            "version",
        ),
        "visibility": get_first(
            details,
            "visibility",
            "accessLevel",
        ),
        "tags": get_first(
            details,
            "tags",
            "keywords",
            default=[],
        ),
    }


def recursive_schema_search(
    node: Any,
    path: str = "$",
) -> list[dict[str, Any]]:
    """
    Busca recursivamente estructuras relacionadas con esquemas.

    No depende de una única versión de ODPS. Conserva la ruta JSON
    exacta en la que se encontró cada objeto.
    """
    findings: list[dict[str, Any]] = []

    if isinstance(node, dict):
        for key, value in node.items():
            current_path = f"{path}.{key}"

            if key in SCHEMA_KEYS:
                findings.append(
                    {
                        "path": current_path,
                        "key": key,
                        "value": value,
                    }
                )

            findings.extend(
                recursive_schema_search(value, current_path)
            )

    elif isinstance(node, list):
        for index, value in enumerate(node):
            findings.extend(
                recursive_schema_search(
                    value,
                    f"{path}[{index}]",
                )
            )

    return findings


def looks_like_field(field: Any) -> bool:
    """Indica si un objeto parece describir una columna o campo."""
    if not isinstance(field, dict):
        return False

    field_keys = set(field.keys())

    return bool(
        field_keys.intersection(
            {
                "name",
                "field",
                "column",
                "id",
                "type",
                "dataType",
                "data_type",
                "format",
            }
        )
    )


def normalize_field(
    field: dict[str, Any],
    path: str,
) -> dict[str, Any]:
    """Normaliza una columna sin descartar el objeto original."""
    return {
        "path": path,
        "name": get_first(
            field,
            "name",
            "field",
            "column",
            "id",
        ),
        "dataType": get_first(
            field,
            "dataType",
            "data_type",
            "type",
            "format",
        ),
        "description": select_language(
            get_first(
                field,
                "description",
                "title",
                "label",
            )
        ),
        "required": get_first(
            field,
            "required",
            "mandatory",
            "nullable",
        ),
        "classification": get_first(
            field,
            "classification",
            "sensitivity",
            "dataClassification",
        ),
        "original": field,
    }


def extract_fields(
    node: Any,
    path: str = "$",
) -> list[dict[str, Any]]:
    """
    Busca columnas en varias representaciones habituales:

    - fields: [...]
    - columns: [...]
    - properties: {...}
    - schema.fields: [...]
    - specification.properties: {...}
    """
    fields: list[dict[str, Any]] = []

    if isinstance(node, dict):
        for key, value in node.items():
            current_path = f"{path}.{key}"

            if key in {"fields", "columns"} and isinstance(value, list):
                for index, field in enumerate(value):
                    if looks_like_field(field):
                        fields.append(
                            normalize_field(
                                field,
                                f"{current_path}[{index}]",
                            )
                        )

            elif key == "properties" and isinstance(value, dict):
                for field_name, definition in value.items():
                    property_path = (
                        f"{current_path}.{field_name}"
                    )

                    if isinstance(definition, dict):
                        complete_definition = {
                            "name": field_name,
                            **definition,
                        }
                    else:
                        complete_definition = {
                            "name": field_name,
                            "definition": definition,
                        }

                    fields.append(
                        normalize_field(
                            complete_definition,
                            property_path,
                        )
                    )

            fields.extend(
                extract_fields(value, current_path)
            )

    elif isinstance(node, list):
        for index, value in enumerate(node):
            fields.extend(
                extract_fields(
                    value,
                    f"{path}[{index}]",
                )
            )

    return remove_duplicate_fields(fields)


def remove_duplicate_fields(
    fields: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Elimina duplicados exactos producidos por recorridos anidados."""
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()

    for field in fields:
        identity = json.dumps(
            {
                "path": field.get("path"),
                "name": field.get("name"),
                "dataType": field.get("dataType"),
            },
            sort_keys=True,
            ensure_ascii=False,
            default=str,
        )

        if identity not in seen:
            seen.add(identity)
            unique.append(field)

    return unique


def extract_access_methods(
    document: dict[str, Any],
) -> list[dict[str, Any]]:
    """Busca métodos de acceso, URLs y puertos de salida."""
    access_keys = {
        "dataAccess",
        "access",
        "accessMethods",
        "outputPorts",
        "outputPort",
        "distribution",
        "distributions",
    }

    results: list[dict[str, Any]] = []

    def walk(node: Any, path: str = "$") -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                current_path = f"{path}.{key}"

                if key in access_keys:
                    results.append(
                        {
                            "path": current_path,
                            "value": value,
                        }
                    )

                walk(value, current_path)

        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{path}[{index}]")

    walk(document)
    return results


def build_validation_report(
    document_path: Path,
    sdk_document: Any,
) -> dict[str, Any]:
    """Ejecuta la validación del SDK y devuelve un resultado serializable."""
    try:
        result = validate_document(
            sdk_document,
            path=str(document_path),
        )

        return to_serializable(result)

    except Exception as error:
        return {
            "valid": False,
            "errors": [str(error)],
            "exceptionType": type(error).__name__,
        }


def build_explanation(
    document_path: Path,
    sdk_document: Any,
) -> Any:
    """Obtiene la explicación resumida producida por el SDK."""
    try:
        return to_serializable(
            explain_document(
                sdk_document,
                path=str(document_path),
            )
        )
    except Exception as error:
        return {
            "error": str(error),
            "exceptionType": type(error).__name__,
        }


def build_reference_report(
    document_path: Path,
    sdk_document: Any,
) -> list[Any]:
    """Resuelve las referencias declaradas en el documento."""
    try:
        references = resolve_references(
            sdk_document,
            path=str(document_path),
        )

        return [
            to_serializable(reference)
            for reference in references
        ]

    except Exception as error:
        return [
            {
                "error": str(error),
                "exceptionType": type(error).__name__,
            }
        ]


def build_report(
    document_path: Path,
    include_full_document: bool = True,
) -> dict[str, Any]:
    """Construye el informe completo del documento ODPS."""
    raw_document = load_raw_json(document_path)

    try:
        sdk_document = load_document(document_path)
    except Exception as error:
        raise ValueError(
            "El SDK no pudo cargar el documento. "
            f"{type(error).__name__}: {error}"
        ) from error

    try:
        specification, kind = detect_document(sdk_document)
    except Exception as error:
        specification = None
        kind = None
        detection_error = {
            "message": str(error),
            "exceptionType": type(error).__name__,
        }
    else:
        detection_error = None

    report: dict[str, Any] = {
        "source": {
            "file": str(document_path.resolve()),
            "format": "json",
            "sizeBytes": document_path.stat().st_size,
        },
        "detection": {
            "specification": specification,
            "kind": kind,
            "error": detection_error,
        },
        "validation": build_validation_report(
            document_path,
            sdk_document,
        ),
        "sdkExplanation": build_explanation(
            document_path,
            sdk_document,
        ),
        "product": extract_product_details(raw_document),
        "datasetSpecification": {
            "fields": extract_fields(raw_document),
            "schemaLocations": recursive_schema_search(
                raw_document
            ),
            "accessMethods": extract_access_methods(
                raw_document
            ),
        },
        "references": build_reference_report(
            document_path,
            sdk_document,
        ),
    }

    if include_full_document:
        # Se incluye exactamente el JSON leído, sin eliminar ningún campo.
        report["completeDocument"] = raw_document

    return report


def print_field_table(fields: list[dict[str, Any]]) -> None:
    """Imprime las columnas del dataset en formato legible."""
    if not fields:
        print("\nNo se encontraron columnas de dataset.")
        return

    print(f"\nCOLUMNAS ENCONTRADAS: {len(fields)}")
    print("-" * 100)

    for index, field in enumerate(fields, start=1):
        name = field.get("name") or "(sin nombre)"
        data_type = field.get("dataType") or "(sin tipo)"
        description = field.get("description") or ""
        path = field.get("path") or ""

        print(f"{index}. {name}")
        print(f"   Tipo: {data_type}")

        if description:
            print(f"   Descripción: {description}")

        print(f"   Ruta JSON: {path}")


def print_human_report(report: dict[str, Any]) -> None:
    """Imprime un resumen legible del informe."""
    detection = report["detection"]
    validation = report["validation"]
    product = report["product"]
    dataset = report["datasetSpecification"]

    print("=" * 100)
    print("INSPECCIÓN DE DATASET ODPS")
    print("=" * 100)

    print(f"Archivo: {report['source']['file']}")
    print(f"Formato: {report['source']['format']}")
    print(
        "Especificación detectada: "
        f"{detection.get('specification') or 'desconocida'}"
    )
    print(
        "Tipo de documento: "
        f"{detection.get('kind') or 'desconocido'}"
    )

    is_valid = validation.get("valid")

    if is_valid is True:
        print("Validación: válida")
    elif is_valid is False:
        print("Validación: no válida")
    else:
        print("Validación: resultado desconocido")

    errors = validation.get("errors") or []

    if errors:
        print("\nERRORES DE VALIDACIÓN")

        for error in errors:
            print(f"- {error}")

    warnings = validation.get("warnings") or []

    if warnings:
        print("\nADVERTENCIAS")

        for warning in warnings:
            print(f"- {warning}")

    print("\nPRODUCTO")
    print(f"ID: {product.get('id') or '(no indicado)'}")
    print(f"Nombre: {product.get('name') or '(no indicado)'}")
    print(f"Tipo: {product.get('type') or '(no indicado)'}")
    print(f"Estado: {product.get('status') or '(no indicado)'}")
    print(f"Versión: {product.get('version') or '(no indicada)'}")

    if product.get("description"):
        print(f"Descripción: {product['description']}")

    print_field_table(dataset["fields"])

    print(
        "\nUbicaciones relacionadas con esquemas: "
        f"{len(dataset['schemaLocations'])}"
    )

    for schema in dataset["schemaLocations"]:
        print(f"- {schema['path']}")

    print(
        "\nMétodos o secciones de acceso encontrados: "
        f"{len(dataset['accessMethods'])}"
    )

    for access in dataset["accessMethods"]:
        print(f"- {access['path']}")

    print(
        "\nReferencias externas encontradas: "
        f"{len(report['references'])}"
    )


def save_report(
    report: dict[str, Any],
    output_path: Path,
) -> None:
    """Guarda el informe completo en JSON UTF-8."""
    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

        file.write("\n")


def main() -> int:
    """Punto de entrada del programa."""
    arguments = parse_arguments()

    try:
        report = build_report(
            document_path=arguments.file,
            include_full_document=not arguments.no_full_document,
        )

        if arguments.json_output:
            print(
                json.dumps(
                    report,
                    ensure_ascii=False,
                    indent=2,
                    default=str,
                )
            )
        else:
            print_human_report(report)

        if arguments.output:
            save_report(report, arguments.output)
            print(
                f"\nInforme guardado en: "
                f"{arguments.output.resolve()}"
            )

        validation = report.get("validation", {})

        # Código 0 si es válido; código 2 si ODPS informa errores.
        if validation.get("valid") is False:
            return 2

        return 0

    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    except KeyboardInterrupt:
        print("\nOperación cancelada.", file=sys.stderr)
        return 130

    except Exception as error:
        print(
            f"Error inesperado ({type(error).__name__}): {error}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())