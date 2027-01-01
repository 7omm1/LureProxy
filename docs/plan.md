# Plan de LureProxy

[English](plan.en.md)

## Dirección de producto

La primera dirección comercial elegida es una herramienta autohospedada para desarrolladores y administradores de sitios pequeños. El objetivo es que puedan instalar LureProxy en su propia infraestructura, observar accesos a rutas señuelo y revisar señales de tráfico sospechoso sin modificar su aplicación. Una visita a un señuelo no demuestra por sí sola una intrusión.

La prioridad inicial es validar el producto para un sitio, con una instalación y operación confiables. Se evaluarán soporte, instalación o mantenimiento como posibles servicios de pago según las necesidades de los usuarios; el modelo de ingresos aún no está validado. La gestión de varios clientes y el servicio gestionado quedan como posibilidades futuras, no como requisitos iniciales. VoluntMatch puede servir como caso de prueba; la integración con Railway depende de que el piloto o los usuarios la necesiten.

LureProxy sigue siendo experimental: antes de usarlo con tráfico real deben completarse las verificaciones del piloto y no debe presentarse como protección integral ni mitigación de DDoS volumétrico.

### Siguiente paso · Recarga segura de Caddy

Automatizar la recarga con `SIGUSR1` en el piloto privado, manteniendo desactivada la API administrativa. En el [ensayo local](seguimiento.md#recarga-de-caddy-frente-a-recreación) respondieron las 252 solicitudes durante las recargas. Queda probar cómo se recupera el servicio cuando falla un cambio.

- [ ] Guardar la última configuración verificada y validar la candidata con `caddy validate` antes de aplicarla.
- [ ] Probar que una configuración inválida se rechaza sin modificar el archivo activo ni enviar la señal.
- [ ] Tras la recarga, confirmar por HTTPS el cambio esperado, la respuesta del origen y los tres señuelos, sin reiniciar el contenedor.
- [ ] Simular un cambio válido que falle las comprobaciones. Restaurar automáticamente la configuración anterior, recargarla y verificar la recuperación. Avisar al operador si falla la reversión.
- [ ] Medir si se conservan los límites de conexiones, tasa y concurrencia con tráfico en curso. Comprobar si se reinicia el presupuesto de ráfaga y registrar los resultados en [Seguimiento](seguimiento.md).

### Hito posterior · Instalación limpia

Ensayar una instalación limpia de v0.3.0 con Docker Compose en un host Linux de pruebas, con un solo origen y el ingreso cerrado. Usar una copia de VoluntMatch con datos ficticios como candidata. Registrar el commit probado, el procedimiento y los resultados en [Seguimiento](seguimiento.md).

El ensayo debe verificar que HTTPS y los tres señuelos funcionan, que el origen queda aislado desde fuera por IPv4 e IPv6, que el proxy conserva el estado TLS tras recrearse y que el operador puede revertir el despliegue. La emisión con una CA pública queda para una ventana controlada posterior, según las [notas de v0.3.0](release-v0.3.0.md).

## Qué quiero resolver

Quiero poder poner LureProxy delante de un sitio pequeño y ver qué tráfico automatizado recibe sin tener que tocar la aplicación. Si alguien visita una ruta que el sitio nunca ha ofrecido, como `/admin-old`, quiero ver cuándo ocurrió, qué dirección observó el proxy y si hubo más solicitudes parecidas. Si más adelante una regla bloquea tráfico, necesito poder entender por qué y revertirla desde el panel.

Voy a empezar por un solo sitio en Linux con Docker Compose. La primera instalación será local y usará un origen de ejemplo con datos ficticios. Dejo para más adelante el trabajo de operar varios sitios o prestar el servicio a terceros.

## Cómo lo voy a montar

Caddy recibe las solicitudes HTTPS. Si la ruta corresponde a un señuelo, responde con un archivo estático. Las demás solicitudes pasan al origen. Antes de habilitar un señuelo en un sitio, voy a comprobar que su ruta esté libre y dejar una forma de desactivarlo. Los señuelos usarán contenido ficticio y quedarán aislados de cuentas, formularios y bases de datos reales.

Caddy escribe los accesos en JSON. Un recolector de Python lee esos registros y guarda los eventos en SQLite. El panel privado usa Laravel y Blade para consultar esa base en modo de solo lectura. Caddy sigue atendiendo peticiones si se detiene el panel o el recolector. El acceso al panel requiere autenticación y una conexión local.

La cola de eventos tendrá un tamaño máximo. También quiero limitar cuántas direcciones se mantienen en memoria, cuánto disco se usa y llevar una cuenta de los eventos descartados. Para probar el primer sitio bastan Caddy, Laravel y SQLite. Redis, Octane y un servicio de decisión en Go o Rust quedan como opciones si aparece una necesidad concreta.

## Qué quiero ver en el panel

El primer panel debe mostrar actividad reciente, estado del servicio y eventos con filtros por fecha, ruta, dirección, regla y acción. Cada evento debe explicar qué ocurrió. Los registros recogerán hora UTC, sitio, IP observada, ruta sin consulta, método y estado HTTP. Cuando haya reglas, también incluirán el motivo y la acción. Si el user-agent aporta contexto suficiente, guardaré una versión truncada.

Una IP puede pertenecer a una empresa, una universidad, una VPN o una conexión compartida. Voy a guardar la IP de conexión por separado de cualquier dirección atribuida por una CDN o proxy. Solo aceptaré `Forwarded` o `X-Forwarded-For` si el salto anterior está configurado como confiable. Una visita al señuelo sirve para revisar el tráfico. Hace falta más evidencia para bloquearlo.

Más adelante, el panel deberá permitir editar el origen, los proxies confiables, los señuelos, las exclusiones y la retención. Quiero dejar rastro de quién hizo cada cambio y permitir consultar eventos y estado por una API autenticada o exportarlos en CSV y JSON. El acceso administrativo será local o por una red privada.

## Cómo pasar de observar a bloquear

Primero voy a agrupar solicitudes por IP y ventana de tiempo para revisar patrones. Con esos datos podré simular una regla sobre tráfico conocido y ver a quién afectaría antes de activarla. Los límites deberán admitir ajustes por ruta, dirección y ventana, con excepciones para redes compartidas. Para IPv6 empezaré por dirección y revisaré si agrupar por prefijo tiene sentido.

El [piloto](private-origin.md) admite 128 conexiones por puerto TCP. El sitio HTTPS comparte entre todos los clientes un límite inicial de 200 solicitudes por segundo, ráfagas de 100 y 32 solicitudes simultáneas. Al agotar la tasa o la concurrencia devuelve `429` y registra el motivo. Queda ajustar estos valores con tráfico representativo. La [decisión de publicación](decisiones/0002-publicacion-bloqueos.md) define cómo validar, aplicar y revertir reglas versionadas mediante un socket privado. Las reglas de denegación responden con `403`.

## Datos y seguridad

Los registros deben contener lo necesario para entender un evento. Las cookies, credenciales, tokens, consultas y cuerpos quedan fuera por defecto. También hay que limitar tamaños, escapar valores antes de mostrarlos en el panel y neutralizar las fórmulas al exportar a CSV. Para la retención, parto de 30 días como valor configurable por evaluar, con un procedimiento de borrado que incluya las copias. Antes de prestar el servicio a terceros, revisaré con asesoría las obligaciones de privacidad y retención aplicables, incluida la Ley 29733 y su reglamento cuando corresponda.

En Compose, el origen, la base de datos y el procesador quedarán sin puertos publicados. Si el origen está fuera de Docker, habrá que restringir su acceso por firewall o red privada. El panel quedará en localhost al principio. Antes de habilitar acceso remoto, quiero probar TLS, MFA, protección CSRF, límites de autenticación, permisos y auditoría.

El proxy usa un sistema de archivos raíz de solo lectura y capacidades Linux reducidas. Las imágenes base están fijadas por digest; CI genera un inventario de componentes (SBOM), audita dependencias del panel y analiza las imágenes. Queda mantener y actualizar esas referencias, revisar los permisos de los demás componentes y repetir los análisis. Los secretos y datos persistentes quedarán fuera del repositorio. El [modelo de amenazas](threat-model.md) recoge los riesgos del prototipo. La saturación del enlace y la mitigación de DDoS volumétrico quedan fuera del primer alcance.

## Orden de trabajo

1. **Fase 0 · Prototipo local.** Comprobar que HTTPS llega al origen, que los señuelos responden aunque el origen se detenga, que el puerto del origen queda aislado y que los registros tienen el contenido esperado. Las pruebas actuales y los límites que faltan están en el [seguimiento](seguimiento.md).
2. **Fase 1 · Un sitio.** Preparar una instalación limpia con Compose, entre tres y cinco señuelos configurables, el procesador, SQLite y un panel privado. Probar sesiones, WebSocket y cargas de archivos con un sitio de prueba. Las reglas arrancarán en observación. Los bloqueos entrarán cuando se pueda simular, aplicar y revertir una regla en ese entorno.
3. **Fase 2 · Operación.** Añadir auditoría, alertas con límites de frecuencia, exportación, retención y métricas. Probar restauración, reinicios, carga y aislamiento. Documentar TLS, actualizaciones y copias.
4. **Fase 3 · Varios sitios.** Si el uso lo justifica, diseñar cuentas, permisos por sitio, aislamiento de clientes, PostgreSQL y aprovisionamiento de dominios. Antes de abrirlo a terceros, probar que una cuenta carece de acceso a los datos de otra y preparar un procedimiento de respuesta a incidentes. La facturación dependerá de si decido ofrecer un servicio gestionado.

Para instalarlo en un sitio de prueba, el recorrido que quiero documentar es configurar el dominio y el origen, iniciar Compose, comprobar HTTPS y el acceso privado al panel, validar la aplicación con tráfico realista y revisar los eventos en observación. Antes de cambiar DNS o habilitar bloqueos, debe existir un procedimiento probado para volver al origen.

## Qué voy a medir antes de publicar

Voy a comparar el origen directo, Caddy sin reglas y Caddy con señuelos y registros. Para poder repetir la prueba, anotaré hardware, versiones, TLS, topología, duración, concurrencia, tasa de solicitudes y mezcla de rutas. Mediré latencia p50, p95 y p99, solicitudes por segundo, errores, consumo de recursos y pérdida de eventos. Puedo generar la carga local con `wrk` o k6. También probaré qué ocurre al detener el procesador y al llenar la cola.

Como metas iniciales de la prueba, quiero añadir menos de 20 ms en p95, mantener el sitio disponible con el panel y el procesador detenidos y obtener cero bloqueos sobre un conjunto versionado de solicitudes legítimas. Si una prueba detecta secretos en los registros, acceso administrativo indebido, tráfico legítimo roto o una reversión fallida, queda por resolver antes de publicar la v0.1.0.

La licencia elegida es Apache 2.0 y la política de seguridad indica el alcance del soporte y una dirección de contacto privado. Antes de publicar el repositorio, hay que confirmar que el buzón se revisa; una vez público, habilitar los reportes privados de GitHub. La revisión del nombre y la marca sigue abierta; las consultas de dominio son puntuales y no reservan el nombre. El README en español e inglés, la demostración, la guía de contribución y la política de seguridad deberán reflejar lo que se haya probado para esa versión. La v0.1.0 se prepara como prototipo para pruebas locales, no para producción ni exposición a Internet.

## Ideas para después

Quedan en la lista integraciones con gestores de incidentes, reglas compartidas y señales de reputación. También quiero evaluar canarios antes de incorporarlos, porque los previsualizadores y escáneres pueden activarlos. Las huellas TLS y los desafíos requieren pruebas de privacidad, accesibilidad y falsos positivos. Dejo las respuestas deliberadamente lentas fuera del MVP por el coste que pueden trasladar al propio proxy.
