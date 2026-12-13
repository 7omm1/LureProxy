# Seguimiento de LureProxy

## Dónde está el proyecto

La fase 0 corre en local con Docker Compose. Caddy 2.10.2 escucha en `127.0.0.1`, reenvía tráfico a un origen de ejemplo y responde a tres señuelos: `/admin-old`, `/backup.zip` y `/.env`. El panel local permite consultar los accesos y el publicador de bloqueos se ensaya por separado.

## Qué comprobé

- **Proxy y señuelos.** HTTPS llega al origen. Si lo detengo, los señuelos siguen funcionando y las solicitudes al origen reciben `502`. Al levantarlo de nuevo, el proxy recupera el acceso. Un `POST` a un señuelo devuelve `405`. La primera versión de la prueba de integración también pasó en [GitHub Actions el 13 de diciembre de 2026](https://github.com/7omm1/LureProxy/actions/runs/49069809208).
- **Aislamiento.** El origen queda en la red interna `backend`, sin puerto publicado. Desde un contenedor conectado solo a `edge` pude llegar al proxy. El nombre del origen quedó fuera del DNS de esa red y su IPv4 interna tampoco aceptó la conexión desde allí.
- **Registros.** El acceso queda en JSON con la IP de conexión, el método, la ruta sin consulta y el estado. La prueba busca cookies, tokens, valores de consulta y cuerpos de ejemplo en los logs. También comprueba que una cabecera `X-Forwarded-For` de prueba no sustituya a la IP observada y que el evento omita los datos completos de la solicitud y las cabeceras de respuesta.
- **Rotación.** Docker usa un umbral de 10 MB y conserva hasta tres archivos. Con un umbral de 4 KB comprobé que el evento reciente permanece y el marcador anterior sale de la rotación. Repetí la prueba con el umbral habitual y 12 600 solicitudes con rutas sintéticas largas. Los tres archivos sumaron 25,8 MB, 21,6 MB y 27,3 MB al terminar cada tanda.
- **Cabeceras.** Caddy tiene un presupuesto de 32 KiB. La prueba automatizada confirma que una cabecera de 8 KiB llega al origen con HTTP/1.1 y HTTP/2, y que una de 64 KiB recibe `431` con HTTP/1.1. En una comprobación local aparte, Caddy anunció 33 088 bytes con `SETTINGS_MAX_HEADER_LIST_SIZE` y cerró la conexión HTTP/2 con `GOAWAY` y `PROTOCOL_ERROR` al recibir cinco cabeceras de 8 KiB.
- **Lectura y cuerpo.** La prueba local por HTTP/1.1 confirma el cierre de solicitudes con cabeceras o cuerpo incompletos con los plazos configurados de 5 s y 15 s. Al enviar un `POST` con `Content-Length`, el origen acepta exactamente 1 MiB y el proxy responde `413` al añadir un byte.
- **Eventos en SQLite.** El importador de Python lee los accesos de Caddy y evita duplicados si se repite una lectura. El recolector puede ejecutarse a intervalos y guarda en SQLite el último punto de lectura exitoso de cada sitio. La prueba usa registros del proxy en Compose y comprueba que una ejecución nueva retome la captura sin duplicar eventos.
- **Panel local.** Laravel y Blade muestran hasta 100 accesos recientes de SQLite y aplican filtros por fecha, sitio, ruta, IP, regla y acción. El panel también muestra el último estado que el recolector observó en Caddy y en el origen, y distingue las capturas correctas de las fallidas o atrasadas. La prueba comprueba la autenticación, el acceso solo desde localhost y el escape de las rutas en HTML.

## Qué sigue

La [decisión 0002](decisiones/0002-publicacion-bloqueos.md) define la recarga mediante un socket Unix privado. La prueba local aplicó un `403` para una ruta de prueba, conservó la regla al rechazar una configuración inválida y recuperó el `200` al volver a la base. Una segunda regla recuperó el `200` al vencer sin otra recarga, con Caddy evaluando la hora en cada solicitud.

1. Integrar el publicador local con el panel privado. El publicador recupera la última versión confirmada tras una operación interrumpida, restaura las reglas vigentes de una versión anterior y consulta la configuración activa de Caddy si falla el comando de recarga.
2. Medir cuánto tiempo se conservan los registros con tráfico representativo durante una ejecución prolongada.

El proyecto empezó con el nombre GhostShield. Ahora uso LureProxy en el repositorio y la configuración. Queda por comprobar la disponibilidad del dominio y la marca antes de publicar.
