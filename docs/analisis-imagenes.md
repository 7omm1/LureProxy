# Análisis de imágenes para v0.1.0

[English](analisis-imagenes.en.md)

## Estado de v0.1.0 y mantenimiento

La [ejecución de CI del commit publicado `36a72ea`](https://github.com/7omm1/LureProxy/actions/runs/50823526547) pasó las pruebas funcionales y los análisis de ambas imágenes con el umbral HIGH/CRITICAL, y generó sus SBOM. Es un resultado de esa ejecución, no una garantía frente a avisos posteriores. El historial siguiente explica la investigación que llevó a la compilación actual.

Al actualizar Caddy, hay que revisar los cambios propios y las dependencias fijadas en `proxy/caddy-build/go.mod` y `go.sum`, comprobar la disponibilidad de los paquetes Alpine fijados y reconstruir ambas imágenes. Después deben pasar las pruebas funcionales, incluida la recarga y recuperación, la generación de SBOM y el análisis de las imágenes finales. Las versiones fijadas requieren mantenimiento continuo; volver a la imagen oficial exige repetir las mismas comprobaciones.

La ejecución [49438070429](https://github.com/7omm1/LureProxy/actions/runs/49438070429) pasó las pruebas del proxy y del panel, pero Trivy detectó vulnerabilidades de gravedad alta en las dos imágenes. El resultado es un inventario de componentes afectados; no demuestra por sí solo que cada vía de ataque sea accesible. No se deben omitir los avisos hasta verificar su alcance.

## Python del origen de ejemplo

La imagen `python:3.13-alpine` contiene `pip` y sus dependencias incluidas, entre ellas `pip._vendor.msgpack` y `pip._vendor.urllib3`. El origen de ejemplo importa `http.server` de la biblioteca estándar y no instala paquetes. La presencia de esas bibliotecas en la imagen explica parte de la superficie que debe revisarse; esto no demuestra por sí solo que sean invocables a través del servidor.

Una solución candidata es construir una imagen de ejecución sin `pip` ni sus bibliotecas, analizar la imagen final y repetir las pruebas de integración. Debe verificarse también el aviso de `setuptools` y los demás resultados, en vez de asumir que todos desaparecen al quitar `pip`.

## Caddy

La imagen oficial `2.11.9-alpine` es la última versión publicada consultada en esta revisión. El informe identifica paquetes Alpine y bibliotecas Go. Las actualizaciones de paquetes del sistema pueden resolver avisos de BusyBox y OpenSSL; los módulos Go están compilados en Caddy y no se corrigen actualizando paquetes Alpine.

Entre estos últimos, [CVE-2026-116591](https://access.redhat.com/security/cve/cve-2026-116591) afecta a la descompresión de entradas Zstandard no confiables, y existe una versión corregida de la biblioteca. [CVE-2026-116587](https://github.com/advisories/GHSA-mgcc-cww5-fp2q) afecta al procesamiento de claves JWK RSA: la rama v3 detectada no tiene una versión corregida publicada, mientras que la rama v4 sí la tiene. La configuración básica usa TLS interno y no configura un endpoint de autenticación JWK; esto no basta para descartar todas las vías de ejecución de la dependencia en Caddy.

Antes de considerar una excepción, hay que identificar qué módulo incorpora cada biblioteca y si acepta esos datos de una fuente no confiable en todas las configuraciones admitidas, incluida la del publicador. Las opciones de corrección incluyen esperar una imagen oficial actualizada o mantener una compilación propia revisada y reproducible. Cualquier cambio requiere repetir el análisis de la imagen final y las pruebas funcionales. En esa etapa, CI fallaba hasta resolver el hallazgo o documentar una excepción justificada.

Con Caddy 2.11.9, `go mod why -m` sobre los módulos estándar muestra esta cadena para la versión v3: `caddypki` → `github.com/smallstep/certificates/authority` → `go.step.sm/crypto/jose` → `github.com/go-jose/go-jose/v3`. Caddy también incluye v4, pero eso no sustituye automáticamente a v3. Como TLS interno depende de la infraestructura PKI, no se puede eliminar ese módulo sin probar una alternativa funcional. La presencia de la cadena no demuestra por sí sola que una solicitud externa pueda aportar una JWK a la función afectada.

La imagen propia del proxy actualiza BusyBox y OpenSSL; el análisis local posterior dejó tres hallazgos en bibliotecas Go. La imagen propia del origen elimina `pip` y pasó su análisis en [CI](https://github.com/7omm1/LureProxy/actions/runs/49440053916). En esa misma ejecución pasaron el panel y las pruebas de integración; el análisis del proxy siguió fallando.

Una compilación propia de Caddy 2.11.9 fija `klauspost/compress` en 1.20.2 y `golang.org/x/net` en 0.62.0. La imagen resultante pasó las pruebas de recarga, reversión, recuperación y compatibilidad con el origen. Trivy informó un único hallazgo alto restante: CVE-2026-116587 en `go-jose/v3`. La compilación propia añade mantenimiento y requiere volver a verificar las dependencias y pruebas al actualizar Caddy.

Para eliminar ese último hallazgo, se usó `go.step.sm/crypto` 0.96.0 y un commit fijado de `smallstep/certificates` posterior a 0.30.2, que adapta sus llamadas a `go-jose/v4`. Actualizar únicamente `crypto` no compiló por incompatibilidad de API. Esa combinación compiló, pasó las pruebas de recarga y compatibilidad y no presentó hallazgos altos o críticos en el análisis local de Trivy. Posteriormente se sustituyó el commit por la versión estable `smallstep/certificates` 0.31.0, que lo incluye; la actualización también cambia dependencias transitivas fijadas en `go.mod` y `go.sum`. El CI del commit publicado pasó con esa versión, como se indica arriba.
