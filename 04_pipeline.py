#!/usr/bin/env python3
"""
04_pipeline.py

Ejecuta automáticamente:
1. 01_normalize_input.py
2. 02_build_odps.py
3. 03_validate_odps.py
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Sequence

ALLOWED_VISIBILITY = (
    "private", "invitation", "organisation", "dataspace", "public",
)

ALLOWED_STATUS = (
    "announcement", "draft", "development", "testing", "acceptance",
    "production", "sunset", "retired",
)

ALLOWED_TYPES = (
    "raw data", "derived data", "dataset", "reports", "analytic view",
    "3D visualisation", "algorithm", "decision support",
    "automated decision-making", "data-enhanced product",
    "data-driven service", "data-enabled performance", "bi-directional",
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Ejecuta el pipeline completo: entrada -> JSON intermedio "
            "-> ODPS -> validación."
        )
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--decisions", type=Path, default=Path("decisions.json"))
    parser.add_argument("--name", required=True)
    parser.add_argument("--product-id", required=True)
    parser.add_argument("--visibility", required=True, choices=ALLOWED_VISIBILITY)
    parser.add_argument("--status", required=True, choices=ALLOWED_STATUS)
    parser.add_argument("--type", dest="product_type", required=True, choices=ALLOWED_TYPES)
    parser.add_argument("--language", default="es")
    parser.add_argument("--description")
    parser.add_argument("--value-proposition")
    parser.add_argument("--schema")
    parser.add_argument("--base-name")
    parser.add_argument("--keep-going", action="store_true")
    return parser.parse_args()


def run_command(
    command: Sequence[str],
    step_name: str,
    allow_validation_failure: bool = False,
) -> int:
    print()
    print("=" * 80)
    print(step_name)
    print("=" * 80)
    print(" ".join(f'"{part}"' if " " in part else part for part in command))
    print()

    process = subprocess.run(list(command), check=False)

    if process.returncode == 0:
        print(f"\n{step_name}: OK")
        return 0

    if allow_validation_failure and process.returncode == 2:
        print(f"\n{step_name}: terminó con errores de validación.")
        return 2

    raise RuntimeError(f"{step_name} falló con código {process.returncode}.")


def ensure_script_exists(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"No se encontró el script requerido: {path.resolve()}")


def main() -> int:
    args = parse_arguments()
    script_dir = Path(__file__).resolve().parent

    normalize_script = script_dir / "01_normalize_input.py"
    build_script = script_dir / "02_build_odps.py"
    validate_script = script_dir / "03_validate_odps.py"

    ensure_script_exists(normalize_script)
    ensure_script_exists(build_script)
    ensure_script_exists(validate_script)

    if not args.input.is_file():
        raise FileNotFoundError(f"No existe el archivo de entrada: {args.input.resolve()}")

    if not args.decisions.is_file():
        raise FileNotFoundError(f"No existe decisions.json: {args.decisions.resolve()}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    base_name = args.base_name or args.input.stem

    full_information_path = args.output_dir / f"{base_name}_full_information.json"
    dataproduct_path = args.output_dir / f"{base_name}_dataproduct.json"
    validation_report_path = args.output_dir / f"{base_name}_validation_report.json"
    generation_report_path = dataproduct_path.with_name(
        dataproduct_path.stem + "_generation_report.json"
    )

    normalize_command = [
        sys.executable,
        str(normalize_script),
        str(args.input),
        str(full_information_path),
    ]
    run_command(normalize_command, "PASO 1/3 - Normalización")

    build_command = [
        sys.executable,
        str(build_script),
        str(full_information_path),
        str(dataproduct_path),
        "--decisions", str(args.decisions),
        "--name", args.name,
        "--product-id", args.product_id,
        "--visibility", args.visibility,
        "--status", args.status,
        "--type", args.product_type,
        "--language", args.language,
    ]

    if args.description:
        build_command.extend(["--description", args.description])
    if args.value_proposition:
        build_command.extend(["--value-proposition", args.value_proposition])

    run_command(build_command, "PASO 2/3 - Generación ODPS")

    validate_command = [
        sys.executable,
        str(validate_script),
        str(dataproduct_path),
        "--report", str(validation_report_path),
    ]

    if args.schema:
        validate_command.extend(["--schema", args.schema])

    validation_exit_code = run_command(
        validate_command,
        "PASO 3/3 - Validación ODPS",
        allow_validation_failure=True,
    )

    print()
    print("=" * 80)
    print("RESUMEN")
    print("=" * 80)
    print(f"Entrada:               {args.input.resolve()}")
    print(f"JSON intermedio:       {full_information_path.resolve()}")
    print(f"ODPS:                  {dataproduct_path.resolve()}")
    print(f"Informe generación:    {generation_report_path.resolve()}")
    print(f"Informe validación:    {validation_report_path.resolve()}")

    if validation_exit_code == 0:
        print("\nResultado final: ODPS válido.")
        return 0

    print("\nResultado final: ODPS generado, pero no válido.")
    return 0 if args.keep_going else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nProceso cancelado.", file=sys.stderr)
        raise SystemExit(130)
    except Exception as error:
        print(f"\nError: {type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
