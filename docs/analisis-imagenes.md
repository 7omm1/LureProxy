# Análisis de imágenes para v0.1.0

La ejecución [49438070429](https://github.com/7omm1/LureProxy/actions/runs/49438070429) pasó las pruebas del proxy y del panel, pero Trivy detectó vulnerabilidades de gravedad alta en las dos imágenes. El resultado es un inventario de componentes afectados; no demuestra por sí solo que cada vía de ataque sea accesible. No se deben omitir los avisos hasta verificar su alcance.

## Python del origen de ejemplo

La imagen `python:3.13-alpine` contiene `pip` y sus dependencias incluidas, entre ellas `pip._vendor.msgpack` y `pip._vendor.urllib3`. El origen de ejemplo importa `http.server` de la biblioteca estándar y no instala paquetes. La presencia de esas bibliotecas en la imagen explica parte de la superficie que debe revisarse; esto no demuestra por sí solo que sean invocables a través del servidor.

Una solución candidata es construir una imagen de ejecución sin `pip` ni sus bibliotecas, analizar la imagen final y repetir las pruebas de integración. Debe verificarse también el aviso de `setuptools` y los demás resultados, en vez de asumir que todos desaparecen al quitar `pip`.

## Caddy

La imagen oficial `2.11.9-alpine` es la última versión publicada consultada en esta revisión. El informe identifica paquetes Alpine y bibliotecas Go. Las actualizaciones de paquetes del sistema pueden resolver avisos de BusyBox y OpenSSL; los módulos Go están compilados en Caddy y no se corrigen actualizando paquetes Alpine.

Entre estos últimos, [CVE-2026-116591](https://access.redhat.com/security/cve/cve-2026-116591) afecta a la descompresión de entradas Zstandard no confiables, y existe una versión corregida de la biblioteca. [CVE-2026-116587](https://github.com/advisories/GHSA-mgcc-cww5-fp2q) afecta al procesamiento de claves JWK RSA: la rama v3 detectada no tiene una versión corregida publicada, mientras que la rama v4 sí la tiene. La configuración básica usa TLS interno y no configura un endpoint de autenticación JWK; esto no basta para descartar todas las vías de ejecución de la dependencia en Caddy.

Antes de considerar una excepción, hay que identificar qué módulo incorpora cada biblioteca y si acepta esos datos de una fuente no confiable en todas las configuraciones admitidas, incluida la del publicador. Las opciones de corrección incluyen esperar una imagen oficial actualizada o mantener una compilación propia revisada y reproducible. Cualquier cambio requiere repetir el análisis de la imagen final y las pruebas funcionales. El fallo de CI permanece activo mientras no se resuelva o documente una excepción justificada.
