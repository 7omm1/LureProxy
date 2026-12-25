<h1><img src="assets/lureproxy-logo.jpeg" alt="" width="52" align="center"> LureProxy</h1>

[English](README.md)

LureProxy es un proxy de observación local que ayuda a examinar tráfico automatizado mediante rutas señuelo. Usa Caddy, un recolector de eventos en SQLite y un panel privado para consultar actividad, simular reglas y solicitar su publicación o reversión.

**[v0.3.0 en preparación](docs/release-v0.3.0.md).** La demo sigue en loopback. El piloto experimental de un solo origen tiene un perfil público opcional que publica 80 y 443 TCP en todas las interfaces. Mantén cerrado el ingreso hasta completar las verificaciones del operador.

## Requisitos y ejecución

Se necesita Docker con Compose. Desde este directorio:

Las imágenes base del proxy y del origen de ejemplo están fijadas por digest en `proxy/Dockerfile` y `examples/Dockerfile`. Ambas incluyen actualizaciones de seguridad de Alpine fijadas por versión; el origen se construye sin `pip`, que no necesita para ejecutar el ejemplo. Para actualizar las bases o paquetes, verifica las versiones oficiales, cambia las referencias y ejecuta las pruebas antes de desplegar. Los paquetes fijados deben seguir disponibles en el repositorio de Alpine para reconstruir la imagen.

```bash
cp .env.example .env
docker compose up -d
```

### Verificar HTTPS local

Caddy emite el certificado de `localhost` con su CA interna. Copia el certificado público de esa CA y pásalo a curl para verificar tanto la cadena de confianza como el nombre del servidor. La confianza queda limitada a esos comandos.

```bash
ca_dir=$(mktemp -d)
for intento in {1..20}; do
  if docker compose exec -T proxy cat /data/caddy/pki/authorities/local/root.crt \
    > "$ca_dir/caddy-root.crt" 2>/dev/null; then
    break
  fi
  sleep 1
done
curl --fail --cacert "$ca_dir/caddy-root.crt" https://localhost:8443/
curl --fail --cacert "$ca_dir/caddy-root.crt" https://localhost:8443/admin-old
docker compose logs proxy
```

El volumen `caddy_data` conserva la CA al reiniciar o recrear el contenedor. Si eliminas los volúmenes con `docker compose down -v`, Caddy generará otra CA al volver a arrancar y tendrás que volver a copiar su certificado público.

El proxy solo escucha en `127.0.0.1`. La app de ejemplo no publica puertos. Las rutas señuelo son `/admin-old`, `/backup.zip` y `/.env`.

Para usar otras rutas en una instalación local, copia `proxy/decoy-routes.caddy` a un archivo propio y cambia la lista de rutas literales de `@decoy path`. Comprueba primero que las rutas nuevas estén libres en el origen. Quita una ruta de la lista para devolverla al origen.

```bash
LUREPROXY_DECOY_ROUTES=./mis-senuelos.caddy docker compose up -d --force-recreate proxy
```

Guarda `LUREPROXY_DECOY_ROUTES` en el `.env` local si quieres reutilizar esa configuración. Si usas el publicador y ya existe una versión confirmada, el proxy arranca con esa versión. La lista nueva entra en vigor al confirmar la siguiente publicación usando el mismo archivo de rutas.

Los logs JSON incluyen IP de conexión, método y ruta sin consulta; no incluyen encabezados, cookies ni cuerpos. La ruta podría contener secretos si se incluyen en ella: no usar datos reales. La IP es la del último salto, no necesariamente la del visitante original. El servicio no confía en cabeceras reenviadas ni identifica al atacante. Docker rota los registros del proxy con un umbral de 10 MB y conserva hasta tres archivos; esto limita su crecimiento, pero no garantiza una retención por tiempo ni limita otros usos de disco.

Ejecutar pruebas y limpiar sus contenedores y volúmenes aislados:

```bash
./tests/smoke.sh
./tests/log-rotation.sh
```

La segunda prueba usa un umbral de rotación reducido y envía tres tandas de 200 solicitudes locales con hasta ocho conexiones concurrentes. Después de cada tanda comprueba el número y el tamaño de los archivos y verifica que el registro más reciente siga disponible y el de la tanda anterior haya salido de la rotación. Ambas requieren Python 3 y curl además de Docker Compose.

Para repetir la prueba con el umbral habitual de 10 MB, ejecuta `./tests/log-rotation.sh --default-limit`. Esta variante envía 12 600 solicitudes de carga con rutas sintéticas largas y muestra el espacio ocupado por los archivos tras cada tanda.

En ambas variantes, la prueba hace una captura inicial, deja el recolector detenido durante las tres tandas y luego lo reanuda. El resumen distingue cuántos accesos se atendieron, cuántos pudo recuperar SQLite y cuántos salieron de la rotación de Docker antes de la relectura.

Para medir cuánto historial conserva Docker con rutas cortas, ejecuta `python3 tests/measure-log-retention.py`. La prueba usa un proyecto Compose aislado en localhost, genera tráfico sintético durante cinco minutos y mide el intervalo entre el acceso más antiguo y el más reciente que siguen disponibles. El resultado incluye la tasa real, los errores, el tamaño de los archivos y si Docker conservó el marcador inicial. Puedes ajustar la carga con `--seconds`, `--rate` y `--workers`.

Para comparar el rendimiento local, ejecuta `python3 tests/measure-proxy-performance.py`. El ensayo usa la misma mezcla sintética para el origen por HTTP, Caddy básico por HTTPS y LureProxy con señuelos y registros. Reporta p50, p95 y p99 de las solicitudes exitosas, tasa real y errores, y cuenta los accesos que permanecen en los logs de la última tanda. Usa `--seconds`, `--rate`, `--workers` y `--port` para repetirlo con otros parámetros. El origen publica un puerto de loopback solo en el proyecto temporal de la prueba.

Añade `--sample-resources` para registrar la CPU media y máxima de las muestras y la mayor memoria observada por contenedor. Para dar tiempo a Docker a recoger varias muestras, usa una tanda como `--seconds 30`. El informe incluye el número de muestras y los errores del muestreo.

Para detener la instancia manual: `docker compose down`. Para eliminar también sus certificados de prueba: `docker compose down -v`.

## Importación local de eventos

Con el proxy en ejecución, usa Python 3 para importar los accesos que Docker conserva a una base SQLite. Reutiliza la misma base y el mismo identificador de sitio al repetir la importación.

```bash
event_db=$(mktemp -d)/events.sqlite
docker compose logs --timestamps --no-log-prefix --no-color proxy |
  python3 events/import_logs.py --database "$event_db" --site local
```

El importador informa cuántos eventos insertó, cuántos ya estaban en la base y cuántas líneas ignoró o descartó. Guarda la hora UTC de Docker, el sitio, la IP de conexión, el método, la ruta sin consulta, el estado y el identificador de regla cuando existe.

Para recogerlos continuamente en un proceso local, ejecuta el recolector desde el mismo proyecto Compose. Reutiliza la base y el identificador de sitio al reiniciarlo.

```bash
python3 events/collect.py --database "$event_db" --site local --interval 15
```

Sin `--interval`, el comando hace una sola lectura. El recolector guarda el último punto de lectura exitoso por sitio y vuelve a leer un tramo corto al reanudar. Los registros que Docker haya rotado antes de la captura quedan fuera de la base.

Cada lectura de logs tiene un plazo de 60 segundos y un límite de 64 MiB en un archivo temporal local; debe haber espacio suficiente para la captura. Si Docker falla o se supera alguno de esos límites, se descarta la captura, se registra el fallo y la ejecución periódica vuelve a intentarlo en el siguiente intervalo. Si los logs conservados superan el límite, reduce su volumen o la ventana de rotación, o aumenta el límite con `--max-snapshot-mib 128` (admite de 1 a 1024 MiB). Reserva espacio temporal suficiente para el límite elegido.

La retención de SQLite es opcional. Añade `--retention-days 30` al recolector o al importador para conservar 30 días de accesos del sitio indicado. Al iniciar cada lectura, el comando elimina las filas anteriores al corte UTC y omite esos eventos si reaparecen en los logs. La salida JSON incluye `pruned` para las filas eliminadas y `expired` para las entradas omitidas por antigüedad. Mantén la misma opción en cada proceso que escriba accesos para ese sitio. Con el recolector detenido, la limpieza se reanuda en la próxima lectura. SQLite puede reutilizar el espacio liberado dentro de la base.

Usa 30 días como punto de partida para la retención en SQLite y ajústalos al espacio disponible y al historial que necesites. Con `max-size: 10m` y `max-file: 3`, Docker conserva hasta tres archivos de logs del proxy y la ventana disponible varía con el tráfico. Mídela bajo la carga máxima esperada y mantén el intervalo de captura y las interrupciones muy por debajo de esa ventana. La retención de SQLite se aplica a eventos capturados. Cuando Docker elimina un archivo rotado, el recolector no puede recuperar los eventos que quedaron sin capturar.

### Copia y restauración de eventos

Puedes crear una copia consistente mientras el recolector escribe. El destino debe ser un archivo nuevo en un directorio existente.

```bash
python3 events/backup.py "$event_db" /ruta/privada/eventos-copia.sqlite
```

El comando copia los eventos, los puntos de lectura y el estado del recolector. Comprueba la integridad de SQLite antes de publicar el archivo, con permisos `0600`. El plazo de retención de los accesos también debe aplicarse a las copias que guardes.

Para restaurar, usa la copia como origen y crea otra base en una ruta nueva:

```bash
python3 events/backup.py /ruta/privada/eventos-copia.sqlite /ruta/privada/eventos-restaurados.sqlite
```

Detén el recolector anterior y vuelve a iniciarlo con la ruta restaurada en `--database`, el mismo `--site` y la política de retención que ya usabas. Reinicia el panel con esa ruta en `LUREPROXY_PANEL_DATABASE`. El recolector reanuda la captura desde el punto incluido en la copia y puede recuperar los accesos posteriores que Docker aún conserve.

## Panel local de accesos

El panel usa Laravel y Blade. Requiere Composer y PHP 8.4.1 o posterior con `pdo_sqlite`. Después de importar eventos, usa la ruta absoluta de la misma base SQLite para abrir los accesos recientes en modo de solo lectura.

```bash
composer install --working-dir=panel
export LUREPROXY_PANEL_DATABASE="$event_db"
read -r -s -p 'Contraseña local del panel (24 caracteres como mínimo): ' LUREPROXY_PANEL_PASSWORD
printf '\n'
export LUREPROXY_PANEL_PASSWORD
php -S 127.0.0.1:8090 -t panel/public
```

Abre `http://127.0.0.1:8090` e inicia sesión como `lureproxy` con la contraseña elegida. El panel se abre en inglés; usa los enlaces de idioma para elegir español o inglés. Una cookie del navegador recuerda la selección durante un año. Puedes filtrar los accesos por día UTC, sitio, ruta, IP de conexión, regla y acción. El panel muestra 100 coincidencias por página y conserva los filtros al navegar.

Para revisar patrones, elige una ventana de 5, 15 o 60 minutos. El panel aplica los mismos filtros y muestra 100 grupos por página, por sitio, IP de conexión e inicio de ventana UTC, con el total de accesos y bloqueos de cada grupo. Si dejas la fecha en blanco, la agrupación usa el día UTC actual. Los eventos nuevos o eliminados pueden desplazar resultados entre páginas mientras navegas.

Las descargas CSV y JSON incluyen hasta 10.000 filas coincidentes de todas las páginas. La agrupación usa hasta los 50.000 eventos coincidentes más recientes del día UTC elegido. El panel avisa cuando la agrupación alcanza ese límite y las descargas devuelven `X-LureProxy-Truncated: 1` si la exportación omite filas o la agrupación alcanza su límite de entrada. Acota los filtros para obtener resultados completos. El CSV añade un apóstrofo a las celdas de texto que una hoja de cálculo podría interpretar como fórmulas. Usa JSON si necesitas los valores de texto originales.

Si ejecutas el recolector, el panel muestra la última observación de Caddy y del origen en Docker Compose, junto con el estado de la captura. La hora UTC indica cuándo se tomó la muestra. Para una captura periódica, el panel marca que faltan lecturas después de dos intervalos más cinco segundos. La disponibilidad por HTTP se comprueba por separado.

El panel muestra los importados, duplicados y las líneas ignoradas o inválidas de la última captura correcta por sitio. Si usas retención, también muestra los eventos eliminados de SQLite y las entradas omitidas por antigüedad. Un fallo posterior conserva los recuentos de la última captura correcta y actualiza el estado del recolector.

Para recibir alertas locales, añade `--alert-cooldown 300` al recolector periódico. Si falla la captura, se detiene Caddy o el origen, o Docker no puede informar su estado, el recolector escribe un aviso JSON en la salida de errores con `type: collection_alert`. Limita los avisos de advertencia a uno por sitio cada 300 segundos, incluso si el recolector se reinicia con la misma base. Cuando todas las comprobaciones activadas vuelven a estar correctas, emite un aviso de recuperación si había una advertencia abierta.

Añade `--min-free-mib 1024` para medir el espacio disponible en los sistemas de archivos de la base y de los temporales después de cada captura. El panel muestra ambos valores y el umbral. Con alertas activadas, un valor por debajo del umbral produce `storage_low`; una medición no disponible produce `storage_state_unavailable`. Son muestras puntuales, no una reserva ni una cuota. Supervisa por separado los registros de Docker y las copias, especialmente si están en otros sistemas de archivos. Un sistema lleno puede impedir que el recolector guarde el estado o las alertas en SQLite; usa también supervisión independiente del host.

La pestaña **Reglas** muestra la versión confirmada, la vigencia de sus reglas y los 30 intentos de publicación más recientes. Inicia el panel con la misma variable `LUREPROXY_PUBLISH_STATE` del publicador local para consultar el historial y enviar propuestas o solicitudes de reversión. El panel devuelve un identificador para que un operador revise y procese la solicitud desde la línea de comandos. La [decisión 0002](docs/decisiones/0002-publicacion-bloqueos.md) incluye el procedimiento.

## Límites

El proxy configura un presupuesto de 32 KiB para las cabeceras de solicitud. La prueba de integración comprueba que una cabecera de 8 KiB pasa al origen por HTTP/1.1 y HTTP/2, y que una de 64 KiB recibe HTTP 431 por HTTP/1.1. Para ejecutarla, curl debe incluir soporte HTTP/2.

Caddy configura plazos de lectura de 5 s para las cabeceras y 15 s para el cuerpo. Las solicitudes que pasan al origen tienen un límite de cuerpo de 1 MiB. La prueba comprueba por HTTP/1.1 el cierre de conexiones con lecturas incompletas y la respuesta `413` al enviar un cuerpo de 1 MiB más un byte con `Content-Length`.

No hay limitación de peticiones ni protección para despliegue público. La rotación de Docker se rige por tamaño. La captura de la IP puede reflejar el gateway de Docker. No instalar junto a un sitio real sin resolver previamente aislamiento, TLS, políticas de retención y pruebas de seguridad. Ver [modelo de amenazas](docs/threat-model.md).

## Documentación

Consulta el [índice](docs/indice.md), el [plan](docs/plan.md) y el [seguimiento](docs/seguimiento.md).

## Licencia

El código de LureProxy se distribuye bajo la [licencia Apache 2.0](LICENSE).
