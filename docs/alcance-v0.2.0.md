# Alcance de v0.2.0: piloto público supervisado

[English](scope-v0.2.0.en.md)

El objetivo es que una persona que administra su propio servidor Linux y conoce Docker Compose pueda instalar LureProxy delante de un sitio propio y observar tráfico mediante rutas señuelo. El piloto tendrá un solo sitio y un operador responsable. Su publicación depende de completar y verificar los criterios siguientes: esta página describe trabajo pendiente, no capacidades actuales.

La v0.1.0 publicada sigue limitada a pruebas locales. La configuración actual no debe exponerse a Internet. El piloto no promete protección integral, prevención de ataques ni disponibilidad garantizada.

## Condiciones de aceptación

1. **Despliegue:** documentar y probar en un servidor limpio el dominio, DNS, puertos públicos, certificados TLS de confianza y renovación, y conexión al origen. El origen debe quedar inaccesible directamente desde Internet mediante red privada o controles equivalentes; verificarlo desde fuera. Documentar requisitos y resolución de fallos de certificados y DNS.
2. **Administración:** mantener el panel y la API administrativa fuera de Internet, accesibles solo localmente o mediante una red privada administrada por el operador. Verificar desde fuera que no son accesibles y comprobar autenticación, permisos y protección del estado y secretos en el host. El acceso administrativo público y MFA propio quedan fuera del piloto.
3. **Tráfico legítimo:** probar un origen representativo con sesiones, formularios, cargas y WebSocket cuando los use; comprobar que las rutas señuelo elegidas no pertenecen al sitio. Validar HTTPS, renovación, reinicios y compatibilidad antes de dirigir tráfico real.
4. **Seguridad y recursos:** actualizar el modelo de amenazas para la topología elegida, revisar aislamiento y privilegios, establecer límites y alertas operativas de recursos, y probar agotamiento y recuperación. Documentar qué ataques no mitiga el producto, incluido DDoS volumétrico. Auditar dependencias e imágenes y resolver los hallazgos relevantes antes del piloto.
5. **Datos:** definir y documentar retención y borrado para SQLite, logs y copias; limitar acceso y permisos. Evitar registrar consultas, cabeceras, cuerpos y secretos, y explicar que las rutas y las IP pueden contener datos sensibles. El operador debe evaluar sus obligaciones de privacidad.
6. **Observación y reglas:** arrancar en observación, sin bloqueos automáticos. Mantener los bloqueos experimentales fuera del recorrido del piloto hasta validar simulación, revisión humana, duración y reversión con tráfico representativo. No atribuir intención a una visita a un señuelo.
7. **Operación y recuperación:** documentar monitorización, alertas, actualizaciones, copias y restauración. Probar la disponibilidad del origen con el panel y el recolector detenidos; medir y comunicar pérdida de eventos. Probar cómo retirar el proxy y volver al origen, incluidos DNS y certificados si corresponde, antes de recibir tráfico real.
8. **Validación de release:** registrar topología, versiones, comandos y resultados reproducibles de pruebas funcionales, carga, seguridad y recuperación. Ejecutar CI y una instalación limpia sobre el commit definitivo. Realizar una revisión de seguridad específica y resolver los problemas que impidan el piloto antes de etiquetar la versión.

## Orden de trabajo

Primero se diseñará la topología pública y se actualizará el modelo de amenazas. Después se implementarán el despliegue, el acceso administrativo privado y los controles operativos; a continuación se ejecutarán pruebas de integración y recuperación en un entorno aislado. Solo tras superar los criterios se realizará un piloto autorizado y supervisado y se preparará el release con sus límites y resultados.

Quedan fuera el servicio gestionado, múltiples clientes o sitios, el panel expuesto públicamente, la mitigación de DDoS volumétrico y la garantía de detectar o bloquear todos los ataques. La producción general requiere una evaluación posterior basada en los resultados del piloto.
