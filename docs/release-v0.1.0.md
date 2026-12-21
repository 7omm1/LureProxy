# Preparación de v0.1.0

[English](release-v0.1.0.en.md)

La [versión preliminar v0.1.0](https://github.com/7omm1/LureProxy/releases/tag/v0.1.0) ya está publicada sobre el commit `36a72ea`. Es experimental y se limita a pruebas locales con datos ficticios. No está preparada para producción ni para exponerse a Internet. Las comprobaciones siguientes conservan el estado de la preparación y los aspectos aún pendientes; no implican que se hayan completado antes de publicar.

## Comprobaciones de la versión

- [x] Confirmar el commit de la etiqueta `v0.1.0`: `36a72ea`.
- [x] Ejecutar el flujo de CI sobre ese commit y comprobar que pasan las pruebas, la auditoría de Composer y los análisis de ambas imágenes. Conservar o enlazar los SBOM generados por esa ejecución.
- [x] Repetir la instalación y las instrucciones principales del README desde una copia limpia, incluidos los requisitos del panel.
- [x] Documentar una dirección de contacto privado en [SECURITY.md](../SECURITY.md) y [SECURITY.es.md](../SECURITY.es.md).
- [x] Confirmar que el buzón de contacto recibe mensajes desde una dirección externa; el responsable confirmó que habrá alguien revisándolo.
- [x] Probar la respuesta al remitente: el responsable confirmó que llegó.
- [ ] Una vez público el repositorio, habilitar los reportes privados de GitHub y añadir el enlace confirmado en ambas políticas.
- [x] Revisar el [análisis de imágenes](analisis-imagenes.md), en particular el mantenimiento de la compilación propia de Caddy y sus dependencias fijadas.
- [x] Revisar las notas y limitaciones de la versión publicada frente al commit etiquetado.

La [ejecución de CI de `36a72ea` en main](https://github.com/7omm1/LureProxy/actions/runs/50823526547) pasó y generó los SBOM. La [ejecución de la etiqueta](https://github.com/7omm1/LureProxy/actions/runs/50825780804) falló al intentar adjuntarlos automáticamente al release; los SBOM están adjuntos a la versión y el ajuste posterior `fe9c35b` desactiva esa operación. Su [CI](https://github.com/7omm1/LureProxy/actions/runs/50843383440) pasó.

El 21 de diciembre de 2026, desde un archivo limpio de `36a72ea`, pasaron las 10 pruebas unitarias de Python, las pruebas del panel y la integración básica. Se instalaron las dependencias con Composer y `pdo_sqlite` habilitado; con un proyecto Compose y puertos aislados, HTTPS validó la CA local, respondieron el origen y un señuelo, se importaron dos accesos y el panel devolvió 401 sin credenciales y 200 con ellas. No se probaron todas las opciones del README.

La [ejecución de CI del commit `4b56888`](https://github.com/7omm1/LureProxy/actions/runs/50736802931) pasó los cuatro trabajos, incluida la auditoría de Composer y el análisis de ambas imágenes, y publicó los SBOM de Caddy y Python. El 21 de diciembre de 2026, desde un archivo limpio de ese commit, pasaron la integración básica y el recorrido principal del README con puertos y proyecto Compose aislados: se instalaron las dependencias del panel con `pdo_sqlite` habilitado, HTTPS validó la CA local, respondieron el origen y un señuelo, se importaron dos accesos y el panel devolvió 401 sin credenciales y 200 con ellas. No se probaron todas las opciones del README; las comprobaciones deben corresponder al commit definitivo.

La [ejecución de CI del commit `5be2ddc`](https://github.com/7omm1/LureProxy/actions/runs/50576798492) terminó correctamente y publicó los artefactos `sbom-caddy.spdx.json` y `sbom-python.spdx.json`. El 21 de diciembre de 2026 también pasaron en el árbol de trabajo las pruebas unitarias de Python, las del panel con `pdo_sqlite` habilitado y la integración básica con Docker. Estos resultados corresponden a ese commit y no sustituyen la instalación limpia ni el CI del commit que finalmente reciba la etiqueta.

La [ejecución de CI del commit `b38f394`](https://github.com/7omm1/LureProxy/actions/runs/50733799922) pasó. El 21 de diciembre de 2026, desde un archivo limpio de ese commit, se instalaron las dependencias del panel con `pdo_sqlite` habilitado; pasaron la auditoría de Composer, las pruebas de Python y del panel, la integración básica, compatibilidad con el origen, rotación de logs y recarga con reversión, vencimiento y recuperación. En la prueba de rotación se sirvieron 603 accesos durante la parada del recolector: se recuperaron 34 y 569 ya habían salido de la rotación, sin duplicados. Estas comprobaciones no cubren el recorrido completo del README ni el commit definitivo.

La [ejecución de CI del commit `0e53872`](https://github.com/7omm1/LureProxy/actions/runs/50735323412) pasó. El 21 de diciembre de 2026, desde un archivo limpio de ese commit y con puertos y proyecto Compose aislados, se verificó el recorrido principal del README: HTTPS validó la CA local, respondieron el origen y un señuelo, se importaron tres accesos y el panel instalado con Composer y `pdo_sqlite` devolvió 401 sin credenciales y 200 con ellas. No se probaron todas las opciones del README; falta repetir la verificación para el commit definitivo.

La [ejecución de CI del commit `7edd13a`](https://github.com/7omm1/LureProxy/actions/runs/49446204394) pasó, pero no verifica los cambios posteriores a ese commit. El [seguimiento](seguimiento.md) recoge las pruebas y sus límites.

La [ejecución del commit `94811ac`](https://github.com/7omm1/LureProxy/actions/runs/50503717182) falló por una revisión de BusyBox que ya no estaba disponible, avisos en dependencias del panel y vulnerabilidades en paquetes de la imagen del origen. El commit posterior actualizó esas dependencias.

La [ejecución de CI del commit `1be758c`](https://github.com/7omm1/LureProxy/actions/runs/50505134255) pasó las pruebas, la auditoría del panel y los análisis de ambas imágenes; incluye los dos SBOM como artefactos. El 19 de diciembre de 2026, desde un archivo limpio de ese commit, se instalaron las dependencias del panel y pasaron sus pruebas, las pruebas unitarias de Python y la integración básica. La instalación limpia completa de un commit posterior sigue pendiente.

El 19 de diciembre de 2026, desde un archivo limpio del commit `c3995b0`, se instalaron las dependencias del panel y pasaron las pruebas del panel, las pruebas unitarias de Python y la integración básica con Docker. Para el panel se habilitó `pdo_sqlite` en el proceso de PHP. Esta comprobación no cubre todas las instrucciones del README ni sustituye la instalación limpia y CI del commit definitivo.

El mismo día, desde un archivo limpio del commit `92431fb`, pasaron las pruebas de compatibilidad con el origen, rotación de logs y recarga con reversión, vencimiento y recuperación tras reinicio. En la prueba de rotación acelerada, durante la parada del recolector se atendieron 603 accesos: se recuperaron 34 y 569 ya habían salido de la rotación, sin duplicados. Estos resultados no sustituyen CI ni la instalación completa del commit definitivo.

El 19 de diciembre de 2026 se verificó el recorrido principal del README desde un archivo limpio del commit `1dfd8e4`, con un proyecto Compose y puertos aislados. Se instaló el panel con Composer y `pdo_sqlite` habilitado para PHP; HTTPS verificó la CA local, el origen y un señuelo respondieron correctamente, se importaron dos accesos y el panel devolvió 401 sin credenciales y 200 con ellas. Esta comprobación no abarcó todas las opciones del README ni sustituye la verificación del commit definitivo.

La [ejecución de CI del commit `7041834`](https://github.com/7omm1/LureProxy/actions/runs/50509676740) también pasó las pruebas, la auditoría de Composer y los análisis de ambas imágenes; generó sus SBOM. Esta ejecución no verifica los cambios posteriores ni reemplaza la instalación limpia del commit definitivo.

La [ejecución de CI del commit `710e14e`](https://github.com/7omm1/LureProxy/actions/runs/50511093416) pasó los cuatro trabajos y publicó los SBOM de ambas imágenes. GitHub mostró avisos de obsolescencia de Node.js 20 para algunas acciones. Esta ejecución tampoco verifica los cambios posteriores ni sustituye la instalación limpia del commit definitivo.

El 19 de diciembre de 2026 se envió un mensaje de prueba desde `lureproxy.contact@gmail.com` a esa misma dirección y se confirmó su presencia en la bandeja de entrada. Posteriormente, el responsable confirmó que recibió un mensaje enviado desde una dirección externa, que la respuesta llegó al remitente y que habrá alguien revisando el buzón.

La política de seguridad establece como objetivos revisar el buzón y correo no deseado al menos semanalmente y acusar recibo de informes de seguridad en cinco días hábiles.

El 21 de diciembre de 2026 se revisaron las notas publicadas frente al README, el modelo de amenazas y las comprobaciones del commit `36a72ea`. Describen las funciones principales y advierten del alcance local, la ausencia de protección para despliegue público, los límites de la IP observada y la posible pérdida de eventos. No se identificaron cambios necesarios en las notas; la etiqueta conserva el contenido publicado.

Ese mismo día GitHub confirmó que el repositorio seguía siendo privado; tanto la consulta como el intento de habilitar los reportes privados devolvieron HTTP 404. Esto no confirma su estado ni la causa del error. El correo sigue siendo el canal documentado; al hacer público el repositorio se deberá habilitar y verificar el canal de GitHub antes de enlazarlo.

El mismo día se confirmó que el repositorio era privado; la API de reportes privados devolvió 404 y no confirmó su estado. La [documentación de GitHub](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository) describe la habilitación de esta función para repositorios públicos.

El 19 de diciembre de 2026 pasaron en el árbol de trabajo las pruebas unitarias de Python, del panel, de integración básica, de compatibilidad con el origen, de rotación de logs y de recarga con reversión, vencimiento y recuperación. El panel se probó habilitando `pdo_sqlite` para el proceso de PHP. También se comprobaron los destinos de los enlaces locales de los README y de la documentación. Estas comprobaciones no sustituyen la ejecución de CI ni la instalación limpia del commit definitivo.

El 17 de diciembre de 2026 se repitieron sobre el árbol de trabajo las pruebas unitarias de Python, panel, integración básica, compatibilidad con el origen, rotación de logs y recarga con reversión, vencimiento y recuperación. Todas pasaron; esto no sustituye CI ni la instalación limpia del commit definitivo. La consulta al estado del canal privado de vulnerabilidades mediante la API de GitHub devolvió HTTP 404, por lo que su habilitación sigue sin confirmarse.

El 17 de diciembre de 2026 se probó la instalación básica desde un archivo limpio de ese commit: la construcción reutilizó la caché de Docker y se verificaron HTTPS, un señuelo y la importación de eventos. En otra copia limpia se instalaron las dependencias del panel con Composer y pasaron sus pruebas con `pdo_sqlite` habilitado para PHP. El servidor local devolvió HTTP 401 sin credenciales y 200 con las credenciales de prueba. Queda confirmar el procedimiento con el commit definitivo.

## Borrador de notas de versión

LureProxy v0.1.0 es un prototipo local para observar accesos mediante un proxy HTTPS y rutas señuelo. Incluye:

- Proxy basado en Caddy, origen de ejemplo y rutas señuelo configurables.
- Recolección de eventos en SQLite, retención opcional y copia y restauración de la base.
- Panel local autenticado para consultar y exportar eventos, revisar actividad y solicitar cambios de reglas.
- Simulación, publicación y reversión de reglas mediante un publicador experimental y un paso de revisión del operador.

El proxy escucha en localhost; el panel se ejecuta por separado. No hay limitación de peticiones ni protección para despliegue público. La IP registrada es la de la conexión observada y puede corresponder a un proxy intermedio. La rotación de logs puede causar pérdida de eventos si el recolector no alcanza a leerlos; la retención de SQLite es opcional. No se deben usar datos reales ni instalarlo junto a un sitio real sin resolver los riesgos documentados.

Consulta el [README](../README.es.md) para los requisitos y la ejecución, el [modelo de amenazas](threat-model.md) para los límites de seguridad y la [política de seguridad](../SECURITY.es.md) para el alcance del soporte.
