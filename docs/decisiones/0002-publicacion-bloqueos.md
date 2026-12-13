# Decisión 0002. Publicación y reversión de bloqueos

Cada cambio de reglas se publicará como una configuración completa de Caddy. Un publicador local será el único proceso que pueda recargarla. Usará un socket Unix en un directorio privado, accesible solo a Caddy y al publicador. El panel enviará propuestas de reglas con campos definidos y quedará fuera del directorio del socket. La interfaz de administración de Caddy seguirá desactivada en el Compose de fase 0. [API de Caddy](https://caddyserver.com/docs/api)

## Aplicación

1. El publicador serializa las operaciones y registra la versión propuesta, su autor, motivo y versión de partida. Rechaza propuestas basadas en una versión obsoleta.
2. Genera la configuración completa a partir de una plantilla fija. Valida direcciones, rutas, excepciones y vencimientos antes de invocar `caddy validate`. Una regla debe indicar tanto la ruta como la dirección observada. Las excepciones se evalúan primero.
3. Guarda la configuración candidata y la versión anterior. Aplica la nueva mediante `caddy reload` a través del socket. Si Caddy rechaza la configuración, la versión anterior sigue sirviendo. Si se pierde la respuesta, consulta la configuración activa antes de reintentar.
4. Comprueba una ruta bloqueada y una permitida antes de confirmar la versión activa. Si falla una comprobación, vuelve a cargar la versión anterior. Registra el resultado y la versión que realmente quedó activa. [Comandos de Caddy](https://caddyserver.com/docs/command-line)

El publicador debe comprobar que cada candidata conserva exactamente el socket previsto antes de enviarla. En Caddy 2.10.2, una candidata que omitía el socket cambió el punto de administración al valor predeterminado antes de que Caddy rechazara el resto de la configuración. Las operaciones de recarga tendrán un plazo máximo.

`python3 proxy/render_candidate.py` lee por entrada estándar una propuesta JSON completa con `base_version`, `author`, `reason` y `rules`. Cada regla incluye `id`, `path` literal, `ip` de conexión, `except_ips` (direcciones o redes CIDR) y `expires_at` en segundos Unix. Una lista `rules` vacía genera la configuración base con el socket privado. El comando escribe un Caddyfile candidato por salida estándar. La comparación con la versión activa y el registro de la propuesta corresponden al publicador.

## Reversión y vencimiento

Una reversión publica una nueva versión con las reglas de la versión elegida que sigan vigentes. Al arrancar tras un fallo, el publicador reconcilia los cambios pendientes con la configuración activa antes de aceptar propuestas. El arranque del proxy debe recuperar la última configuración confirmada y excluir reglas ya vencidas. Antes de habilitar bloqueos temporales, hay que comprobar que también vencen si el panel o el publicador se detienen.

Caddy evalúa `int({time.now.unix}) < vencimiento` en cada solicitud. El publicador debe generar el vencimiento como un entero en segundos Unix. Al alcanzar ese instante, la regla deja de coincidir sin recargar la configuración. [Expresiones CEL en Caddy](https://caddyserver.com/docs/caddyfile/matchers#expression) · [Variables de tiempo](https://caddyserver.com/docs/conventions#placeholders)

El primer bloqueo usará la dirección de la conexión. Si Docker agrupa las conexiones bajo la IP de su puerta de enlace, esa señal se limita a observación. Los rechazos se registrarán con el identificador de regla y estado `403`, respetando el filtrado de datos del registro de acceso.

## Prueba local

`bash tests/reload.sh` habilita un socket dentro de un proyecto Compose aislado. Valida y carga una regla que devuelve `403` para una ruta desde el propio contenedor, verifica que otra ruta y el acceso desde el host siguen disponibles, comprueba que Caddy rechaza una configuración inválida y vuelve a cargar la base.

La prueba simula la confirmación guardando una configuración en el volumen de Caddy después de comprobar las rutas. Aplica otra configuración sin confirmarla y recrea el contenedor. El proxy arranca con la configuración guardada y vuelve a devolver `403`. Luego valida y carga una candidata generada desde JSON, comprueba el bloqueo de la ruta exacta y el acceso desde una dirección exceptuada, y confirma la candidata. La ruta bloqueada pasa de `403` a `200` al vencer sin otra recarga y sigue devolviendo `200` tras recrear el contenedor. Queda pendiente integrar la confirmación y la reconciliación de versiones en el publicador.
