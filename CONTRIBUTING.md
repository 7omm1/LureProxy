# Contribuir a LureProxy

Gracias por ayudar a mejorar LureProxy. El proyecto es un prototipo local: revisa el [plan](docs/plan.md) y el [modelo de amenazas](docs/threat-model.md) antes de proponer cambios de seguridad o despliegue.

Describe el problema y los pasos para reproducirlo en una incidencia. Para cambios de código, abre una solicitud de cambios con una descripción del comportamiento, las decisiones relevantes y las pruebas ejecutadas. Mantén los cambios enfocados y actualiza la documentación cuando cambie el uso o los límites del proyecto.

No incluyas credenciales, datos personales ni registros reales en incidencias, pruebas o ejemplos. Si detectas una vulnerabilidad, evita publicar detalles explotables antes de coordinar su corrección con la persona responsable del repositorio mediante un canal privado disponible en GitHub.

## Comprobaciones

Necesitas Docker Compose, Python 3 y curl para las pruebas del proxy. Para el panel también necesitas PHP 8.4.1 o posterior con `pdo_sqlite` y Composer. Desde la raíz del repositorio:

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
./tests/smoke.sh
bash tests/origin-compat.sh
./tests/log-rotation.sh
bash tests/reload.sh
composer install --working-dir=panel
php tests/panel.php
```

Las pruebas de integración crean proyectos Compose temporales y necesitan acceso al motor Docker. GitHub Actions también audita las dependencias PHP y analiza las imágenes. Consulta el [README](README.md) para instalar y ejecutar el prototipo.

Las contribuciones aceptadas se distribuyen bajo la [licencia Apache 2.0](LICENSE).
