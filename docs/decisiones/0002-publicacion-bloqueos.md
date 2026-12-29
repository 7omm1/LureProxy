# Decisión 0002. Publicación y reversión de bloqueos

[English](0002-publicacion-bloqueos.en.md)

Cada cambio de reglas se publicará como una configuración completa de Caddy. Un publicador local será el único proceso que pueda recargarla. Usará un socket Unix en un directorio privado, accesible solo a Caddy y al publicador. El panel enviará propuestas de reglas con campos definidos y quedará fuera del directorio del socket. La interfaz de administración de Caddy seguirá desactivada en el Compose de fase 0. [API de Caddy](https://caddyserver.com/docs/api)

## Aplicación

1. El publicador serializa las operaciones y registra la versión propuesta, su autor, motivo y versión de partida. Rechaza propuestas basadas en una versión obsoleta.
2. Genera la configuración completa a partir de una plantilla fija. Valida direcciones, rutas, excepciones y vencimientos antes de invocar `caddy validate`. Una regla debe indicar tanto la ruta como la dirección observada. Las excepciones se evalúan primero.
3. Guarda la configuración candidata y la versión anterior. Aplica la nueva mediante `caddy reload` a través del socket. Si Caddy rechaza la configuración, la versión anterior sigue sirviendo. Si se pierde la respuesta, consulta la configuración activa antes de reintentar.
4. Comprueba una ruta bloqueada y una permitida antes de confirmar la versión activa. Si falla una comprobación, vuelve a cargar la versión anterior. Registra el resultado y la versión que realmente quedó activa. [Comandos de Caddy](https://caddyserver.com/docs/command-line)

El publicador debe comprobar que cada candidata conserva exactamente el socket previsto antes de enviarla. En Caddy 2.10.2, una candidata que omitía el socket cambió el punto de administración al valor predeterminado antes de que Caddy rechazara el resto de la configuración. Las operaciones de recarga tendrán un plazo máximo.

`python3 proxy/render_candidate.py` lee por entrada estándar una propuesta JSON completa con `base_version`, `author`, `reason` y `rules`. Cada regla incluye `id`, `path` literal, `ip` de conexión, `except_ips` (direcciones o redes CIDR) y `expires_at` en segundos Unix. Una lista `rules` vacía genera la configuración base con el socket privado. El comando escribe un Caddyfile candidato por salida estándar. La comparación con la versión activa y el registro de la propuesta corresponden al publicador.

## Simulación sobre accesos guardados

Antes de publicar una propuesta directa, puedes medir el alcance de sus reglas sobre todos los eventos conservados para un sitio:

```bash
python3 proxy/simulate.py --database "$event_db" --site local < propuesta.json
```

La simulación valida la propuesta igual que el generador y compara la ruta literal y la IP de conexión registradas, aplicando las excepciones. Trata las reglas vigentes de la propuesta como si se aplicaran hoy al conjunto histórico. En el JSON, `matched` cuenta las coincidencias y `previously_successful` señala cuántas devolvieron originalmente HTTP 2xx o 3xx. El total cuenta cada solicitud una sola vez. Los conteos por regla pueden solaparse.

El comando abre SQLite en modo lectura y funciona con el proxy detenido. El resultado depende de los eventos conservados y de la IP que observó Caddy. La publicación sigue comprobando la versión de partida y el comportamiento en HTTP por separado.

Para una propuesta de publicación guardada en el panel, usa **Simular propuesta** en la página de su identificador e indica el sitio de los eventos. El panel ejecuta el mismo simulador con Python 3 y muestra el total y el desglose por regla. Para revisar esa misma propuesta por CLI, añade `--submission ID` y usa la variable `LUREPROXY_PUBLISH_STATE` del publicador.

## Reversión y vencimiento

Una reversión publica una nueva versión con las reglas de la versión elegida que sigan vigentes. Al arrancar tras un fallo, el publicador reconcilia los cambios pendientes con la configuración activa antes de aceptar propuestas. El arranque del proxy debe recuperar la última configuración confirmada y excluir reglas ya vencidas. Antes de habilitar bloqueos temporales, hay que comprobar que también vencen si el panel o el publicador se detienen.

Caddy evalúa `int({time.now.unix}) < vencimiento` en cada solicitud. El publicador debe generar el vencimiento como un entero en segundos Unix. Al alcanzar ese instante, la regla deja de coincidir sin recargar la configuración. [Expresiones CEL en Caddy](https://caddyserver.com/docs/caddyfile/matchers#expression) · [Variables de tiempo](https://caddyserver.com/docs/conventions#placeholders)

El primer bloqueo usará la dirección de la conexión. Si Docker agrupa las conexiones bajo la IP de su puerta de enlace, esa señal se limita a observación. Los rechazos se registrarán con el identificador de regla y estado `403`, respetando el filtrado de datos del registro de acceso.

## Publicador local

El publicador experimental serializa las operaciones mediante un bloqueo de archivo. Guarda la propuesta y la configuración adaptada por intento, valida la candidata con Caddy y recarga por el socket privado. Las comprobaciones HTTP se ejecutan desde el contenedor. Si fallan, recarga la versión confirmada. Si una operación quedó pendiente, el siguiente intento vuelve a cargar la versión confirmada antes de comprobar la versión de partida. El arranque del proxy lee el mismo puntero `current` del directorio de estado.

Si el comando de recarga falla, el publicador consulta `GET /config/` por el mismo socket Unix y compara el JSON activo con el que pidió cargar. Si coinciden, continúa con las comprobaciones HTTP antes de confirmar. Si difieren o la consulta falla, intenta restaurar la versión confirmada. Si tampoco puede verificar la restauración, conserva el intento pendiente para recuperarlo en la siguiente ejecución. [API de configuración de Caddy](https://caddyserver.com/docs/api#get-configpath)

El overlay es opcional y usa un directorio privado de estado por proyecto. Para un ensayo aislado, crea uno con `mktemp -d` y conserva el mismo valor en `LUREPROXY_PUBLISH_STATE` al publicar y al recrear el contenedor. La primera propuesta usa `base_version: 0`. Las reglas de prueba deben coincidir con la IP de conexión de la sonda dentro del contenedor.

El host necesita `setfacl` y soporte para ACL POSIX. Reserva el GID 10001 para el proxy. Ejecuta `--prepare-state` como usuario del publicador antes del primer arranque y al actualizar un estado existente. Usa un directorio dedicado. La preparación sustituye su ACL de acceso y elimina su ACL predeterminada. El grupo del proxy puede recorrer el directorio de estado y los de versiones y leer la configuración confirmada de Caddy.

```bash
export LUREPROXY_PUBLISH_STATE=$(mktemp -d)
export COMPOSE_PROJECT_NAME=lureproxy-publisher-local
export LUREPROXY_PORT=18443
python3 proxy/publish.py --prepare-state
docker compose -f compose.yaml -f proxy/publisher.compose.yaml up -d
python3 proxy/publish.py --compose-file compose.yaml \
  --compose-file proxy/publisher.compose.yaml --allow-path / \
  --block-path /reload-check < propuesta.json
```

Para restaurar las reglas de una versión confirmada, usa `--rollback-to N` y envía un objeto JSON con `base_version`, `author` y `reason`. `base_version` identifica la versión activa que esperas encontrar. La operación vuelve a generar la candidata con las reglas del historial que sigan vigentes, aplica las mismas comprobaciones HTTP y guarda el número de origen en `rollback_to`. La versión `0` restaura la configuración base sin reglas. Usa `--block-path` si quedan reglas vigentes.

`bash tests/reload.sh` comprueba la recarga, el rechazo de propuestas obsoletas, la reversión si falla una comprobación HTTP y la recuperación de una operación pendiente. También verifica la ruta exacta, las excepciones, el vencimiento y la recuperación de la versión confirmada al recrear el contenedor tras una recarga sin confirmar. Cubre la reversión manual antes y después del vencimiento y simula la pérdida de la respuesta antes y después de aplicar la recarga.

La misma prueba usa el [conjunto de solicitudes legítimas](../../tests/legitimate-requests.json) mientras está activa la regla temporal para `/reload-check`. Desde la misma IP de conexión, la ruta de control debe devolver `403` antes y después del conjunto. Las solicitudes legítimas deben recibir sus estados previstos y, donde corresponda, el contenido esperado del origen o del señuelo.

La pestaña **Reglas** del panel local lee `current`, `pending` y el historial del mismo `LUREPROXY_PUBLISH_STATE`. Para proponer un cambio, envía el conjunto completo de reglas como arreglo JSON. Para pedir una reversión, elige la versión a restaurar. El panel guarda la solicitud en `requests/<id>.json` con el autor autenticado y la versión confirmada que se mostró en el formulario. La solicitud permanece disponible para revisión.

**Solicitudes guardadas** muestra hasta 30 entradas recientes, con su autor, motivo, versión de partida y tipo de operación. Abre el identificador para revisar las reglas propuestas o la versión que pide restaurar la solicitud. Los intentos de publicación que conservan el identificador enlazan al mismo detalle.

Desde el proyecto Compose del publicador, revisa el archivo por su identificador y procesa la solicitud con `--submission`. Este ejemplo corresponde a una propuesta que debe bloquear `/reload-check` y permitir `/`.

```bash
read -r request_id
cat "$LUREPROXY_PUBLISH_STATE/requests/$request_id.json"
python3 proxy/publish.py --compose-file compose.yaml \
  --compose-file proxy/publisher.compose.yaml --allow-path / \
  --block-path /reload-check --submission "$request_id"
```

Para una solicitud sin reglas vigentes, omite `--block-path` y comprueba la ruta que debe quedar accesible con `--allow-path`. El publicador vuelve a comprobar la versión de partida y registra el identificador de la solicitud junto con el resultado si llega a intentar la recarga.
