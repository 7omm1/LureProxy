# Seguimiento

## Estado actual — fase 0 iniciada

- Proyecto inicial para ejecución local con Docker Compose, Caddy, origen de ejemplo y tres rutas señuelo.
- Registro JSON con IP de conexión, método y ruta sin consulta; se eliminan los datos de solicitud y cabeceras de respuesta del registro.
- Configuración Caddy validada con Caddy 2.10.2. Se comprobó localmente HTTPS, proxy, señuelo con origen detenido y filtrado de valores sensibles de ejemplo.
- `tests/smoke.sh` y flujo de GitHub Actions preparados; no se han ejecutado con Docker porque no está instalado en el entorno de trabajo.
- El proxy se publica solo en localhost. No hay panel, reglas de bloqueo ni protección DDoS. No desplegar en Internet.

## Próximos pasos

1. Instalar o disponer de Docker y Docker Compose, ejecutar `./tests/smoke.sh` y corregir lo que resulte necesario.
2. Verificar aislamiento de red, comportamiento de registros y sus límites con Docker real.
3. Definir y probar la configuración segura de límites y futura aplicación de bloqueos en Caddy antes de iniciar el panel.
4. Revisar el plan y actualizar estas notas después de cada cambio relevante o decisión.

## Nombre del proyecto

El proyecto se renombró de GhostShield a LureProxy; se actualizaron la carpeta, la documentación y las variables de configuración. Aún falta comprobar disponibilidad de marcas y dominio antes de publicarlo.
