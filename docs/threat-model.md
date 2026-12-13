# Modelo de amenazas — fase 0

LureProxy es un prototipo de observación local, no un WAF. Activos: disponibilidad del origen, registros y configuración. Fronteras: cliente/proxy y proxy/origen. El panel y la base de datos aún no existen.

| Riesgo | Medida y límite |
| --- | --- |
| Cabeceras de IP falsificadas | Se registra la IP de la conexión; no se confía en cabeceras reenviadas. Detrás de una CDN esta será la IP de la CDN. |
| Acceso directo al origen | El origen no publica puertos y está en una red interna; otros servicios con acceso al host o a la red Docker quedan fuera de esta frontera. |
| Credenciales en logs | Se elimina el objeto request y las cabeceras de respuesta; se agrega solo método, IP observada y ruta sin consulta. No introducir secretos en segmentos de ruta: podrían registrarse. |
| Tráfico legítimo que visita señuelos | Solo observación; no se bloquea ni atribuye intención a un solo acceso. |
| Agotamiento por tráfico o logs | Los logs del proxy rotan por tamaño en Docker; esto no limita los demás archivos ni mitiga el agotamiento por tráfico. Usar solo en localhost y supervisar el disco. No protege frente a DDoS. |
| Acceso a API de administración de Caddy | API desactivada. |

No se debe exponer este prototipo a Internet: faltan límites de tráfico, retención de logs y endurecimiento de producción.
