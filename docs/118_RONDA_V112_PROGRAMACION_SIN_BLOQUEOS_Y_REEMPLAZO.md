# Ronda V112 (03-dic-2026): la programación subida no se bloquea y reemplaza cualquier ruta programada antes

Observación de la marcha blanca del 03-dic-2026. Solo datos ficticios en pruebas (`tests/test_v112.py`; actualizada
`tests/test_v80.py`). Parte de `5ebdb31`; el punto de recuperación local es la etiqueta `recuperacion/antes-v112`.

## Observación del usuario
«Sigue saliendo error: permite subir la ruta y solo alerta los errores, pero no bloquees la carga.» En la captura, dos
rutas salían «con problemas» por «La OV … ya está en otra ruta activa». El usuario agregó: «el Excel reemplaza
cualquier ruta anterior programada».

## Causa
La carga anterior de la misma programación ya estaba **confirmada**. La programación subida solo reemplazaba las rutas
**propuestas**, así que sus OV seguían «en otra ruta activa» y esa ruta nueva no se creaba.

## Qué se hizo
1. **El Excel reemplaza cualquier ruta anterior programada que aún no salió** (propuesta o confirmada):
   - Rutas que se anulan:
     - las rutas de ese día con la misma unidad o el mismo chofer (en el mismo viaje);
     - las que venían de una carga anterior de Excel o imagen.
   - Las OV de la carga que estén en otra ruta aún no salida, de cualquier día, pasan a la ruta subida. Si esa ruta
     queda vacía, se anula.
   - Una ruta que **ya salió** (en ruta) no se toca.
   - El aviso dice «Reemplaza la(s) ruta(s) #… programada(s) antes».
2. **Nada impide crear la ruta: lo que antes era error pasa a ser aviso.** Antes de crear cada ruta se revisa cada parte
   por separado:

   | Caso | Qué pasa ahora |
   |---|---|
   | OV que no se puede programar (ya en una ruta que salió, en borrador, bloqueada…) | Va como entrega sin OV («OV n · cliente», con su peso), con aviso. |
   | Unidad o chofer con otra ruta ese día (mismo viaje) que no se reemplaza, p. ej. ya salió | La ruta se carga sin unidad o sin chofer, con aviso. |
   | Auxiliar no disponible ese día | La ruta se carga sin ese auxiliar. |
   | Traslado que no se puede llevar o que no existe | Queda fuera de la ruta. |
   | La misma OV en dos rutas del archivo | En la segunda va como entrega sin OV. |
   | La misma placa o el mismo chofer en dos rutas del archivo (mismo viaje) | La segunda se carga sin esa unidad o chofer. |
   | Dos valores de placa, chofer, hora, etc. en una ruta | Se usa el primero. |
   | Placa que no está en Flota | La ruta se carga sin unidad. |

   Todo queda en los avisos de la ruta, para regularizarlo después con el lápiz.
3. **Lo que sigue impidiendo crear una ruta:** una fecha que falta, que no se entiende o que ya pasó, y un día no
   laborable de Distribución. Una ruta no se puede registrar sin su día.

**Dónde:** `services/rutas_excel.py` (`_reemplazar`, `_sin_bloqueos` nuevo, `_agrupar`, `_agrupar_empresa`,
`procesar`).

**Sin cambios de base de datos ni de catálogo.**

## Pruebas
- `tests/test_v112.py`: 3 pruebas.
  - El Excel reemplaza la ruta confirmada (la OV pasa a la ruta subida).
  - La OV, la unidad y el chofer de una ruta que ya salió no bloquean: entrega sin OV y ruta sin unidad ni chofer, con
    avisos.
  - Auxiliar ausente.
- `tests/test_v80.py::test_errores_por_fila_y_entre_rutas`: actualizada. Las 5 rutas del archivo se crean con avisos;
  antes la misma OV o placa en dos rutas era error.
- Pruebas relacionadas (17 archivos de programación y rutas, más migraciones y configuración): 138 aprobadas.
- Suite completa: **977 passed, 1 skipped** (16 min; línea base 974 + 3 nuevas, sin regresiones).
