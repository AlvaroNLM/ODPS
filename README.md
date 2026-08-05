# Pipeline ODPS v2

## Instalación

```powershell
python -m pip install -r .\requirements.txt
```

## Ejecución completa

```powershell
python .\04_pipeline.py `
  .\data_src\unesco\ich001.xlsx `
  .\data_dst\unesco `
  --decisions .\decisions.json `
  --metadata .\metadata.example.json `
  --name "Patrimonio cultural inmaterial UNESCO" `
  --product-id "unesco-ich-001" `
  --visibility public `
  --status draft `
  --type dataset `
  --description "Listado de elementos de patrimonio cultural inmaterial de UNESCO."
```

python .\04_pipeline.py .\data_src\unesco\ich001.xlsx .\data_dst\unesco --decisions .\decisions.json --metadata .\metadata.example.json --name "Patrimonio cultural inmaterial UNESCO" --product-id "unesco-ich-001" --visibility public --status draft --type dataset --description "Listado de elementos de patrimonio cultural inmaterial de UNESCO."

## Notas

- `01_normalize_input.py` extrae el contenido de formatos habituales.
- `02_build_odps.py` genera un ODPS mínimo y añade secciones opcionales
  solamente desde `--metadata`, porque un Excel no contiene por sí solo
  información fiable sobre titular, licencia, SLA o contrato.
- `03_validate_odps.py` valida contra JSON Schema y contra el SDK.
- `04_pipeline.py` ejecuta los tres pasos.
- La validación garantiza estructura, no veracidad jurídica o de negocio.
