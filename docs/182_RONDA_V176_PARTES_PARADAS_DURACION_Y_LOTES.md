# Ronda V176 – Partes de producción: paradas después del cierre, duración real, personas sin doble registro y lotes

## Pedido (15-dic-2026)
- «Que se puedan registrar paradas de máquina luego del cierre y modificar la duración que tuvo un parte para ajustarlo
  a la realidad, por si en el módulo se inició o terminó tarde.»
- «Los mismos operarios que iniciaron el parte son los mismos que lo terminan: tómalo en cuenta para que no haya doble
  registro.»
- «Que se puedan editar los lotes en los partes así estén cerrados.»

## Qué se hizo (`services/parte.py`, `part_detail.html`, `views/produccion_mb2.py`)
- **Registrar una parada que no se marcó** (`agregar_parada`): causa, inicio y fin (fecha y hora), observación y motivo;
  también con el parte cerrado. Debe estar dentro del horario del parte y no cruzarse con otra parada. Se recalculan el
  tiempo muerto y el OEE; queda marcada «registrada después» y en el historial de correcciones. **Quitar una parada**
  mal registrada, con motivo (`quitar_parada`).
- **Ajustar la duración** (`ajustar_duracion`): inicio y fin reales (fecha y hora; un parte que cruza la medianoche
  también); se recalculan horas, tiempo muerto y OEE; queda en el historial.
- Corrección: antes, si el parte se inició desde el módulo, corregir la «hora de inicio» no cambiaba la duración (se
  seguía usando la hora del clic). Ahora la hora corregida también mueve la marca del sistema.
- **Personas**: si al iniciar se asignaron personas al parte, al terminarlo vienen cargadas en las tarjetas (número de
  operarios, colaborador y horas): no se vuelven a registrar.
- **Lotes con el parte cerrado o liquidado**: se corrigen el lote de MP y el de PT (no si está anulado); con el parte
  liquidado solo se corrigen los lotes. Queda en el historial.

## Pruebas
- `tests/test_v176.py`.

## Sin migración.
