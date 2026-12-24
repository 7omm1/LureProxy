# Modelo de amenazas — fase 0

[English](threat-model.en.md)

Para los riesgos y controles aún pendientes del piloto público propuesto, consulta el [diseño de v0.2.0](diseno-piloto-v0.2.0.md).

LureProxy es un prototipo local, no un WAF de producción. Sus activos incluyen la disponibilidad del origen, los registros, la base SQLite y la configuración. Las fronteras principales son cliente/proxy, proxy/origen y operador/panel. El panel requiere autenticación y acceso local; la base y el estado del publicador requieren protección en el host.

| Riesgo | Medida y límite |
| --- | --- |
| Cabeceras de IP falsificadas | Se registra la IP de la conexión; detrás de una CDN será la IP de la CDN. El proxy elimina `Forwarded` y `X-Real-IP`, y Caddy reemplaza `X-Forwarded-For`, `X-Forwarded-Host` y `X-Forwarded-Proto` entrantes cuando no hay un proxy confiable configurado. Otras cabeceras de identidad pueden llegar al origen: no se debe confiar en ellas sin una política verificada por separado. |
| Acceso directo al origen | El origen no publica puertos y está en una red interna; otros servicios con acceso al host o a la red Docker quedan fuera de esta frontera. |
| Credenciales en logs | Se elimina el objeto request y las cabeceras de respuesta; se agrega solo método, IP observada y ruta sin consulta. No introducir secretos en segmentos de ruta: podrían registrarse. |
| Tráfico legítimo que visita señuelos | Solo observación; no se bloquea ni atribuye intención a un solo acceso. |
| Agotamiento por tráfico o logs | Los logs del proxy rotan por tamaño en Docker; esto no limita los demás archivos ni mitiga el agotamiento por tráfico. Usar solo en localhost y supervisar el disco. No protege frente a DDoS. |
| Acceso a API de administración de Caddy | Desactivada en la configuración básica. El publicador opcional utiliza un socket Unix privado; proteger el directorio de estado y limitar el acceso al host. |
| Vulnerabilidades de dependencias | CI audita Composer y analiza las imágenes fijadas por digest. Los hallazgos de gravedad alta o crítica bloquean la comprobación; una imagen fijada necesita actualizarse explícitamente. |

No se debe exponer este prototipo a Internet: faltan límites de tráfico y validación de seguridad para producción. La retención opcional de SQLite y la rotación de logs por tamaño tienen límites distintos; ninguna garantiza por sí sola una retención temporal de todos los eventos.
