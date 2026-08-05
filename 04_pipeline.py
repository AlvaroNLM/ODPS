#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Sequence


def run_step(
    command: Sequence[str],
    title: str,
    allow_code_2: bool = False,
) -> int:
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)
    print(" ".join(f'"{part}"' if " " in part else part for part in command))
    print()

    process = subprocess.run(
        list(command),
        check=False,
    )

    if process.returncode == 0:
        print(f"{title}: OK")
        return 0

    if allow_code_2 and process.returncode == 2:
        print(f"{title}: terminó con errores de validación.")
        return 2

    raise RuntimeError(
        f"{title} falló con código {process.returncode}."
    )


def require_file(path: Path, label: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(
            f"No existe {label}: {path.resolve()}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Ejecuta normalización, generación ODPS y validación."
        )
    )

    parser.add_argument("input", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--decisions", type=Path)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--name", required=True)
    parser.add_argument("--product-id", required=True)
    parser.add_argument("--visibility", required=True)
    parser.add_argument("--status", required=True)
    parser.add_argument("--type", dest="product_type", required=True)
    parser.add_argument("--language", default="es")
    parser.add_argument("--description")
    parser.add_argument("--value-proposition")
    parser.add_argument("--schema")
    parser.add_argument("--base-name")

    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    script_01 = script_dir / "01_normalize_input.py"
    script_02 = script_dir / "02_build_odps.py"
    script_03 = script_dir / "03_validate_odps.py"

    require_file(script_01, "01_normalize_input.py")
    require_file(script_02, "02_build_odps.py")
    require_file(script_03, "03_validate_odps.py")
    require_file(args.input, "la entrada")

    if args.decisions is not None:
        require_file(args.decisions, "decisions.json")

    if args.metadata is not None:
        require_file(args.metadata, "metadata.json")

    args.output_dir.mkdir(parents=True, exist_ok=True)

    base_name = args.base_name or args.input.stem

    intermediate = (
        args.output_dir
        / f"{base_name}_full_information.json"
    )

    dataproduct = (
        args.output_dir
        / f"{base_name}_dataproduct.json"
    )

    validation_report = (
        args.output_dir
        / f"{base_name}_validation_report.json"
    )

    command_01 = [
        sys.executable,
        str(script_01),
        str(args.input),
        str(intermediate),
    ]

    run_step(
        command_01,
        "PASO 1/3 - Normalización",
    )

    command_02 = [
        sys.executable,
        str(script_02),
        str(intermediate),
        str(dataproduct),
        "--name",
        args.name,
        "--product-id",
        args.product_id,
        "--visibility",
        args.visibility,
        "--status",
        args.status,
        "--type",
        args.product_type,
        "--language",
        args.language,
    ]

    if args.decisions is not None:
        command_02.extend(
            ["--decisions", str(args.decisions)]
        )

    if args.metadata is not None:
        command_02.extend(
            ["--metadata", str(args.metadata)]
        )

    if args.description:
        command_02.extend(
            ["--description", args.description]
        )

    if args.value_proposition:
        command_02.extend(
            ["--value-proposition", args.value_proposition]
        )

    run_step(
        command_02,
        "PASO 2/3 - Generación ODPS",
    )

    command_03 = [
        sys.executable,
        str(script_03),
        str(dataproduct),
        "--report",
        str(validation_report),
    ]

    if args.schema:
        command_03.extend(
            ["--schema", args.schema]
        )

    validation_code = run_step(
        command_03,
        "PASO 3/3 - Validación",
        allow_code_2=True,
    )

    generation_report = dataproduct.with_name(
        dataproduct.stem + "_generation_report.json"
    )

    print()
    print("=" * 80)
    print("ARCHIVOS")
    print("=" * 80)
    print(f"Intermedio: {intermediate.resolve()}")
    print(f"ODPS: {dataproduct.resolve()}")
    print(f"Generación: {generation_report.resolve()}")
    print(f"Validación: {validation_report.resolve()}")

    if validation_code == 0:
        print("\nResultado final: ODPS válido.")
        return 0

    print("\nResultado final: ODPS generado, pero no válido.")
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Proceso cancelado.", file=sys.stderr)
        raise SystemExit(130)
    except Exception as error:
        print(
            f"Error: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        raise SystemExit(1)
