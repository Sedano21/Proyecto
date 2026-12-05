# Ronda V135: crear solicitud a Producción sin fallo y movimientos dentro del almacén 1560

**Fecha:** 05-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V135 (`ubicaciones_internas`)

## 1. «Requerimientos a Producción»: fallo al crear la solicitud
**Observación:** el Líder Operativo registraba cantidad, fecha, producto y cliente, pulsaba «Crear solicitud preliminar» y aparecía «Ocurrió un fallo en el sistema (NameError: cannot access free variable 'g' where it is not associated with a value in enclosing scope)», código E261204-152307-CA52.

**Causa:** en la vista `produccion.requests`, más abajo en la misma función, una variable local se llamaba `g`: el grupo de capacidad de cada línea. Para Python eso convertía `g` en variable local de toda la función, y la acción de crear la solicitud ya no veía el `g` de Flask (el usuario conectado). Fallaba **siempre** al crear desde esa pantalla, para cualquier perfil. Ninguna prueba enviaba ese formulario.

**Cambio:**
- La variable local se renombró a `gr`.
- Una prueba nueva crea la solicitud desde la web. Con el código anterior reproduce el mismo `NameError` y con la corrección pasa.
- Se revisó **toda** la aplicación con un análisis del código buscando el mismo patrón. Solo aparece en funciones de servicios donde `g` es una variable propia, no la de Flask, y ahí no causa error.

## 2. Movimientos punto a punto dentro del mismo almacén (1560)
**Pedido:** «Deberían poder hacer movimientos dentro del mismo almacén, del 1560 al 1560. Dentro del 1560 manejan 2 ubicaciones: miniracks y acumulativos… y como solo hay PT y MQ, en el campo de producto terminado solo deberían salir los productos con código PT y MQ, porque lo que se quiere es tener todos los movimientos registrados.»

**Cambios:**
- **Ubicación interna:** al elegir «Almacén 1560» como origen o como destino aparece el selector «Ubicación dentro del almacén» (Miniracks / Acumulativos), y es obligatorio.
- **Cómo se registra:** el movimiento queda como «Almacén 1560 · Miniracks → Almacén 1560 · Acumulativos».
- **Validaciones:**
  - de 1560 a 1560 sin ubicación: pide elegir la ubicación de origen y de destino;
  - la misma ubicación en origen y destino sigue siendo «el mismo punto»;
  - una ubicación que no corresponde al almacén se rechaza.
- **Configurable:** parámetro `ubicaciones_internas`, por defecto `{"1560": ["Miniracks", "Acumulativos"]}`. Sirve para agregar otras ubicaciones u otros almacenes.
- **Producto terminado:** el campo de «Pallet de PT» y «Muestra» lista solo los códigos **PT** y **MQ**.
- **De paso:** el buscador de productos de V130 ahora toma la lista que la pantalla asigna al campo según lo que se mueve (PT, granel o MP). Antes se quedaba con la primera.

## Archivos
`app/views/produccion.py`, `app/services/supply.py` (`ubicaciones_internas`, `ubicaciones_de`, `zone_from_form`,
`request_move`), `app/views/suministro.py`, `app/templates/moves.html`, `app/static/v130.js` (`v=1.2`), `app/catalogs.py`,
`tests/test_v135.py`.
