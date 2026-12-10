# Ronda V152 – Producción levanta lo que reporta Calidad; el visor muestra todas las fotos (10-dic-2026)

> «Cuando Calidad observa o reporta un problema en el proceso, la alerta debe llegarle como tarea al Jefe de Producción
> y al asistente que ingresó el proceso, para que pueda levantar la observación. Calidad no resuelve, solo cumple con
> alertar. Igual cuando hay desviación de peso: Producción es quien debe tomar una medida, no Calidad; Calidad solo
> reporta. Igual cuando se trate de merma fuera de rango: Producción debe indicar la acción correctiva o el motivo de la
> merma alta. Otro punto, de manera general: cuando suben varias fotos el sistema solo muestra una, cuando debe mostrar
> todas las que subieron.»

## Qué se hizo (`services/produccion_obs.py`)

| Lo que reporta Calidad | Tarea | A quién | Cómo se levanta |
|---|---|---|---|
| Control no conforme en el proceso (también la desviación de peso de las 4 muestras) | `CALIDAD_CONTROL_PROCESO` | Jefe de Producción y quien ingresó el parte | En el parte, columna «Levantamiento (Producción)»: acción correctiva |
| Observación de Calidad en la línea | `OBS_LINEA` | Jefe de Producción y quien ingresó el parte (o los partes en curso de esa línea) | En el parte, bloque «Reportado por Calidad»: acción tomada |
| Merma fuera de rango (sobre el límite de Gerencia) | `MERMA_ACCION_PRODUCCION` (nueva) | Jefe de Producción y quien ingresó el parte | En el parte: acción correctiva o motivo de la merma alta |

- **Calidad ya no recibe estas tareas ni las cierra.** Solo reporta: registra el control, la observación y la
  validación de la merma (grano bueno y dañado), que sigue igual.
- Destinatarios en producción: `ALERTAS_ROLES_CAMBIO` quita a Calidad y a todos los Asistentes de Producción, y deja al
  Jefe de Producción. A quien ingresó el parte le llega por usuario.
- Levantan el Jefe de Producción, quien ingresó el parte, el Asistente de Producción y la Jefatura de Operaciones
  (`produccion_obs.puede_levantar`). Al levantar, la tarea se cierra sola y la acción queda en el parte, con usuario y
  hora.
- Si completan la tarea desde la alerta, la acción también queda en el parte (`alerts.complete` → `al_completar`).
- La alerta tiene el botón **«Ir al parte para levantarla»**.
- Columna nueva `merma_validations.accion_produccion`, con la migración aditiva `0088_v152.py`.

## Fotos: se ven todas

Las pantallas ya listaban todas las fotos guardadas, pero al tocar una el visor mostraba solo esa. Ahora el visor
(`static/ux.js`) pasa por **todas las fotos del mismo grupo**:

- botones ‹ y ›, con el contador «2 de 3»;
- flechas del teclado;
- deslizar el dedo en el celular.

Con V151, además, se pueden elegir varias fotos a la vez al subirlas.

## Pruebas

`tests/test_v152.py`:

- control no conforme: tarea a Producción; Calidad no puede levantar; Producción levanta;
- observación de línea levantada por Producción;
- merma fuera de rango, con la tarea y la acción registrada;
- tarea completada desde la alerta;
- la pantalla del parte y el visor.
