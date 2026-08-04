https://opendataproducts.org/#standards

Ejecución

Mostrar un resumen legible:

python inspect_dataset.py producto.json

Mostrar toda la respuesta como JSON:

python inspect_dataset.py producto.json --json

Guardar el informe, incluida la especificación original completa:

python inspect_dataset.py producto.json --output especificacion_dataset.json

El programa conserva el documento original en completeDocument, por lo que no descarta información. Además, busca campos y esquemas recursivamente, evitando depender de una única ubicación rígida dentro de ODPS. El SDK oficial también expone detect_document, load_document, validate_document, explain_document y resolve_references para este tipo de inspección (https://raw.githubusercontent.com/Open-Data-Product-Initiative/odp-agent-sdk/main/docs/user/API.md) 

