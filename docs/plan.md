# LureProxy — ficha de planificación

> Nombre provisional. Disponibilidad del nombre y marcas no comprobadas.

## 1. Idea y objetivo

LureProxy es una propuesta de servicio de seguridad para sitios web que combina un proxy inverso, detección de patrones sospechosos, rutas señuelo y un panel de incidentes. Su objetivo es ayudar a una persona administradora a observar y reducir tráfico automatizado no deseado sin modificar la aplicación protegida.

El primer producto será instalable en Linux mediante Docker y protegerá un solo sitio. La versión para varios clientes y sitios se plantea como una etapa posterior, no como una capacidad ya implementada. Todo este documento es un plan; aún no se ha construido ni auditado el servicio.

## 2. Problema y público

Muchos sitios pequeños carecen de una vista sencilla de los intentos automatizados que reciben y de una manera clara de establecer límites básicos. LureProxy está pensado para administradores de sitios personales, pequeños equipos y desarrolladores que gestionan aplicaciones propias.

La propuesta diferencial será la explicación: cada evento mostrará qué ocurrió, qué regla intervino y cómo revisar o revertir la decisión. Un modo de observación permitirá estudiar falsos positivos antes de activar bloqueos.

## 3. Funcionamiento general

```text
Visitante o bot
      │ HTTPS
      ▼
Proxy inverso existente y mantenido (TLS, límites y encaminamiento)
      │
      ├── Solicitud a señuelo ──► Respuesta simulada y evento
      ├── Regla bloquea ────────► Respuesta 403/429 y evento
      └── Regla permite ────────► Sitio de origen protegido
                                     │
          Eventos normalizados ◄─────┘
                    │
                    ▼
          Almacenamiento + motor de reglas
                    │
                    ▼
          Panel privado / API / exportación
```

El tráfico pasará por LureProxy antes de llegar al origen. El proxy tomará las decisiones básicas localmente; Laravel administrará configuración y analizará eventos fuera del camino de cada petición. El administrador configurará el dominio, el certificado y la dirección del servidor de origen. Las rutas señuelo responderán con contenido ficticio y no tendrán acceso a cuentas, formularios ni bases de datos reales. No se insertará código en la página del cliente durante el MVP.

## 4. Capacidades principales

### Proxy y protección

- Terminar HTTPS mediante un proxy consolidado, Caddy, y reenviar las solicitudes legítimas al origen.
- Mantener correctamente cabeceras, métodos, respuestas y contenido de la aplicación. Probar WebSocket, cargas de archivos y aplicaciones con sesiones antes de afirmar compatibilidad.
- Aplicar límites de peticiones configurables por IP observada, ruta y ventana de tiempo; diferenciar respuestas 403 y 429.
- Ofrecer modo observación y modo protección por regla. Añadir listas de exclusión y límites de duración para bloqueos, con anulación manual.
- Definir una política explícita para fallos: permitir o rechazar tráfico cuando el componente de decisión no esté disponible. Por defecto, el sitio seguirá disponible si fallan el panel o el procesador, conservando los límites locales del proxy cuando estén implementados; el panel fallará cerrado. La política y sus consecuencias serán visibles al configurar el servicio.

### Señuelos

- Permitir al administrador elegir rutas ficticias, por ejemplo `/admin-old` o `/backup.zip`, y responder con contenido estático controlado.
- Detectar conflictos con rutas reales antes de habilitarlas y permitir desactivar cada señuelo. Una visita a un señuelo es una señal, no prueba definitiva de un ataque.
- Registrar las interacciones sin ejecutar comandos, servir archivos reales ni almacenar contraseñas o cuerpos completos de peticiones por defecto.

### Eventos y detección

- Guardar hora UTC, identificador del sitio, IP de conexión confiable, ruta sin parámetros sensibles, método, código de respuesta, regla, acción y user-agent truncado.
- Distinguir entre un cliente, un proxy conocido y una dirección aportada por cabeceras. Confiar en `Forwarded` o `X-Forwarded-For` únicamente cuando la conexión provenga de proxies configurados explícitamente; nunca aceptarlos directamente de cualquier cliente.
- Agrupar eventos por IP observada y ventana temporal, y explicar si una regla se activó por frecuencia o por acceso a un señuelo. Empezar con reglas transparentes y ajustables, sin atribuir una identidad real al visitante.
- Añadir una cola acotada de eventos para evitar que una avalancha llene la memoria o bloquee el tráfico; contabilizar eventos descartados.

### Panel y API

- Inicio: actividad reciente, solicitudes permitidas y bloqueadas, estado del servicio y avisos.
- Eventos: filtros por fecha, acción, regla, ruta y dirección observada; detalle con motivo de la decisión.
- Reglas y señuelos: crear, simular, activar, desactivar y revertir; cambios registrados en una auditoría.
- Configuración: origen, proxies confiables, retención, listas de exclusión y exportación CSV o JSON.
- API autenticada para consultar eventos y estado; acceso al panel restringido por defecto a localhost o una red administrativa.

## 5. Qué puede y qué no puede identificar

La IP observada puede corresponder a una VPN, proxy, red compartida o proveedor, y no identifica por sí sola a una persona. El user-agent puede ser incompleto o falsificado; cualquier clasificación de dispositivo será una estimación, con nivel de confianza y opción de no mostrarla. No se promete descubrir la IP original detrás de una VPN ni identificar el dispositivo real.

La correlación entre solicitudes se basará primero en reglas explícitas y datos mínimos. Una posible mejora futura sería evaluar señales de comportamiento adicionales, siempre con controles de privacidad, documentación de límites y evaluación de falsos positivos. El servicio no realizará ataques de vuelta ni acceso a dispositivos de terceros.

## 6. Arquitectura propuesta

| Componente | Responsabilidad | Elección inicial |
| --- | --- | --- |
| Proxy (plano de datos) | TLS, encaminamiento, señuelos, límites y bloqueos | Caddy |
| Registro | Accesos en JSON, sin datos sensibles | Logs de Caddy con filtrado |
| Procesador | Analizar logs de forma asíncrona | Worker de Laravel (Fase 1) |
| Panel y API (plano de control) | Administración y consulta, acceso privado | Laravel y Blade (Fase 1) |
| Datos | Eventos, reglas y auditoría | SQLite, en volumen de Docker |

Laravel no decide de forma síncrona en cada petición. Caddy estándar no incluye límites de peticiones HTTP: se elegirá y probará un módulo adicional antes de implementar límites o bloqueos; durante la fase 0 solo se observará el tráfico.

### Estructura inicial (Fase 0)

```text
lureproxy/
├── compose.yaml
├── .env.example
├── .gitignore
├── README.md
├── proxy/Caddyfile
├── decoys/
├── examples/
├── tests/smoke.sh
├── docs/threat-model.md
└── .github/workflows/ci.yml
```

`panel/`, `proxy/Dockerfile` y lo demás se crean cuando hagan falta. Los datos persistentes y secretos no se guardarán en el repositorio.

## 7. Datos, privacidad y seguridad del propio servicio

- Registrar el mínimo necesario. No guardar credenciales, cookies, tokens, cuerpos de formularios ni parámetros de consulta por defecto. Limitar tamaños y escapar contenido al visualizarlo para evitar inyección en el panel.
- Configurar retención y borrado automáticos; por ejemplo, proponer 30 días como valor inicial configurable, no como obligación legal. Documentar copias y borrado de registros y respaldos.
- Restringir acceso administrativo, aplicar contraseñas robustas, MFA cuando esté disponible, control de sesión y auditoría de cambios. Cifrar el tráfico y proteger los archivos de la base de datos y las copias.
- Si se convierte en servicio multiusuario, definir aislamiento por cliente, permisos, autenticación, gestión de claves y retención antes de abrirlo a terceros. Evaluar las obligaciones de privacidad aplicables con asesoría competente.
- Evitar exponer el origen directamente: restringir el acceso al proxy mediante firewall o red privada cuando el despliegue lo permita. Documentar que conocer la IP de origen puede permitir eludir el proxy si no está restringida.
- El sistema no reemplaza una auditoría, actualizaciones, copias de seguridad ni un WAF completo, y no garantiza detener todos los ataques.

## 8. Experiencia de instalación prevista

1. Clonar el repositorio y copiar `.env.example` a un archivo local.
2. Configurar dominio, origen, proxies confiables y credenciales fuera del código fuente.
3. Iniciar el entorno con Docker Compose y verificar que el panel solo sea accesible por la red administrativa.
4. Probar primero con el sitio de ejemplo y activar el modo observación.
5. Dirigir el tráfico del sitio de prueba al proxy, validar HTTPS y funcionamiento de la aplicación.
6. Revisar eventos y probar reglas antes de activar bloqueos. Preparar un procedimiento de reversión hacia el origen.

La configuración DNS y los certificados dependerán de dónde se aloje el servicio. La instalación real y sus comandos se documentarán y verificarán durante la implementación.

## 9. Plan de desarrollo

### Fase 0 — Diseño y prueba técnica

Ampliar el modelo de amenazas inicial, probar Caddy, los señuelos y los logs con un origen de ejemplo. Medir tráfico normal, límites y qué sucede si el motor se detiene. Decidir la política de fallo y documentar compatibilidad.

**Termina cuando:** una solicitud HTTPS de prueba llega al origen, una ruta señuelo responde de forma aislada y los fallos previstos tienen un comportamiento comprobado.

### Fase 1 — MVP para un sitio

Incorporar un conjunto pequeño de señuelos configurables, registros mínimos en SQLite, panel privado, filtro de eventos, modo observación y despliegue con Compose; los límites se incorporarán solo después de elegir y probar el módulo adecuado.

**Termina cuando:** se puede instalar desde cero, registrar y consultar eventos, probar una regla y revertir un bloqueo sin afectar la disponibilidad del sitio de prueba.

### Fase 2 — Operación y confianza

Añadir auditoría administrativa, alertas con límites de frecuencia, exportación, retención automática, métricas de salud y pruebas de carga. Mejorar la documentación de TLS, copias, actualización y restauración.

**Termina cuando:** las pruebas de recuperación, retención, carga y aislamiento pasan, y el administrador puede diagnosticar el estado del servicio.

### Fase 3 — Servicio para varios sitios

Diseñar cuentas, aislamiento por cliente y sitio, almacenamiento PostgreSQL, aprovisionamiento de dominios, API con permisos y límites por cliente. Definir facturación solo si posteriormente se decide ofrecer un servicio comercial.

**Termina cuando:** pruebas independientes demuestran que un cliente no puede consultar ni modificar datos de otro y existen procedimientos de operación y respuesta a incidentes.

### Fase 4 — Mejoras opcionales

Valorar integraciones con gestores de incidentes, reglas compartidas y señales de reputación documentadas. No habilitar fingerprinting invasivo ni bloqueo basado únicamente en reputación sin evaluar privacidad, eficacia y falsos positivos.

## 10. Pruebas y criterios de calidad

- Funcionales: rutas legítimas, señuelos, HTTP/HTTPS, redirecciones, sesiones y carga de archivos con un sitio de prueba.
- Seguridad: aislamiento de señuelos, autenticación, sanitización de eventos, cabeceras de proxy falsificadas y ausencia de secretos en registros.
- Operación: desconexión del motor o de la base de datos, reinicio, restauración de copia y límite de disco y cola.
- Precisión: tráfico normal y automatizado controlado; medir falsos positivos antes de bloquear. Nunca tratar una sola señal como identidad confirmada.
- Rendimiento: medir latencia añadida, volumen de eventos, solicitudes descartadas y consumo de recursos; fijar objetivos solo después de una línea base.
- Portabilidad: instalación limpia en Linux con Docker y pruebas de versiones documentadas.

## 11. Publicación y comunidad

Preparar un README en español e inglés con el problema, captura o demostración real, instalación comprobada, arquitectura y límites. Elegir licencia, añadir guía de contribución y política de seguridad; publicar ejemplos reproducibles y un historial de cambios. Evitar datos inventados, afirmaciones de protección total y capturas que simulen funciones no implementadas.

Posibles etiquetas del repositorio: `cybersecurity`, `honeypot`, `reverse-proxy`, `security-monitoring`, `laravel` y `docker`. Las estrellas dependen de la utilidad, calidad, mantenimiento y difusión; no hay garantía de obtenerlas.

## 12. Decisiones pendientes

- Nombre definitivo y comprobación de disponibilidad.
- Cómo aplicará el panel los bloqueos temporales en Caddy; resolver antes de empezar la fase 1.
- Política por defecto ante fallos y modelo de acceso administrativo.
- Licencia, plazos y alcance de soporte para distintas aplicaciones.
- Si la primera publicación será exclusivamente autoalojada o si habrá un servicio gestionado posteriormente.

## 13. Modelo de amenazas inicial

| Amenaza | Mitigación |
| --- | --- |
| Falsificar `X-Forwarded-For` | Confiar solo en proxies configurados |
| Saltarse el proxy hacia el origen | No publicar el puerto del origen; restringir también el acceso si el origen está fuera de Docker |
| XSS o inyección CSV mediante registros | Escapar en el panel y sanear la exportación |
| Provocar bloqueos desde una web ajena | No bloquear por un solo señuelo |
| Saturar el servicio o llenar el disco | Límites, timeouts y rotación de logs |
| Acceso no autorizado al panel o a la API de Caddy | Acceso privado y autenticación; no exponer la API |

## 14. Primer hito

1. HTTPS local llega a la app de ejemplo a través de Caddy.
2. El puerto de la app no está expuesto.
3. Un señuelo responde sin tocar el origen.
4. El acceso queda registrado en JSON, sin cookies ni tokens.
5. `tests/smoke.sh` comprueba lo anterior en GitHub Actions.

## 15. Release v0.1.0

Modo observación por defecto. No se publica si rompe tráfico legítimo, permite evadir límites falsificando cabeceras, expone el panel o la API, guarda secretos en logs o no tiene una reversión probada. Las pruebas de límites aplican cuando estos se hayan incorporado y configurado; Caddy estándar no proporciona limitación de peticiones HTTP.

## 16. Revisión de arquitectura y decisiones prioritarias

Esta sección concreta y prevalece sobre cualquier propuesta anterior que entre en conflicto. El producto se orienta a **señuelos explicables y observación**, complementando herramientas existentes como SafeLine, BunkerWeb, CrowdSec y Anubis, no prometiendo reemplazar un WAF. Nombre elegido: LureProxy. Comprobar disponibilidad del nombre, dominio y marcas antes de publicar.

### Plano de datos y plano de control

El **plano de datos** es el proxy: atiende peticiones, aplica límites básicos locales, sirve señuelos estáticos y emite registros estructurados sin esperar a Laravel. El **plano de control** es Laravel: administra reglas, presenta eventos y consume registros de forma asíncrona. La publicación de reglas usará versiones, validación, aplicación atómica y reversión a la última configuración válida; especificar el mecanismo concreto y probarlo antes de producción.

Para el prototipo se propone Caddy, con señuelos y registro en modo observación. Su distribución estándar no incluye un limitador de peticiones HTTP: evaluar un [módulo adicional](https://github.com/mholt/caddy-ratelimit), su mantenimiento y su comportamiento antes de activar límites. Definir y probar cómo el panel aplicará y revertirá bloqueos temporales sin exponer la API administrativa.

Laravel Octane y un servicio ligero en Go o Rust son alternativas para investigar **si** una fase posterior necesita decisiones dinámicas; no se incorporan al camino de cada petición en el MVP. Redis o Redis Streams podrían evaluarse cuando exista una necesidad demostrada de coordinación o entrega de eventos; no son requisitos para un solo sitio. La cola debe tener tamaño máximo, política de descarte y métricas de pérdida, con límites también sobre cardinalidad de claves por IP y uso de disco.

Si caen el panel, la base de datos o el procesador de registros, el proxy conserva su última configuración válida y, cuando estén implementados, los límites locales. La administración y su API fallan cerradas. La caída del propio proxy o el agotamiento del ancho de banda todavía pueden interrumpir el sitio: la mitigación de DDoS volumétrico queda fuera del alcance inicial y puede requerir un proveedor externo.

### Modelo de amenazas inicial (STRIDE)

| Activo o frontera | Amenaza | Mitigación y límite |
| --- | --- | --- |
| Cliente → proxy | Suplantación de IP mediante cabeceras, user-agent falso | Confiar en cabeceras de IP solo desde CDN/proxies configurados; conservar IP de conexión e IP atribuida por separado. No atribuir identidad. |
| Proxy → origen | Acceso directo que evade protección, Host manipulado y request smuggling | Restringir origen a la red del proxy; validar Host y normalizar solicitudes con componentes mantenidos; probar discrepancias HTTP/1.1 y HTTP/2 entre saltos. |
| Internet → señuelo | Una página externa incrusta la ruta y provoca visitas de víctimas | Nunca bloquear por un único acceso; usar señales adicionales y modo observación. `Sec-Fetch-Site` ayuda como contexto cuando existe, pero puede faltar o falsificarse. |
| Eventos → panel o CSV | Inyección de HTML, scripts o fórmulas; datos sensibles enviados deliberadamente | Escapar salida, limitar tamaño y minimizar datos; neutralizar celdas que puedan interpretarse como fórmulas al exportar CSV. |
| Internet → proxy y colector | Agotamiento por conexiones lentas, tráfico o explosión de registros | Timeouts, límites de conexiones y cuerpo, agregación acotada, cuota de disco y métricas de pérdida; no se garantiza resistir DDoS volumétrico. |
| Administrador → panel | Robo de sesión, CSRF, fuerza bruta o cambios no autorizados | TLS para acceso remoto, CSRF, límites de autenticación, MFA obligatorio para exposición por red, permisos y auditoría. No habilitar exposición remota hasta implementar y probar estas medidas. |
| Contenedores → datos y origen | Movimiento lateral, abuso de privilegios o exposición accidental | Redes separadas, privilegios mínimos, base sin puertos publicados, imágenes fijadas y actualizadas, pruebas de conectividad y aislamiento. |
| Operador → configuración y registros | Manipulación sin rastro o pérdida de evidencia | Control de acceso, auditoría de cambios y copias verificadas; documentar que los registros locales no garantizan inmutabilidad. |

El modelo requiere revisión al concretar componentes, roles, dependencias y capacidades de cada atacante.

### Reglas y atribución de red

En el MVP los señuelos trabajan solo en observación. Una visita aislada jamás activa un bloqueo automático. Más adelante, un bloqueo temporal necesitará señales múltiples y umbrales configurables, simulación previa, motivos visibles y reversión. Los límites por IP pueden afectar a usuarios de CGNAT o universidades; ofrecer excepciones y evitar castigos prolongados. Para IPv6, aplicar límites por dirección y estudiar agrupación configurable por prefijo como /64, que no identifica por sí sola a una persona ni corresponde siempre a una red individual. Las IP transmitidas por una CDN solo son confiables cuando la conexión proviene de rangos de CDN configurados y actualizados.

### Capacidades propuestas para investigar después del MVP

- **JA3/JA4:** una huella TLS puede servir de señal probabilística, no demuestra dispositivo, identidad ni malicia y se puede imitar. Si TLS termina en una CDN, el proxy verá normalmente la conexión de la CDN, no el ClientHello original; cualquier metadato reenviado requiere una frontera de confianza explícita. Evaluar soporte real del proxy, privacidad y licencia de la implementación antes de adoptarlo.
- **Desafíos progresivos:** un desafío JavaScript o proof-of-work es opcional y posterior; no prueba que el cliente sea una persona o un navegador auténtico. Evaluar accesibilidad, consumo energético, clientes sin JavaScript y falsos positivos; evitar aplicarlo por defecto.
- **Canarios:** enlaces únicos ficticios y controlados pueden revelar visitas posteriores, pero también pueden activarse por escáneres de seguridad o previsualizadores. No crear credenciales reales ni recopilar secretos, y limitar retención y correlación.
- **Tarpit:** no incorporarlo al MVP. Una respuesta lenta mantiene conexiones y consume recursos del propio servidor, especialmente ante ataques distribuidos; HTTP/2 y los intermediarios complican el comportamiento. Solo investigar de forma aislada con límites estrictos de conexiones, tiempo, memoria y tráfico, y con pruebas de capacidad. Nunca asumir costo despreciable para el defensor.

### Endurecimiento y cadena de suministro

En Compose, publicar únicamente los puertos del proxy necesarios; el panel se ligará a localhost para administración local, o se accederá por una red administrativa separada. La base y el procesador no publicarán puertos. Usar redes internas separadas donde sea compatible con el flujo requerido y comprobar el aislamiento efectivo: `internal: true` por sí solo no sustituye una política de seguridad ni resuelve los requisitos de salida del proxy para certificados. Verificar reglas reales del host: [Docker advierte sobre la publicación de puertos](https://docs.docker.com/engine/network/port-publishing/), que puede interactuar con el firewall de formas inesperadas.

Usar contenedores sin privilegios y sin root cuando la imagen lo permita, sistema de archivos de solo lectura donde sea viable, capacidades mínimas y límites de recursos. Fijar versiones e imágenes por digest, acompañándolas de un proceso de actualización y revisión; generar SBOM y escanear dependencias e imágenes en CI. No almacenar secretos en imágenes ni en el repositorio.

Las IP pueden constituir datos personales según el contexto. Antes de ofrecer el servicio a terceros en Perú o fuera de él, revisar con asesoría competente la normativa vigente, incluida la Ley 29733 y su reglamento, los plazos de retención y los acuerdos con clientes; no asumir cumplimiento automático.

### MVP recortado y validación medible

1. Un proxy Caddy y un único origen de prueba, por ejemplo VMatch en modo demo y con datos ficticios; comprobar que el origen no está expuesto directamente.
2. Tres a cinco rutas señuelo sin conflicto, solo en observación; registros JSON asíncronos y agregación de eventos repetidos con límites de memoria y cardinalidad.
3. Panel privado Laravel con filtros y explicación de cada señal. Si el procesador o panel cae, el proxy continúa y los límites locales ya configurados siguen activos; registrar y medir la pérdida de eventos.
4. Solo después de validar observación: bloqueo temporal configurable en el proxy, con lista de exclusiones, revisión y reversión.

**Metas experimentales, no garantías:** p95 de latencia añadida inferior a 20 ms frente a la misma configuración sin LureProxy; disponibilidad del sitio con panel y procesador detenidos; cero bloqueos sobre un conjunto definido y versionado de tráfico legítimo. La última meta solo demuestra el resultado en ese conjunto, no ausencia general de falsos positivos.

**Protocolo de benchmark:** documentar hardware, versiones, TLS, topología, duración, concurrencia, tasa de solicitudes, mezcla de rutas y carga del origen. Comparar como mínimo (A) origen directo, (B) proxy sin reglas y (C) proxy con señuelos y registro; medir p50/p95/p99, throughput, errores, CPU, memoria y pérdida de eventos en condiciones repetibles. Probar caída del procesador y saturación de la cola. `wrk` o k6 pueden generar carga controlada. Una comparación opcional con `forward_auth` y Laravel Octane requiere el mismo entorno y es una hipótesis de investigación, no la arquitectura elegida; no exponer la prueba a sitios ajenos ni a producción sin autorización.
