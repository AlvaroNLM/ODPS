https://opendataproducts.org/#standards

Ejecución

Mostrar un resumen legible:

python inspect_dataset.py producto.json

Mostrar toda la respuesta como JSON:

python inspect_dataset.py producto.json --json

Guardar el informe, incluida la especificación original completa:

python inspect_dataset.py producto.json --output especificacion_dataset.json

El programa conserva el documento original en completeDocument, por lo que no descarta información. Además, busca campos y esquemas recursivamente, evitando depender de una única ubicación rígida dentro de ODPS. El SDK oficial también expone detect_document, load_document, validate_document, explain_document y resolve_references para este tipo de inspección (https://raw.githubusercontent.com/Open-Data-Product-Initiative/odp-agent-sdk/main/docs/user/API.md) 



¿Qué aporta cada JSON?

JSON de entrada: es la especificación ODPS del producto de datos: descripción, propietario, contrato, acceso, SLA, campos, etc.
JSON de salida: contiene el resultado del procesamiento: validación, errores, campos encontrados y resúmenes. Puede incluir el JSON original, pero no es otra especificación necesaria.

Por tanto, el segundo JSON es opcional. Solo sirve como informe estructurado.

**UNESCO**

Qué aporta cada archivo

unesco_world_heritage.csv es el dataset físico descargado y normalizado.

unesco_world_heritage_odps.json es la especificación del producto de datos: descripción, proveedor, acceso, calidad y esquema de columnas.

unesco_world_heritage_validation.json es el informe del proceso, con el resultado de la validación del SDK.

Una precisión importante: el script infiere automáticamente los aspectos técnicos —columnas, tipos, nulabilidad y ejemplos—, pero los campos de negocio como descripción, licencia, propietario o finalidad requieren información del proveedor o decisiones humanas. ODPS no puede deducirlos con total fiabilidad únicamente mirando las columnas.