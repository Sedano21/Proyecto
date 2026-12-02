# Ronda V104 (02-dic-2026): fallo al registrar un reempaque (producto destino)

Observaciones de la marcha blanca del 02-dic-2026. Solo datos ficticios en pruebas (`tests/test_v104.py`).
Es la primera ronda de la segunda cuenta de desarrollo. Parte de `6495500`; el punto de recuperación local es la
etiqueta `recuperacion/antes-v104`.

## Qué se corrigió

| Observación | Problema | Qué se hizo | Dónde |
|---|---|---|---|
| El Líder Operativo, en Almacén › Reempaque, recibió «Ocurrió un fallo en el sistema: ForeignKeyViolation … repack_requests_producto_destino_fkey» | El campo «Producto destino» admite texto libre (tiene sugerencias, pero se puede escribir cualquier cosa). Solo se validaba en «Cambio de presentación» y «Conversión de calidad»; con «Actualización de fecha de producción», un texto que no era un código del maestro (p. ej. «PT-002 ARVEJA…») llegaba a la base y PostgreSQL lo rechazaba por la clave foránea. | Se toma el código de lo escrito (texto completo o su primera palabra, sin importar mayúsculas). Si no corresponde a un artículo: en cambio de presentación o conversión, mensaje claro «El producto destino «…» no existe en el maestro de artículos: elíjalo de la lista»; en actualización de fecha, que no usa producto destino, se conserva el producto del lote (como ya pasaba con el campo vacío). | `services/repack.py` (`_codigo_producto`, `request`) |

**Funcionalidades afectadas:** todas las vías que registran un reempaque pasan por `repack.request` y quedan cubiertas:
- formulario de Almacén › Reempaque;
- ficha de la OV (Comercial);
- carga de solicitudes por Excel;
- pre-solicitudes automáticas por faltante.

**Reglas de negocio:** no cambian.
- El producto destino solo es obligatorio en cambio de presentación y conversión de calidad.
- La actualización de fecha conserva el producto del lote.

**Base de datos:** sin migración ni cambios de datos.

## Pruebas
- `tests/test_v104.py`: 4 pruebas.
  - Actualización de fecha con texto libre.
  - Destino inexistente con mensaje claro.
  - «Código · descripción» toma el código.
  - Pantalla del Líder Operativo.
- La misma prueba ejecutada sobre el código anterior **reproduce el fallo** (`IntegrityError: FOREIGN KEY constraint failed`).
- Pruebas relacionadas (19 archivos que usan reempaque o pre-solicitudes): 267 aprobadas.
- Suite completa: **942 passed, 1 skipped** (16 min; línea base 938 + 4 nuevas, sin regresiones).

## Riesgos pendientes
Ninguno nuevo por este cambio. Puede haber otros campos de texto libre que escriben en columnas con clave foránea; no
se revisaron en esta ronda (fuera de su alcance).

## Observaciones del mismo mensaje que quedan en consulta
1. **Programación para el Coordinador de Logística y preparación de los pedidos de mañana:** consultado al usuario.
2. **OEE de 146,6 %:** consultado al usuario.
   - La causa está identificada: la velocidad nominal de R1 (45 und/min) no corresponde a la presentación de 0,4 kg,
     que va a unas 88 und/min, y el factor rendimiento del OEE no tiene tope.
   - La forma de corregirlo y qué hacer con los partes ya guardados son decisiones de negocio.
3. **Línea combinada «RAUMAK 1 y 2»:** consultado al usuario (velocidad nominal y capacidad de la línea combinada).
