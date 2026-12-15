# Decisión 0001: fase 0 local y en observación

[English](0001-fase-cero.en.md)

## Contexto

La primera etapa debe comprobar que Caddy encamina HTTPS al origen, que los señuelos no lo necesitan y que los registros no incluyen consultas ni cabeceras sensibles.

## Decisión

Usar Caddy como proxy y un origen de ejemplo aislado en Docker Compose. Exponer el proxy únicamente en localhost y desactivar la API administrativa de Caddy. Mantener los señuelos en observación, sin bloquear visitantes; Laravel y SQLite se reservan para una etapa posterior.

## Consecuencias

Esta versión no es un WAF ni está preparada para Internet. Caddy estándar requiere una solución adicional para limitar peticiones. La IP observada puede ser la del gateway o proxy inmediato. La prueba básica de integración pasó con Docker local y en GitHub Actions; no sustituye las pruebas de seguridad y operación pendientes.
