# Ronda V79 (28-nov-2026): Seguridad, Mi ruta, documentos y revisión de errores

Fuente: el mensaje del usuario del 28-nov, con tres capturas.

Las pruebas y el ejemplo de práctica usan solo datos ficticios.

## Qué se hizo

### Revisión de errores
- **Lista de sugerencias detrás del diálogo** (3.ª captura). La lista que aparece al escribir un producto quedaba
  detrás del diálogo «Registrar plan». Ahora se dibuja dentro del diálogo, por encima de todo, y se ubica arriba o abajo
  del campo según el espacio disponible. Vale para todos los diálogos.
- **Diálogo del plan:** es más ancho. Cada producto es una tarjeta («Producto 1», «Producto 2»…) con sus campos
  rotulados, en lugar de una tabla que no cabía en el celular.
- **Revisión en el navegador:**
  - Se recorrieron 183 pantallas con los usuarios de Seguridad, chofer, auxiliar de despacho, Coordinación de
    Distribución y Jefatura de Producción: ninguna dio error 500.
  - En el celular, Mi ruta, la práctica, el panel de Seguridad, el plan y el folio no muestran errores de JavaScript ni se
    salen del ancho de la pantalla.

### Documentos como hoja (folio, pre-guía, guía)
- En el celular, el documento ya no se reacomoda: se muestra la hoja A4 completa, achicada al ancho de la pantalla,
  igual que el PDF. Se amplía separando dos dedos.
- Un aviso arriba de la hoja lo explica.

### Botones en lugar de enlaces de texto
- El folio tiene una barra de botones: «Volver» (regresa a la pantalla de origen), «Imprimir / guardar PDF», «Folio
  completo» y «Pre-guía».
- Los enlaces de texto «← …» y «Volver a la ruta / a la OV» de 22 pantallas son ahora botones «‹ …».
- Cuando la pantalla ya tiene su botón de volver, no se muestra el «Volver» general.

### Mi ruta (chofer y auxiliar de distribución), rediseñada
Se rediseñó para usarla con una sola mano en el celular:
- **Cabecera:** placa grande, chofer, auxiliar y una barra de peso cargado frente a la capacidad.
- **Cuatro pasos:** Cargar → Salir → Entregar → Terminar. El paso actual queda resaltado y solo se muestra lo de ese
  paso.
- **Cargar:**
  - Cada guía se despliega. Por producto muestra el lote, la FP y la FV, y dos botones grandes: «Está bien» o «Cambiar
    cantidad». El segundo abre los botones − y +.
  - «¿Algo no está bien con esta guía?» abre las opciones de mal paletizado, observación de calidad y comentario.
  - Botón grande «Confirmar esta guía».
- **Entregar:**
  - Una tarjeta por cliente, en orden, con sus hitos: llegué, me atienden, conformidad, salí.
  - Un solo botón grande con lo que sigue.
  - «Tengo un problema en este cliente» registra el impedimento o la incidencia.
- Peaje, combustible y parqueo, al final.
- **Ruta de práctica para capacitar:** el botón «Practicar con un ejemplo» abre una ruta ficticia (DEMO-000, clientes
  de práctica). Se puede recorrer completa; nada se guarda ni avisa a nadie.

### Seguridad: panel «Seguridad: validaciones de hoy»
Es una sola pantalla con cuatro contadores de lo pendiente y una tarjeta por cada cosa que hay que validar. Cada tarjeta
tiene un botón «Validar».

1. **Checklists vehiculares del día (segundo contraste):**
   - Seguridad marca cada ítem por su cuenta (Bien / Mal / N/A). Puede mostrar lo que marcó el chofer o marcar todo
     igual que el chofer.
   - Lo que no coincide se resalta en rojo antes de guardar.
   - Si hay diferencias, o un punto no negociable en mal estado, el checklist queda OBSERVADO. Las diferencias quedan en
     la nota y se avisa a Distribución y Logística (alerta «CHECKLIST_CONTRASTE»).
   - También se registra el kilometraje que ve Seguridad.
2. **Unidades programadas por Distribución para el día.** «Validar» pide cuatro datos:
   - cantidad contada por producto («Todo cuadra» la llena con lo esperado);
   - estado de la mercadería;
   - vehículo: la placa que ve y si está en orden (una placa distinta de la programada se marca sola);
   - incidente, con hasta 6 fotos.

   Si la ruta está confirmada, también deja la validación de carga contra la guía que exige el despacho. Si algo no está
   conforme, avisa a Distribución, Almacén y Logística (alerta «SEGURIDAD_INCIDENTE»). Las rutas aún no confirmadas se
   listan, pero no se pueden validar.
3. **Traslados entre almacenes:** los autorizados o en tránsito, y los que salen, llegan o se reciben ese día. Se
   validan igual que las unidades.
4. **Llegadas de compras e importaciones:** las previstas hasta 3 días adelante y las atrasadas, con la misma
   validación. Usan el control de llegadas de siempre, ahora con el estado, el vehículo y las fotos.

**Aviso anticipado:** Seguridad recibe estas alertas:
- recepción de compra programada;
- llegada estimada de importación;
- llegada de traslado;
- programación de distribución.

Las validaciones quedan en el mismo historial del control de llegadas, que ahora también registra unidades y traslados.

## Base de datos
- Migración `0063`:
  - `vehicle_checklists.items_seguridad`: lo que marcó Seguridad y las diferencias;
  - `arrival_checks.estado_ok`, `vehiculo_ok` y `detalle`: líneas contadas, observaciones, incidente y fotos.

## Por decidir

| Punto | Situación |
|---|---|
| Quién recibe la alerta de incidente de Seguridad | Propuesto: Distribución, Coordinación de Almacén y Logística. Se ajusta en Configuración de alertas. |
| Días adelante de las llegadas en el panel | 3, propuesto. La pantalla de llegadas permite ver 7, 15 o 30. |
| Traslados «internos» | Todos los traslados del módulo son entre almacenes de la empresa; no hay otro tipo que filtrar. |

## Pruebas
- `tests/test_v77.py`: 12 pruebas, sobre:
  - el contraste que coincide y el que tiene diferencias;
  - la unidad conforme y con incidente, y la ruta propuesta;
  - el traslado y la llegada;
  - los avisos a Seguridad;
  - la pantalla del panel y el acceso denegado;
  - Mi ruta y la práctica;
  - el folio con botones y el diálogo del plan;
  - la lista de sugerencias dentro del diálogo.
- `tests/test_v73.py`: se ajustó al nuevo título de Mi ruta.
- `tests/test_flujos.py`: la alerta de recepción de compra programada ahora también llega a Seguridad.
- Suite completa, ya unida con V77 (menú plegable) y V78 (asistencia de mantenimiento): 826 pruebas aprobadas.
