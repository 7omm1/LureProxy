# Seguimiento de LureProxy

[English](seguimiento.en.md)

## Dónde está el proyecto

La demo local de [v0.3.0 en preparación](release-v0.3.0.md) usa Docker Compose. La compilación propia de Caddy 2.11.9 escucha en `127.0.0.1`, reenvía tráfico a un origen de ejemplo y responde a tres señuelos: `/admin-old`, `/backup.zip` y `/.env`. El panel local permite consultar los accesos y el publicador de bloqueos se ensaya por separado. Las versiones indicadas en cada medición corresponden al momento en que se ejecutó.

## Recarga de Caddy frente a recreación

El 1 de enero de 2027 repetí el [ensayo local](private-origin.md#measure-interruptions-during-proxy-replacement) con `e580b59` y al menos cinco segundos por intento. Las seis descargas llegaron completas. Al recrear el proxy fallaron 188 de 258 solicitudes nuevas. Las tres recargas con SIGUSR1 cambiaron la cabecera de prueba sin reinicios y respondieron correctamente las 252 solicitudes. La API administrativa siguió desactivada. El muestreo no descarta interrupciones breves. La actualización de imagen sigue requiriendo una ventana de mantenimiento.

| Operación | Éxitos | Fallos | Mayor intervalo (ms) | Confirmación (ms) |
| --- | ---: | ---: | ---: | ---: |
| recreate | 20 | 63 | 3892.7 | 4444.1 |
| recreate | 22 | 61 | 3805.0 | 4415.1 |
| recreate | 28 | 64 | 3459.1 | 4314.9 |
| reload | 84 | 0 | 63.7 | 184.6 |
| reload | 84 | 0 | 63.3 | 193.1 |
| reload | 84 | 0 | 64.3 | 193.9 |

## Solicitudes durante la recreación del proxy

El 1 de enero de 2027 ejecuté `LUREPROXY_TEST_RECREATE=1 bash tests/private-origin.sh` con el [ensayo de a5f15ef](private-origin.md#measure-interruptions-during-proxy-replacement). El origen local esperó tres segundos antes de enviar los últimos cuatro bytes. Las tres respuestas en curso llegaron completas. Cada contenedor nuevo pasó los controles de Docker y HTTPS validó con la CA original.

| Intento | Solicitudes nuevas fallidas | Mayor intervalo entre éxitos (ms) | Hasta confirmar HTTPS tras Compose (ms) |
| --- | ---: | ---: | ---: |
| 1 | 63 | 3404,1 | 4255,4 |
| 2 | 72 | 3869,3 | 4650,1 |
| 3 | 70 | 4245,4 | 4661,9 |

El último tiempo se mide desde el inicio de la recreación. Los intervalos incluyen la latencia y pausas de 50 ms entre solicitudes. Conviene programar una ventana de mantenimiento para reemplazar el único proxy. Queda por medir el impacto con tráfico representativo.

## Continuidad de sesión con VoluntMatch

El 1 de enero de 2027 pasó el [ensayo local](private-origin.md#optional-voluntmatch-rehearsal) de `7564094` sobre LureProxy `ccce639` con VoluntMatch `e594671`. Antes y después de recrear solo el proxy, las seis rutas públicas devolvieron 200, los tres señuelos sirvieron su contenido y pasaron los controles de Docker. HTTPS validó con la CA original. Al reutilizar la cookie anónima de /contacto se recuperó el mismo token CSRF. Otra sesión recibió uno distinto. El origen siguió activo. Quedan pendientes el ensayo en un host limpio y la verificación externa.

## Verificación del contenedor del piloto

El 1 de enero de 2027, con `0c09311`, pasaron las 31 pruebas de Python y `bash tests/private-origin.sh`. El [verificador](private-origin.md) comprobó en Docker el usuario, los privilegios, el sistema raíz de solo lectura, el puerto mínimo sin privilegios y los límites de CPU, memoria y tareas antes y después de revertir la configuración. El ensayo local con el origen de ejemplo no verifica el aislamiento externo por IPv4 e IPv6.

## Reversión local de la configuración del piloto

El 1 de enero de 2027 pasó `bash tests/private-origin.sh` (`7b2efc8`) con el origen de ejemplo. Con límites reducidos se registraron cuatro respuestas 429 en SQLite, dos por tasa y dos por concurrencia. Al retirar la configuración temporal y recrear el proxy, cambiaron los ID de contenedor y el Caddyfile coincidió con el original. Se validaron la topología Docker, el origen y los tres señuelos con la CA local inicial. Quedan pendientes la reversión del despliegue en un host limpio, el aislamiento externo IPv4 e IPv6 y la emisión pública.

## VoluntMatch en la red privada de Docker

El 28 de diciembre de 2026 (hora de Perú) probé LureProxy `3aba262` con el [perfil de origen privado](private-origin.md), Caddy 2.11.9 y una copia temporal de `voluntmatch-public` en `e594671`. El servidor de desarrollo de PHP 8.5.14 usó SQLite recién migrada, una cuenta de prueba y correo en memoria. Solo el proxy publicó un puerto, en `127.0.0.1:19443`. Las comprobaciones de topología Docker y resolución del origen pasaron antes y después de reiniciar el proxy. HTTPS siguió validándose con la CA local original tras el reinicio. Quedan pendientes el aislamiento externo por IPv4 e IPv6 y la emisión del certificado público.

Las seis rutas públicas de la medición respondieron 200. Tras iniciar sesión, el panel de administración respondió 200 y después del cierre de sesión devolvió una redirección. La cookie de sesión conservó `Secure`, `HttpOnly` y `SameSite=Lax`. El formulario de contacto aceptó el token CSRF y mostró la confirmación. Los tres señuelos entregaron su página estática. Un POST de 1 MiB más un byte recibió 413. Los registros capturados del proxy omitieron el correo, la contraseña, el mensaje y el token CSRF de prueba.

Desde el espacio de red del proxy, un cliente alternó HTTP directo y HTTPS por LureProxy con una conexión nueva por solicitud. Cada serie incluyó seis solicitudes de calentamiento y luego 120 GET secuenciales que recorrieron `/`, `/login`, `/contacto`, `/politica-privacidad`, `/oportunidades` y `/ongs`. Todas recibieron 200.

| Acceso a VoluntMatch | p50 (ms) | p95 (ms) | p99 (ms) |
| --- | ---: | ---: | ---: |
| HTTP directo | 10,536 | 22,121 | 34,664 |
| HTTPS por LureProxy | 13,959 | 28,745 | 35,631 |

La diferencia de 6,624 ms en p95 incluye TLS. Los máximos de tres muestras del proxy fueron 7,03 % de CPU y 22 MiB de memoria. Esta tanda breve y secuencial solo mide latencia local. Tras guardar una copia de 19 eventos, dejé en pausa el recolector. Al reanudar la captura desde la copia restaurada, importó las 126 solicitudes que pasaron por el proxy, incluido el calentamiento. Una segunda lectura añadió cero filas.

## Qué comprobé

- **Verificación del commit `7edd13a`.** La [ejecución de CI](https://github.com/7omm1/LureProxy/actions/runs/49446204394) terminó correctamente, incluidas las pruebas y los análisis configurados en el flujo. El 17 de diciembre de 2026 también pasaron localmente las pruebas unitarias de Python, integración básica, compatibilidad con el origen, rotación de logs, recarga con reversión y panel. La extensión `pdo_sqlite` estaba instalada pero deshabilitada; se activó para ejecutar PHP, sin cambiar la configuración del sistema.

- **Permisos del proxy.** El contenedor de Caddy usa un sistema de archivos raíz de solo lectura, descarta las capacidades Linux salvo la necesaria para enlazar puertos privilegiados y desactiva la adquisición de privilegios adicionales. El publicador monta su directorio temporal en memoria. Con esta configuración pasaron las pruebas locales de integración, compatibilidad con el origen y recarga, reversión y recuperación tras reinicio.

- **Proxy y señuelos.** HTTPS llega al origen. Si lo detengo, los señuelos siguen funcionando y las solicitudes al origen reciben `502`. Al levantarlo de nuevo, el proxy recupera el acceso. Un `POST` a un señuelo devuelve `405`. La primera versión de la prueba de integración también pasó en [GitHub Actions el 13 de diciembre de 2026](https://github.com/7omm1/LureProxy/actions/runs/49069809208).
- **TLS local.** La prueba de integración verifica la cadena y el nombre `localhost` con el certificado público de la CA interna de Caddy. La prueba del publicador usa el mismo certificado raíz antes y después de recrear el proxy, conservando el volumen `caddy_data`.
- **Aislamiento.** El origen queda en la red interna `backend`, sin puerto publicado. Desde un contenedor conectado solo a `edge` pude llegar al proxy. El nombre del origen quedó fuera del DNS de esa red y su IPv4 interna tampoco aceptó la conexión desde allí.
- **Registros.** El acceso queda en JSON con la IP de conexión, el método, la ruta sin consulta y el estado. La prueba busca cookies, tokens, valores de consulta y cuerpos de ejemplo en los logs. También comprueba que una cabecera `X-Forwarded-For` de prueba no sustituya a la IP observada y que el evento omita los datos completos de la solicitud y las cabeceras de respuesta.
- **Rotación.** Docker usa un umbral de 10 MB y conserva hasta tres archivos. Con un umbral de 4 KB comprobé que el evento reciente permanece y el marcador anterior sale de la rotación. Repetí la prueba con el umbral habitual y 12 600 solicitudes con rutas sintéticas largas. Los tres archivos sumaron 25,8 MB, 21,6 MB y 27,3 MB al terminar cada tanda.
- **Cabeceras.** Caddy tiene un presupuesto de 32 KiB. La prueba automatizada confirma que una cabecera de 8 KiB llega al origen con HTTP/1.1 y HTTP/2, y que una de 64 KiB recibe `431` con HTTP/1.1. En una comprobación local aparte, Caddy anunció 33 088 bytes con `SETTINGS_MAX_HEADER_LIST_SIZE` y cerró la conexión HTTP/2 con `GOAWAY` y `PROTOCOL_ERROR` al recibir cinco cabeceras de 8 KiB.
- **Lectura y cuerpo.** La prueba local por HTTP/1.1 confirma el cierre de solicitudes con cabeceras o cuerpo incompletos con los plazos configurados de 5 s y 15 s. Al enviar un `POST` con `Content-Length`, el origen acepta exactamente 1 MiB y el proxy responde `413` al añadir un byte.
- **Eventos en SQLite.** El importador de Python lee los accesos de Caddy y evita duplicados si se repite una lectura. El recolector puede ejecutarse a intervalos y guarda en SQLite el último punto de lectura exitoso de cada sitio. La prueba usa registros del proxy en Compose y comprueba que una ejecución nueva retome la captura sin duplicar eventos.
- **Retención en SQLite.** El importador y el recolector aceptan una ventana optativa por sitio en días, con corte por la hora UTC de cada acceso. La prueba unitaria cubre el límite exacto, la repetición de logs y el aislamiento entre sitios. La prueba de integración con Compose comprueba que el recolector elimina un evento vencido y continúa la captura tras reiniciarse.
- **Panel local.** Laravel y Blade muestran hasta 100 accesos recientes de SQLite y aplican filtros por fecha, sitio, ruta, IP, regla y acción. El panel también muestra el último estado que el recolector observó en Caddy y en el origen, y distingue las capturas correctas de las fallidas o atrasadas. La prueba comprueba la autenticación, el acceso solo desde localhost y el escape de las rutas en HTML.

## Medición de retención

La prueba `python3 tests/measure-log-retention.py` usa un proyecto Compose aislado con el umbral habitual de 10 MB y hasta tres archivos. La tanda de cinco minutos apunta a 400 solicitudes HTTPS por segundo con 12 conexiones. La mezcla sintética incluye un 80 % de `GET` al origen, un 5 % de `POST` al origen y un 15 % de accesos a señuelos. La ventana se calcula entre el acceso más antiguo y el más reciente visibles con `docker logs` al terminar.

El 13 de diciembre de 2026, en Linux x86-64 con un Intel Core i5-13420H, Caddy 2.10.2 y Docker Compose 5.8.1, se completaron **120 000 solicitudes en 300 s**, a 400 solicitudes por segundo y sin errores. Docker conservó **88 635 accesos** en una ventana de **221,59 s**, desde las 19:47:11,741 hasta las 19:50:53,331 UTC. El marcador inicial salió de la rotación. Los tres archivos ocuparon **28 244 986 bytes**. Esa ventana corresponde a esta tasa y mezcla de solicitudes sintéticas.

También probé la recuperación tras detener el recolector durante tres tandas. Con el umbral acelerado de 4 KB, Caddy atendió 603 solicitudes y el recolector recuperó los 35 accesos que Docker aún conservaba. Con el umbral habitual de 10 MB, Caddy atendió 12 603 solicitudes con rutas de prueba largas y marcadores. El recolector recuperó 3209 accesos y 9394 ya habían salido de la rotación. En ambas variantes se conservaron los eventos importados antes de la parada y la segunda lectura no creó duplicados. Estos recuentos dependen de la tasa y del tamaño de los registros de cada tanda.

## Rendimiento local

El 13 de diciembre de 2026, hora de Perú, ejecuté `python3 tests/measure-proxy-performance.py --seconds 6 --rate 200 --workers 12` en Linux x86-64 con un Intel Core i5-13420H, Caddy 2.10.2 y Docker Compose 5.8.1. Cada configuración completó 1200 solicitudes, unas 200 por segundo, sin errores. La mezcla fue de 80 % de lecturas al origen, 5 % de envíos al origen y 15 % de solicitudes a rutas de señuelo. Solo la configuración completa sirvió esas tres rutas como señuelos.

| Configuración | p50 (ms) | p95 (ms) | p99 (ms) |
| --- | ---: | ---: | ---: |
| Origen directo por HTTP | 2,492 | 3,165 | 3,479 |
| Caddy básico por HTTPS | 3,918 | 4,862 | 6,656 |
| LureProxy por HTTPS con señuelos y registros | 3,707 | 5,023 | 7,209 |

La diferencia de p95 entre LureProxy y el origen directo fue de 1,858 ms en esta tanda. La comparación incluye el cambio de protocolo y el comportamiento de las conexiones de cada configuración. Docker conservó los 1200 accesos de LureProxy.

Repetí la comparación con `--seconds 30 --rate 200 --workers 12 --sample-resources` en el mismo equipo. Cada configuración completó 6000 solicitudes sin errores y Docker conservó los 6000 accesos de LureProxy. El p95 fue de 3,453 ms para el origen directo, 4,759 ms para Caddy básico y 4,960 ms para LureProxy.

| Tanda | Contenedor | Muestras | CPU media | CPU máxima observada | Memoria máxima observada |
| --- | --- | ---: | ---: | ---: | ---: |
| Origen directo | Origen | 15 | 30,66 % | 35,83 % | 13,81 MiB |
| Caddy básico | Origen | 10 | 31,07 % | 34,26 % | 13,31 MiB |
| Caddy básico | Proxy | 10 | 43,09 % | 48,62 % | 25,34 MiB |
| LureProxy | Origen | 10 | 27,62 % | 31,40 % | 13,38 MiB |
| LureProxy | Proxy | 10 | 44,40 % | 50,70 % | 26,92 MiB |

Los máximos corresponden a las muestras de `docker stats` durante la carga. Queda comprobar el rendimiento con el sitio de prueba definitivo.

El 14 de diciembre de 2026 repetí la tanda sintética de 6 segundos por configuración con `--rate 200 --workers 12`, después de actualizar las imágenes y la compilación propia de Caddy. En Linux x86-64 con 12 CPU lógicas y Docker Compose 5.8.1, cada configuración completó 1200 solicitudes sin errores. El p95 fue de 2,772 ms para el origen HTTP, 4,187 ms para Caddy básico HTTPS y 4,382 ms para LureProxy HTTPS; el p99 de LureProxy fue 11,355 ms. La diferencia de p95 respecto al origen fue 1,610 ms e incluye las diferencias de protocolo y conexiones. Docker conservó los 1200 accesos. Esta tanda corta no sustituye una prueba con VoluntMatch ni una medición de recursos.

## Qué sigue

La primera prueba de compatibilidad de la fase 1 pasó con un origen sintético aislado en Compose. Comprueba que el proxy conserva la cookie de sesión y sus atributos, entrega intacto un archivo binario por multipart, responde `413` si la carga supera 1 MiB y permite un intercambio de mensajes por WebSocket. Se puede repetir con `bash tests/origin-compat.sh`.

El sitio elegido para la fase 1 es [VoluntMatch](https://vmatch-demo.up.railway.app/). En una copia local de `voluntmatch-public` (`e594671`), levanté PHP y Caddy 2.10.2 en loopback con una base SQLite recién migrada y una CA local. A través del proxy respondieron `200` la portada, el login, contacto, privacidad, oportunidades y el directorio de ONG. El formulario de contacto aceptó el token CSRF y los datos de prueba, redirigió y mostró la confirmación. La cookie de sesión conservó `Secure`, `HttpOnly` y `SameSite=Lax`. El proxy devolvió `413` para un multipart de más de 1 MiB y sirvió los tres señuelos. Más abajo se documenta la medición posterior y la búsqueda de flujos de carga de archivos y WebSocket.

El 14 de diciembre repetí la prueba con la imagen actual de LureProxy y la misma revisión de VoluntMatch, extraída a un directorio temporal con SQLite nueva y correo simulado. PHP 8.5 ejecutó el servidor de desarrollo en loopback; Caddy se ejecutó en un contenedor con red del host para alcanzar ese origen, con una CA local verificada. La página pública de demostración respondió HTTP 200; no recibió carga ni formularios de esta prueba. En la copia, las seis rutas `/`, `/login`, `/contacto`, `/politica-privacidad`, `/oportunidades` y `/ongs` respondieron 200 por el proxy. El formulario local aceptó el CSRF y devolvió 302 y la confirmación en la siguiente lectura.

Para una comparación exploratoria, ejecuté 120 solicitudes GET secuenciales por configuración, repartidas entre esas seis rutas, creando una conexión por solicitud. El origen HTTP tuvo p50 8,385 ms, p95 18,015 ms y p99 22,056 ms; el proxy HTTPS, con verificación de certificado, tuvo p50 12,124 ms, p95 21,395 ms y p99 27,097 ms. No hubo errores HTTP; la diferencia p95 fue 3,380 ms. La muestra incluye la negociación TLS y usa una base vacía y el servidor de desarrollo de un solo proceso, por lo que no representa capacidad de producción ni una prueba bajo carga. La búsqueda en rutas, controladores y vistas de esta revisión no identificó flujos explícitos de carga de archivos o WebSocket; no equivale a una auditoría exhaustiva. Las pruebas sintéticas independientes de ambos comportamientos siguen disponibles en `tests/origin-compat.sh`.

La misma prueba comprueba que se pueden configurar tres rutas de señuelo propias y que las rutas retiradas vuelven al origen. La lista inicial se mantiene en `proxy/decoy-routes.caddy` y cada instalación puede indicar otro archivo mediante `LUREPROXY_DECOY_ROUTES`.

Ya se puede simular una propuesta de bloqueo con los accesos guardados de un sitio. El informe cuenta las solicitudes que coinciden y las que antes recibieron una respuesta exitosa o de redirección. La prueba automatizada cubre reglas superpuestas, excepciones y separación por sitio. La [decisión 0002](decisiones/0002-publicacion-bloqueos.md#simulación-sobre-accesos-guardados) incluye el comando.

La vista de accesos agrupa por sitio e IP de conexión en ventanas UTC de 5, 15 o 60 minutos y cuenta las solicitudes y los bloqueos. La prueba del panel comprueba el cambio de ventana con precisión de nanosegundos y la aplicación de los filtros.

El panel permite descargar los accesos filtrados y los grupos en CSV o JSON. La prueba cubre la autenticación local, las exportaciones que superan el límite de la vista y la neutralización de fórmulas en CSV.

La CLI de copia y restauración conserva los eventos, los puntos de lectura y el estado del recolector en una base SQLite independiente. La prueba unitaria restaura una copia tomada con WAL activo y comprueba que contiene las transacciones confirmadas, que excluye las pendientes y que respeta un destino existente. La prueba con Docker Compose reanuda el recolector desde la base restaurada y verifica que la relectura evita duplicados.

El recolector guarda los recuentos de la última captura correcta por sitio. El panel los presenta junto al estado de la última observación, incluso cuando esa observación informa de un fallo. Las bases anteriores muestran los recuentos después de la próxima captura correcta.

El recolector puede emitir alertas locales en JSON con un límite de frecuencia persistente por sitio. La prueba unitaria cubre el vencimiento del intervalo, la separación entre sitios y la recuperación. La prueba con Compose detiene y levanta el origen para comprobar el aviso, la supresión del duplicado y la recuperación.

La [decisión 0002](decisiones/0002-publicacion-bloqueos.md) define la recarga mediante un socket Unix privado. La prueba local aplicó un `403` para una ruta de prueba, conservó la regla al rechazar una configuración inválida y recuperó el `200` al volver a la base. Una segunda regla recuperó el `200` al vencer sin otra recarga, con Caddy evaluando la hora en cada solicitud.

La suite de recarga comprueba el [conjunto versionado de solicitudes legítimas](../tests/legitimate-requests.json) con una regla activa. Incluye un envío JSON, rutas con consultas, rutas parecidas a la bloqueada, rutas del origen y los tres señuelos. El control de bloqueo para la misma IP se ejecuta antes y después del conjunto.

El panel ya recibe propuestas y solicitudes de reversión. El operador revisa cada solicitud guardada y la procesa con la CLI del publicador, que aplica las mismas validaciones y comprobaciones HTTP que para una propuesta directa.

El proyecto empezó con el nombre GhostShield. Ahora uso LureProxy en el repositorio y la configuración. El 13 de diciembre de 2026, hora de Perú, la [consulta RDAP de `lureproxy.com` en Verisign](https://rdap.verisign.com/com/v1/domain/lureproxy.com) devolvió HTTP 404 y [Namecheap](https://www.namecheap.com/domains/registration/results/?domain=lureproxy.com) mostró el dominio disponible a USD 12,08 por año.

La búsqueda preliminar de marcas vigentes en Perú, en las clases 9 y 42, arrojó cero coincidencias exactas para «LUREPROXY» y «LURE PROXY». La vista de similitud mostró 118 y 200 resultados respectivamente, entre ellos «LUREC» en la clase 42. Queda por evaluar las coincidencias similares y ampliar la búsqueda según los países donde se vaya a usar la marca. [Busca tu marca de Indecopi](https://pi.indecopi.gob.pe/buscatumarca/)
