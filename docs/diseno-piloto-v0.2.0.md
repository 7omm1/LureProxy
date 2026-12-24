# Diseño del piloto público de v0.2.0

[English](pilot-design-v0.2.0.en.md)

Este es un diseño por implementar y verificar, no una guía para desplegar la versión actual. El [alcance](alcance-v0.2.0.md) define los criterios de salida; el [modelo de amenazas del prototipo](threat-model.md) sigue describiendo lo que existe hoy. No exponer la configuración actual a Internet.

## Topología inicial

```text
Internet ── TCP 80/443 ──> proxy en servidor Linux ── red privada ──> origen propio
                                  │
                                  └── logs Docker ──> recolector ──> SQLite
                                                                         │
operador ── SSH o VPN privada ──> panel en loopback ──────────────────────┘
```

El piloto admite un dominio y un origen HTTP en una red privada Docker del mismo host, administrado por el operador. El origen no publica puertos en el host. El proxy tiene acceso a esa red y a Internet para certificados; el origen no necesita acceso a la red pública del proxy. La red Docker no es una frontera frente al administrador del host ni otros procesos con acceso a Docker. CDN, otros proxies delante de LureProxy y orígenes externos quedan fuera de esta primera topología; se podrán diseñar y verificar después.

El proxy público recibirá HTTP para validación y redirección a HTTPS, y HTTPS para el sitio. El dominio deberá apuntar al servidor y el operador deberá permitir los puertos necesarios en su firewall y proveedor. Se usarán certificados públicos con renovación automática y almacenamiento persistente protegido; antes del piloto hay que probar emisión, renovación y recuperación, sin asumir que basta con abrir puertos. El proxy reenviará las rutas ordinarias al origen y responderá a señuelos explícitamente seleccionados, sin bloquear visitantes automáticamente.

El panel y cualquier API administrativa escucharán en loopback o estarán confinados a un canal privado administrado por el operador. El acceso remoto usará SSH con reenvío local o una VPN administrada por el operador; el panel conservará su autenticación. No se publicarán puertos de administración en Compose ni rutas administrativas en el proxy público. La seguridad de SSH, VPN, host y credenciales es responsabilidad del operador. El recolector y el panel no serán dependencias para servir solicitudes.

Los registros del proxy seguirán en Docker y el recolector los leerá desde el host. La base SQLite, los secretos, las copias, los datos de certificados y cualquier estado administrativo deberán estar en rutas privadas con permisos mínimos. El acceso al socket de Docker equivale a un privilegio elevado: no se entregará al panel ni a servicios públicos; se documentarán los permisos efectivos del recolector. El publicador experimental de bloqueos no forma parte del recorrido del piloto.

## Riesgos y pruebas pendientes

| Riesgo o fallo | Control previsto y evidencia requerida |
| --- | --- |
| Acceso directo al origen o al panel | No publicar sus puertos; inspeccionar Compose y firewall y probar desde una máquina externa IPv4 e IPv6 cuando estén habilitadas. Comprobar también que la aplicación no ofrece una ruta alternativa al origen. |
| DNS, TLS o renovación fallidos | Verificar resolución y HTTPS con nombre de dominio y CA confiable; ensayar renovación y recuperación con un entorno de pruebas adecuado, registrar resultados y alertar antes del vencimiento. |
| IP o cabeceras falsificadas | En la topología directa, registrar la IP de conexión y no confiar en cabeceras entrantes para atribución. Probar cabeceras falsificadas y documentar qué recibe el origen; revisar la configuración antes de admitir proxies intermediarios. |
| Filtración de datos | Probar que consultas, cabeceras y cuerpos no aparecen en logs; las rutas y direcciones pueden contener datos sensibles. Establecer retención y borrado para logs, SQLite y copias, permisos y recuperación de respaldo. |
| Agotamiento o pérdida de eventos | Definir límites de recursos y alertas para proxy, host, logs y base; medir comportamiento ante carga, disco lleno y caída del recolector, incluidos eventos perdidos por rotación. Ningún límite local garantiza defensa frente a DDoS volumétrico. |
| Interrupción del sitio o falso positivo | Comprobar que señuelos no coinciden con rutas legítimas y que sesiones, formularios, cargas y WebSocket del sitio funcionan. Sin bloqueos automáticos. Probar regreso al origen y tener en cuenta propagación DNS y certificados. |
| Compromiso de administración o Docker | Verificar desde fuera que panel y API no responden; comprobar autenticación y permisos locales. Limitar acceso SSH/VPN, secretos y socket de Docker; registrar dependencias de confianza y revisar privilegios antes del piloto. |
| Dependencias vulnerables o fallo de actualización | Auditar dependencias y escanear imágenes en el commit de release; documentar actualización, copias y reversión y probarlas sobre una instalación aislada. |

Antes de cualquier tráfico real se requiere una revisión de seguridad específica, pruebas de extremo a extremo en un servidor limpio y un piloto autorizado. No están verificados aún el despliegue público, los controles de recursos, la renovación ni la recuperación en esta topología.
