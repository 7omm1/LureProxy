# LureProxy case study

## CV bullets

- Removed the last HIGH finding in LureProxy’s proxy image, CVE-2026-116587, by compiling Caddy 2.11.9 with updated Smallstep dependencies. The published build passed functional tests and both image scans at the HIGH/CRITICAL threshold in CI.
- Benchmarked the LureProxy HTTPS configuration with Caddy 2.10.2 and Docker Compose. It handled 6,000 synthetic requests without errors at a p95 latency of 4.960 ms, and Docker retained all 6,000 access logs.
- Validated log retention under sustained synthetic HTTPS traffic with Caddy 2.10.2, Docker Compose, and a Python test harness. The proxy handled 120,000 requests in 300 seconds without errors, and Docker retained 88,635 accesses covering 221.59 seconds.

## LinkedIn post

I compiled a custom Caddy 2.11.9 build for LureProxy after Trivy flagged CVE-2026-116587 in `go-jose/v3`. Updating Alpine packages addressed system package findings, but the vulnerable Go dependency was compiled into Caddy.

I used `go mod why -m` to trace v3 back to `caddypki` through Smallstep. LureProxy uses Caddy’s PKI for internal TLS, and the build already included `go-jose/v4` alongside v3. The v3 branch had no published fix, so I needed to update the dependency chain that still pulled it in.

Updating `go.step.sm/crypto` alone failed to compile because of an API incompatibility. Pairing version 0.96.0 with a pinned `smallstep/certificates` commit that adapted its calls to `go-jose/v4` resolved the build failure. The image passed reload and origin compatibility tests, and the local Trivy scan reported zero HIGH or CRITICAL findings.

I then switched to the stable `smallstep/certificates` 0.31.0 release, which included that change. CI passed the functional tests and both image scans and generated SBOMs for both images.

## LinkedIn draft in Spanish · Pilot rollback

¿Qué pasa si configuro un límite demasiado bajo y mi propio proxy empieza a rechazar visitas legítimas?

En LureProxy, el sitio y las rutas señuelo comparten los límites de tráfico. Eso significa que una ráfaga de peticiones a /admin-old puede dejar sin capacidad a alguien que intenta abrir la página principal.

Para probarlo en local, reduje los límites de Caddy y revisé los eventos guardados en SQLite. Encontré cuatro respuestas HTTP 429. Dos se debían a la frecuencia de las solicitudes y dos a la cantidad de solicitudes simultáneas.

Después retiré la configuración temporal y recreé el contenedor con Docker Compose. La prueba comprobó que Caddy recuperó la configuración original y que el sitio y los tres señuelos seguían respondiendo por HTTPS con la misma autoridad certificadora local.

Me queda una decisión de diseño para el piloto. ¿Cuánta capacidad conviene reservar para el sitio cuando los señuelos reciben una ráfaga de tráfico?

La prueba usó un sitio de ejemplo en localhost. El siguiente paso es repetir el ensayo en un servidor limpio y verificar desde fuera que nadie pueda acceder directamente al origen por IPv4 o IPv6.

https://github.com/7omm1/LureProxy

#Ciberseguridad #Docker #DevOps

## LinkedIn draft in Spanish · VoluntMatch

Si abro un formulario y alguien recrea el proxy antes de que termine de escribir, ¿mi aplicación todavía reconoce la sesión?

Lo probé en local con LureProxy y una copia de VoluntMatch, una aplicación Laravel. Abrí el formulario de contacto, guardé la cookie y tomé el token CSRF como referencia. Después abrí otra sesión para comprobar que recibía un token distinto.

Recreé el contenedor de Caddy con Docker Compose y dejé Laravel en ejecución. Al volver al formulario con la primera cookie, recuperé el mismo token. HTTPS también siguió validando con la autoridad certificadora original.

Las seis rutas públicas que probé devolvieron 200 antes y después del cambio. Los tres señuelos siguieron sirviendo su contenido.

La sesión anónima sobrevivió. Todavía queda una pregunta distinta para el próximo ensayo. ¿Qué pasa con una solicitud que ya estaba en curso cuando se detuvo el proxy?

https://github.com/7omm1/LureProxy

#Laravel #Docker #Caddy

## LinkedIn draft in Spanish · Recreating a single proxy

Las tres descargas terminaron bien. Durante la misma prueba, 205 solicitudes nuevas fallaron.

En mi ensayo anterior con LureProxy comprobé que una sesión de Laravel sobrevivía al reemplazo del proxy. Esta vez quería saber qué vería alguien que intentara entrar al sitio justo durante el cambio.

Preparé un servidor local que enviaba 64 KiB y esperaba tres segundos antes de entregar los últimos cuatro bytes. En cuanto el cliente recibía el primer KiB, recreaba el contenedor de Caddy con Docker Compose. Mientras tanto, otro cliente abría conexiones HTTPS nuevas, con una pausa de 50 ms entre intentos.

Repetí el ensayo tres veces. Las descargas llegaron completas, incluidos los últimos cuatro bytes. Pero entre dos respuestas correctas de las conexiones nuevas llegué a medir 4,25 segundos.

Esa cifra incluye la latencia y el intervalo de medición. Las 205 solicitudes fueron sintéticas. Lo que me llevo para el piloto es una decisión operativa concreta. Mientras tenga una sola instancia del proxy, voy a programar una ventana de mantenimiento para reemplazarla.

¿Cómo prueban en sus despliegues qué pasa con las conexiones nuevas mientras terminan las anteriores?

https://github.com/7omm1/LureProxy

#Docker #Caddy #DevOps

## LinkedIn draft in Spanish · Reload versus recreation

¿Hace falta reemplazar todo el contenedor para cambiar una cabecera HTTP?

En LureProxy comparé dos operaciones mientras una descarga seguía en curso. Primero recreé el contenedor de Caddy con Docker Compose. Después probé a recargar el Caddyfile con SIGUSR1, manteniendo desactivada la API administrativa.

Repetí cada operación tres veces en localhost. Durante al menos cinco segundos por intento, un cliente abrió conexiones HTTPS nuevas con pausas de 50 ms.

Las seis descargas terminaron completas. La diferencia apareció al intentar abrir conexiones nuevas.

• Al recrear el contenedor, fallaron 188 de 258 solicitudes.
• Al recargar la configuración, respondieron correctamente las 252 solicitudes.

¿Cómo comprobé que la recarga había funcionado? Cambié el valor de una cabecera en cada intento y lo leí en la respuesta HTTPS. El contenedor conservó su ID y el contador de reinicios siguió en cero.

El muestreo podría pasar por alto cortes breves. Para cambios de configuración compatibles, ya tengo una alternativa que puedo seguir probando. Para actualizar la imagen del proxy, sigo reservando una ventana de mantenimiento.

https://github.com/7omm1/LureProxy

#Docker #Caddy #DevOps
