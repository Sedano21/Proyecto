# Ronda V142 – Guion («no aplica») en todo lo que registra Calidad (07-dic-2026)

> «En Calidad sigue sin dejarle que coloque guion; en general para todo lo que Calidad registre que le permita colocar
> guiones.» (Foto: ficha de control de granos en el celular, «Grano enfermo» con «-» → «Debes introducir un número».)

## Causa

V115 hizo que los formatos generales de Calidad aceptaran «-». Pero varias pantallas de Calidad usan el campo numérico
del navegador (`type="number"`), que no deja enviar un guion:

- la ficha de control de granos dentro del parte (`_v102_ficha_granos.html`);
- los pesos del control en el proceso (`_v74_controles.html`);
- la validación de merma (`cal_linea.html`);
- la inspección (`cal_inspeccion.html`);
- las fechas de producción del lote (`cal_lote_fechas.html`);
- los ingresos del informe de recepción (`v74_informes_recepcion.html`);
- la cantidad de las líneas de fumigación (`cal_form.html`).

## Qué se hizo

- **Pantallas:** esos campos pasan a ser de texto con teclado numérico (`inputmode="decimal"`) y aceptan un número
  (con punto o coma), «-», «–», «—», «--» o «N/A». Llevan la marca `data-guion`.
- **Botón «–»:** `static/v142.js` agrega un botón «–» al lado de cada campo `data-guion`, porque algunos teclados
  numéricos de celular no traen guion. Un toque escribe «-» y otro lo borra.
- **Servidor:** `quality.es_no_aplica` y `quality.sin_guion` interpretan el guion como «no aplica»:
  - ficha de granos: guarda «no aplica» en `_no_aplica`, muestra «-» en la tabla y permite una fila con todo «-»;
  - pesos del control, puntaje y número de hallazgos: el guion queda vacío;
  - merma: el grano bueno o dañado con «-» se acepta, pero vacío sigue siendo obligatorio;
  - fechas de producción y líneas de fumigación: el guion se toma como sin cantidad;
  - ingreso del informe de recepción: la cantidad sigue siendo obligatoria y se pide escribirla.

## Pruebas

`tests/test_v142.py`:

- ninguna de esas plantillas usa `type="number"`;
- los helpers;
- ficha de granos con guiones;
- pesos, merma, fumigación e ingresos;
- el script cargado en la página.
