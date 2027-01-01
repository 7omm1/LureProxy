# LureProxy v0.3.0 — piloto de un solo origen

**Mantén cerrado el ingreso público.** Esta versión prepara un piloto supervisado con un dominio y un origen HTTP en el mismo host Docker. Las pruebas locales no acreditan el aislamiento del servidor ni la emisión de certificados públicos.

## Cambios

- La demo sigue en loopback. El [piloto privado](private-origin.md) usa rutas estáticas, desactiva la API administrativa y rechaza el montaje del publicador. El verificador comprueba la red interna exclusiva y la resolución del origen desde el proxy.
- El perfil público opcional sustituye el puerto de loopback por **80 y 443 TCP en todas las interfaces**. Usa ACME de producción y volúmenes separados por proyecto y dominio. CI fija las acciones por SHA y valida Python y Compose.
- El proxy privado y el público disponen de 1 CPU, 256 MiB y 128 procesos o hilos. El límite de 1 MiB se extiende a los señuelos. Si se desconoce el tamaño, solo se aplica al leer el cuerpo. Hacia el origen se permiten 2 s para conectar, 5 s para recibir cabeceras y 15 s por lectura o escritura. Hacia el cliente, escritura e inactividad tienen 30 s cada una.
- El piloto admite hasta 128 conexiones por listener TCP. Los clientes HTTPS comparten un presupuesto de 200 solicitudes por segundo, con una ráfaga de 100 y hasta 32 solicitudes concurrentes. Caddy usa UID y GID 10001 y descarta todas las capacidades Linux.
- El panel exporta hasta 10.000 filas CSV o JSON y agrupa los 50.000 eventos coincidentes más recientes del día UTC. Si se omiten filas o se alcanza el límite de agrupación, la descarga incluye `X-LureProxy-Truncated: 1`. Acota los filtros antes de interpretar los totales.

## Riesgos abiertos

- El presupuesto compartido del piloto puede agotar la capacidad disponible para solicitudes legítimas. Las cargas grandes y las respuestas lentas pueden fallar. La presión de memoria puede reiniciar el proxy. Los topes de filas tampoco limitan el tiempo de consulta ni los bytes de almacenamiento temporal.
- El operador controla el aislamiento externo IPv4 e IPv6. El tramo interno usa HTTP y los volúmenes TLS admiten escritura. El panel y el publicador dinámico quedan fuera del piloto.
- La rotación de Docker puede eliminar accesos antes de su captura. La retención de SQLite solo cubre datos ya importados. Protege las IP, las rutas y las copias de seguridad.

## Antes de abrir el ingreso

1. Bloquea el ingreso en el perímetro, restringe la administración y guarda el DNS y la configuración anteriores. Comprueba los registros A y AAAA. Conecta el origen solo a una red Docker interna dedicada, sin puertos publicados ni accesos alternativos.
2. Usa Compose 2.24.4 o posterior. Define `LUREPROXY_ORIGIN_NETWORK`, `LUREPROXY_UPSTREAM` (nombre y puerto), `LUREPROXY_DOMAIN` y `ORIGIN_CONTAINER`. Revisa el resultado de `docker compose -f compose.private-origin.yaml -f compose.public.yaml config`. Excluye la demo, staging y el publicador. Confirma las rutas, el dominio, los volúmenes y que solo el proxy publica puertos.
3. Tras arrancar con el perímetro cerrado, verifica el contenedor efectivo. Repite la comprobación después de cada recreación. Detén el despliegue si falla.

   ```bash
   proxy_id=$(docker compose -f compose.private-origin.yaml -f compose.public.yaml ps -q proxy)
   python3 proxy/check_private_origin.py --network "$LUREPROXY_ORIGIN_NETWORK" \
     --proxy "$proxy_id" --origin "$ORIGIN_CONTAINER"
   ```

4. Desde fuera, comprueba por IPv4 e IPv6 que el origen sigue inaccesible. Verifica UID y GID 10001, `read_only`, `cap_drop: [ALL]`, `no-new-privileges`, el ajuste `net.ipv4.ip_unprivileged_port_start=80` y los permisos de claves y rutas. Prueba en privado la aplicación, los señuelos, las subidas, los tiempos de respuesta, la captura y la restauración. Dimensiona la protección de tasa y conexiones, el disco y las alertas.
5. En una ventana controlada para ACME, habilita únicamente 80 y 443 TCP del proxy. Antes de admitir tráfico de clientes, verifica redirección, nombre y cadena TLS, persistencia tras reinicio y supervisión de renovación. Si falla el aislamiento, TLS o el enrutamiento, cierra el ingreso y restaura el destino aprobado sin publicar el origen.
