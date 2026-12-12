# Ronda V160 – Emparejar los EAN de GS1 con SAP por marca, tamaño y producto

## Observación (12-dic-2026)
«Son 140 códigos que no están enlazados… en la descripción dice 500 GR y en las opciones hay uno de 500 G, a pesar de
que la descripción dice QUINUA CANTACLARO.»

## Causa
- El Excel de GS1 no trae «nombre genérico», así que la regla exacta (V76) no aplicaba y quedaba solo la comparación por
  parecido de palabras (exige 60 % y ventaja clara).
- El tamaño solo se tomaba de «Contenido»; en los paquetes (EAN-14) «Contenido» dice «12 UNIDADES» y el «500 GR» está en
  la descripción.

## Qué se hizo
- `parte._emparejar_por_presentacion` (se usa en `emparejar_gtin`, al cargar y con «Volver a emparejar con SAP»):
  - misma marca, mismo tamaño (de «Contenido» o de la descripción: «X 500 GR», «500 GRBOLSA», «X 1 KG», «85 G») y el
    nombre del PT (sin marca ni tamaño) contenido en la descripción de GS1;
  - si hay una variedad más específica que también calza (p. ej. «QUINUA ROJA» en otro tamaño), no se asigna;
  - paquete (EAN-14, «X 12 UDS» / «12 UNIDADES»): se prefiere el PT del paquete con esas unidades; si no existe, el de
    la unidad;
  - si no es seguro (p. ej. «SEMILLAS DE CHIA» y solo existe «CHIA NEGRA * 500 G»), queda para asignar a mano.
- No se aplica solo sobre la base: el usuario pulsa «Volver a emparejar con SAP» (las asignaciones hechas a mano no se
  tocan).

## Pruebas
- `tests/test_v160.py`.

## Sin migración.
