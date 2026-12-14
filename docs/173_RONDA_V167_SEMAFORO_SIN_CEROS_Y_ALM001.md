# Ronda V167 – Semáforo de inventarios sin lotes en cero y ALM-001 en la capacidad

## Pedido (14-dic-2026)
- «¿Por qué figuran los que tienen cero? Esos deberían figurar ocultos y mostrarse primero los que tienen existencias.»
- «¿Estás jalando la información correcta del SAP? Porque 1524 lo tengo lleno.»
- «Añade también cuánto tengo en almacén 001, aunque todavía no tengamos la capacidad.»

## Qué se hizo
- `semaforo_lotes.lotes(..., ver_cero)`: los lotes en cero (cantidad nula o restos que se ven como 0,00 kg) van
  **ocultos** y no cuentan en los totales ni en Normal/Alerta/Crítico; «Mostrarlos al final» los lista al final y
  atenuados. Primero los que tienen existencias.
- Lotes con cantidad pero **sin peso en el maestro** (unidad que no es kilo y sin peso ni presentación en la descripción):
  se marcan «sin peso» en el semáforo y en la capacidad («⚠ N lote(s) sin peso»): no suman toneladas, por eso la
  ocupación de un almacén puede salir más baja que la real. Es la primera causa a revisar si un almacén lleno sale con
  espacio.
- **Capacidad por almacén**: aparece el **ALM-001** con su stock aunque no tenga capacidad registrada (se puede
  registrar con el lápiz); no suma a los totales de los externos. Parámetro `capacidad_almacenes_adicionales`.

## Pruebas
- `tests/test_v167.py`.

## Sin migración.
