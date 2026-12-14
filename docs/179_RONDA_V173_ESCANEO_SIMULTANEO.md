# Ronda V173 – Picking simultáneo: un escaneo a la vez por lote y por línea

## Pregunta (14-dic-2026)
«Sí, que lo picado quede apartado desde que se escanea; pero ¿no va a generar sobrecarga en el módulo si pican
simultáneamente? En ese caso, ¿qué puedes hacer?»

## Respuesta y cambio
- La carga no es problema: cada escaneo es una petición pequeña (pocas consultas); el límite del servidor es de 240
  peticiones por minuto por usuario.
- El riesgo es que dos auxiliares escaneen el mismo lote en el mismo instante y ambos vean el mismo saldo. Ahora cada
  escaneo bloquea un instante la línea de la OV y el lote (`SELECT … FOR UPDATE` con `refresh(with_for_update=True)` en
  `picking.escaneo_sumar`, `escaneo_quitar` y `tomar_lote`): el segundo espera milisegundos y ve el saldo actualizado; si
  ya no alcanza, recibe el aviso. (En SQLite, que ya escribe de a uno, no cambia nada.)

## Pruebas
- `tests/test_v174.py::test_escaneo_bloquea_lote_y_linea`.

## Sin migración.
