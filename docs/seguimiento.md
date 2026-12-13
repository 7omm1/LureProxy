# Seguimiento

## Estado actual — fase 0 iniciada

- Proyecto inicial para ejecución local con Docker Compose, Caddy, origen de ejemplo y tres rutas señuelo.
- Registro JSON con IP de conexión, método y ruta sin consulta; se eliminan los datos de solicitud y cabeceras de respuesta del registro.
- Configuración Caddy validada con Caddy 2.10.2. Se comprobó localmente HTTPS, proxy, señuelo con origen detenido y filtrado de valores sensibles de ejemplo.
- `tests/smoke.sh` pasó con Docker Compose en el equipo local y en [GitHub Actions](https://github.com/7omm1/LureProxy/actions/runs/49069809208) el 13 de diciembre de 2026. Verificó HTTPS hacia el origen, respuesta de señuelos incluso con el origen detenido, ausencia de puerto publicado para el origen y filtrado de valores sensibles de ejemplo en los registros.
- La prueba local ampliada comprobó las tres rutas señuelo, el enlace del puerto del proxy a `127.0.0.1`, la respuesta 405 a POST en el señuelo y la ausencia en los logs de un cuerpo y una cabecera `X-Forwarded-For` de prueba. Estas comprobaciones no constituyen una auditoría completa de aislamiento ni privacidad.
- También comprueba que el origen solo pertenece a la red interna de backend y analiza el evento JSON del POST: estado, dirección observada distinta de la cabecera falsificada y ausencia de campos de solicitud y cabeceras de respuesta.
- Con el origen detenido, el señuelo sigue respondiendo y el tráfico hacia el origen recibe 502; al reiniciar el origen, el proxy recupera el encaminamiento. Comprobado localmente con Docker Compose.
- Docker configura la rotación de logs del proxy en tres archivos de hasta 10 MB. Una prueba local aislada genera tráfico con un límite reducido de 4 KB y verifica que se conserven tres archivos; no comprueba la retención temporal ni una carga prolongada.
- El proxy se publica solo en localhost. No hay panel, reglas de bloqueo ni protección DDoS. No desplegar en Internet.

## Próximos pasos

1. Ampliar la verificación del aislamiento de red y de los límites de los registros más allá de la prueba básica.
2. Definir y probar la configuración segura de límites y futura aplicación de bloqueos en Caddy antes de iniciar el panel.
3. Revisar el plan y actualizar estas notas después de cada cambio relevante o decisión.

## Nombre del proyecto

El proyecto se renombró de GhostShield a LureProxy; se actualizaron la carpeta, la documentación y las variables de configuración. Aún falta comprobar disponibilidad de marcas y dominio antes de publicarlo.
