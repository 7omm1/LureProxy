# Decisión 0001: fase 0 local y en observación

## Contexto

La primera etapa debe comprobar que Caddy encamina HTTPS al origen, que los señuelos no lo necesitan y que los registros no incluyen consultas ni cabeceras sensibles.

## Decisión

Usar Caddy como proxy y un origen de ejemplo aislado en Docker Compose. Exponer el proxy únicamente en localhost y desactivar la API administrativa de Caddy. Mantener los señuelos en observación, sin bloquear visitantes; Laravel y SQLite se reservan para una etapa posterior.

## Consecuencias

Esta versión no es un WAF ni está preparada para Internet. Caddy estándar requiere una solución adicional para limitar peticiones. La IP observada puede ser la del gateway o proxy inmediato. Docker y la prueba de integración completa aún deben verificarse en un entorno disponible.
