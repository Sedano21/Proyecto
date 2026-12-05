# Ronda V137: listas correctas en movimientos y comentario de la OV en picking

**Fecha:** 05-dic-2026 · **Migración:** ninguna · **Catálogo:** sin cambios

## 1. Formulario «Solicitar movimiento»
**Observaciones:** en «Pallet de PT» deberían salir primero los PT; con «Materia prima» salían GR y deberían salir MP; quitar el buscador de los selectores pequeños; «Asignar a» no debería tener un scroll dentro de la ventana.

**Cambios:**
- **Listas por el prefijo del código:**
  - «Pallet de PT» y «Muestra»: primero **PT** y luego **MQ**;
  - «Materia prima»: solo **MP**;
  - «Granel»: solo **GR**;
  - «Remanente»: MP y GR.
- **Causa de que salieran GR en «Materia prima»:** el buscador de V130 y el anterior (v76) se disputaban el campo. Al enfocarlo, el anterior quitaba la lista nueva y el de V130 se quedaba con la inicial (MP + GR).
  - Ahora el de V130 actúa primero (fase de captura), toma la lista que la pantalla acaba de asignar y deja sin efecto al anterior en ese campo (`v130.js?v=1.3`).
  - Comprobado en el navegador: «Materia prima» muestra MP-…; «Pallet de PT» muestra PT-… primero.
- **Sin buscador** en los selectores pequeños del formulario: zona, almacén, qué se mueve, prioridad y aviso.
- **«Asignar a»:** casillas en cuadrícula (dos columnas en computadora, una en celular), sin scroll interno. Sin marcar a nadie: «quien esté disponible».

## 2. Comentario de la OV en picking
**Pedido:** «En Programación de picking y el Consolidado del picking, en la lista de los productos con sus OV deberían jalar los comentarios, porque hay OV donde colocan para qué campamento va o si va picado por partes.»

**Cambios:**
- Nueva columna **«Comentario de la OV»** en:
  - Programación de picking: en las OV de arriba y en los productos de abajo, con el comentario de cada OV si son varias;
  - Preparación por prioridad;
  - Consolidado del picking: pantalla, PDF y Excel.
- **Origen:** el comentario es el de la OV en SAP (campo «Comments»). Antes solo se copiaba al crear la OV en el módulo; ahora también se **actualiza** cuando cambia en SAP. No se toma el texto que el propio módulo escribe al crear la OV en SAP.

## Archivos
`app/templates/moves.html`, `app/static/v130.js`, `app/static/style.css` (`v=1.5.2`), `app/templates/base.html`,
`app/services/uploads.py`, `app/services/almacen_v66.py`, `app/templates/_v128_tabla.html`, `app/templates/v66_consolidado.html`,
`tests/test_v137.py`.
