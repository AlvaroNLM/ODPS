# Ejecución en PowerShell

```powershell
python -m pip install -r .\requirements.txt

python .\01_normalize_input.py .\entrada.xlsx .\work\full_information.json

python .\02_build_odps.py .\work\full_information.json .\work\dataproduct.json `
  --decisions .\decisions.json `
  --name "Mi producto" `
  --product-id "producto-001" `
  --visibility public `
  --status draft `
  --type dataset

python .\03_validate_odps.py .\work\dataproduct.json `
  --report .\work\validation_report.json
```

La tercera etapa valida dos veces: contra el JSON Schema oficial y con el SDK.
`required` queda comprobado por JSON Schema. Esto garantiza estructura, no veracidad.


data_src/ -> 
* Enciclopedia Británica de uno de los enlaces que nos comentó Gustavo (le pongo en copia) bajando el zip: https://data.nls.uk/data/digitised-collections/encyclopaedia-britannica/
* UNESCO https://whc.unesco.org/en/list/?utm_source=chatgpt.com https://whc.unesco.org/en/list/xlsx/?utm_source=chatgpt.com
* https://data.unesco.org/explore/assets/ich001/export/
* Buscador: https://data.unesco.org/explore/?flg=en-us&refine.theme=Culture&utm_source=chatgpt.com&search=cultural+heritage

python .\04_pipeline.py `
    .\data_dst\unesco\ich001.xlsx `
    .\data_dst\unesco\

python .\04_pipeline.py .\data_src\unesco\ich001.xlsx .\data_dst\unesco\

python .\04_pipeline.py .\data_src\unesco\ich001.xlsx .\data_dst\unesco --decisions .\decisions.json --name "Patrimonio cultural inmaterial UNESCO"  --product-id "unesco-ich-001" --visibility public --status draft --type dataset --description "Listado de elementos de patrimonio cultural inmaterial de UNESCO."

python .\04_pipeline.py `
  .\data_src\unesco\ich001.xlsx `
  .\data_dst\unesco `
  --decisions .\decisions.json `
  --name "Patrimonio cultural inmaterial UNESCO" `
  --product-id "unesco-ich-001" `
  --visibility public `
  --status draft `
  --type dataset `
  --description "Listado de elementos de patrimonio cultural inmaterial de UNESCO."

01_normalize_input.py      # cualquier entrada -> JSON intermedio
02_build_odps.py           # JSON intermedio -> ODPS
03_validate_odps.py        # ODPS -> informe de validación
04_pipeline.py             # ejecuta 1+2+3 automáticamente
decisions.json

data_dst/
└── unesco/
    ├── ich001.json                    <- entrada (si ya era JSON)
    ├── ich001_full_information.json   <- salida del paso 1
    ├── ich001_dataproduct.json        <- salida del paso 2
    ├── ich001_validation_report.json  <- salida del paso 3
    └── ich001_generation_report.json  <- informe del paso 2 (NO dentro del ODPS)
