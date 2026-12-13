# Seguimiento

## Estado actual — fase 0 iniciada

- Proyecto inicial para ejecución local con Docker Compose, Caddy, origen de ejemplo y tres rutas señuelo.
- Registro JSON con IP de conexión, método y ruta sin consulta; se eliminan los datos de solicitud y cabeceras de respuesta del registro.
- Configuración Caddy validada con Caddy 2.10.2. Se comprobó localmente HTTPS, proxy, señuelo con origen detenido y filtrado de valores sensibles de ejemplo.
- `tests/smoke.sh` pasó con Docker Compose en [GitHub Actions](https://github.com/7omm1/LureProxy/actions/runs/49069809208) el 13 de diciembre de 2026. Verificó HTTPS hacia el origen, respuesta de señuelos incluso con el origen detenido, ausencia de puerto publicado para el origen y filtrado de valores sensibles de ejemplo en los registros. Docker no está instalado en el equipo local, por lo que todavía falta probarlo allí.
- El proxy se publica solo en localhost. No hay panel, reglas de bloqueo ni protección DDoS. No desplegar en Internet.

## Próximos pasos

1. Instalar o disponer de Docker y Docker Compose en el equipo local y ejecutar `./tests/smoke.sh`.
2. Ampliar la verificación del aislamiento de red y de los límites de los registros más allá de la prueba básica.
3. Definir y probar la configuración segura de límites y futura aplicación de bloqueos en Caddy antes de iniciar el panel.
4. Revisar el plan y actualizar estas notas después de cada cambio relevante o decisión.

## Nombre del proyecto

El proyecto se renombró de GhostShield a LureProxy; se actualizaron la carpeta, la documentación y las variables de configuración. Aún falta comprobar disponibilidad de marcas y dominio antes de publicarlo.
