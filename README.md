# LureProxy — fase 0

Prototipo local de observación con Caddy, un origen de ejemplo y tres rutas señuelo. No incluye panel, bloqueos ni protección contra DDoS. No lo expongas a Internet ni lo uses en producción.

## Requisitos y ejecución

Se necesita Docker con Compose. Desde este directorio:

```bash
cp .env.example .env
docker compose up -d
curl -k https://localhost:8443/
curl -k https://localhost:8443/admin-old
docker compose logs proxy
```

El certificado local de Caddy es autofirmado por su autoridad interna; `-k` se usa únicamente para esta prueba local y desactiva la verificación TLS. El proxy solo escucha en `127.0.0.1`. La app de ejemplo no publica puertos. Las rutas señuelo son `/admin-old`, `/backup.zip` y `/.env`.

Los logs JSON incluyen IP de conexión, método y ruta sin consulta; no incluyen encabezados, cookies ni cuerpos. La ruta podría contener secretos si se incluyen en ella: no usar datos reales. La IP es la del último salto, no necesariamente la del visitante original. El servicio no confía en cabeceras reenviadas ni identifica al atacante. Docker rota los registros del proxy con hasta tres archivos de 10 MB; esto limita su crecimiento, pero no garantiza una retención por tiempo ni limita otros usos de disco.

Ejecutar pruebas y limpiar sus contenedores y volúmenes aislados:

```bash
./tests/smoke.sh
./tests/log-rotation.sh
```

La segunda prueba usa un límite de logs reducido y genera tráfico local para comprobar la rotación. Ambas requieren Python 3 y curl además de Docker Compose.

Para detener la instancia manual: `docker compose down`. Para eliminar también sus certificados de prueba: `docker compose down -v`.

## Límites

No hay limitación de peticiones, retención de registros por tiempo, interfaz de administración ni protección para despliegue público. La captura de la IP puede reflejar el gateway de Docker. No instalar junto a un sitio real sin resolver previamente aislamiento, TLS, políticas de retención y pruebas de seguridad. Ver [modelo de amenazas](docs/threat-model.md).

## Documentación

Consulta el [índice](docs/indice.md), el [plan](docs/plan.md) y el [seguimiento](docs/seguimiento.md). Las notas Markdown también se pueden abrir con Obsidian.
