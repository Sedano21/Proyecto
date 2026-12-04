# Ronda V130: búsqueda de productos en todos los campos y semáforo de inventario de Gerencia

**Fecha:** 04-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V130 (`semaforo_stock_meses`, `semaforo_venc_dias`,
`almacen_capacidad_ton`, permiso `almacen.capacidad`)

## 1. Búsqueda de productos (Calidad y todos los módulos)
**Observación:** «cuando escribe no figura las opciones que puedan corresponder al producto, como sí se hace en los demás módulos… en cada búsqueda debe figurar el listado de productos».

**Cambios:**
- **Listado propio (`app/static/v130.js`)** bajo todo campo de texto con lista de sugerencias, en todos los módulos. La lista nativa del navegador casi no se ve en el celular.
  - Al enfocar el campo ya muestra las opciones.
  - Al escribir filtra por código o descripción, con varias palabras en cualquier orden y sin importar tildes.
  - Se elige tocando la opción o con las flechas y Enter; Esc lo cierra.
- **Campos de producto que eran texto libre:** consolidado de picking, liquidaciones, mantenimiento, plan semanal, ficha de granos, novedades de carga y configuración comercial. Ahora consultan los productos al servidor mientras se escribe (`/api/productos/sugerencias`, `data-sug="productos"`).
- **Formularios de registro de Calidad:** la lista de productos incluye toda la mercadería, primero la que tiene stock. Antes solo mostraba los productos con lote en stock, y lo que se recibe aún no lo tiene.

## 2. Semáforo de inventarios: modelo de Gerencia
Se toma el modelo «SEMÁFORO DE PRODUCTOS – ALMACENES EXTERNOS» y «CAPACIDAD X ALMACÉN». En Panel general › Semáforo de inventarios hay cuatro pestañas:

- **Por stock (tiempo en almacén)**, la pestaña inicial.
  - **Cálculo:** por lote, los meses desde el ingreso al almacén (fecha de admisión de SAP, 30 días por mes).
  - **Niveles:** 🟢 menos de 3 meses, 🟡 de 3 a 6 meses, 🔴 más de 6 meses o vencido (parámetro `semaforo_stock_meses`).
  - **Columnas, como en el modelo:** artículo, lote, almacén, kilos, estado (Liberado / Cuarentena / Bloqueado), vencimiento, producción, ingreso y meses. Costo unitario y valorizado solo para quien ve costos.
  - **Resumen:** total y por nivel, con toneladas.
  - **Exportación:** Excel con las columnas del modelo.
- **Por vencimiento.**
  - **Cálculo:** días que le quedan al lote hasta su fecha de vencimiento.
  - **Niveles:** 🔴 vencido o vence en 30 días o menos, 🟡 hasta 90 días, 🟢 más (parámetro `semaforo_venc_dias`, **por confirmar**).
- **Capacidad por almacén.**
  - **Datos por almacén:** tipo (propio o alquilado), capacidad instalada (t), stock actual (t), disponible (t), % de ocupación, estado y % del stock total, con observaciones.
  - **Estados:** 🟢 óptimo por debajo del 70 %, 🟡 alerta del 70 al 90 %, 🟠 crítico del 90 al 100 %, 🔴 sobrecarga por encima del 100 %. Sin capacidad registrada, «variable».
  - **Indicadores:** ocupación global, almacenes en sobrecarga, espacio disponible y stock total, más el ranking de los 3 almacenes con más stock.
  - **Registro de la capacidad:** con el lápiz de cada almacén, para el permiso `almacen.capacidad` (Jefe de Logística, Jefe de Operaciones y Coordinación de Almacén). Las capacidades del archivo no se cargan en el código, porque son datos reales: se registran en el módulo.
- **Abastecimiento (cobertura de OV):** el semáforo que ya existía (V70), sin cambios.

**Filtros:** almacenes externos (por defecto), todos o uno; producto o lote, con sugerencias; y nivel del semáforo.

## Archivos
`app/static/v130.js`, `app/static/style.css`, `app/templates/base.html`, `app/views/__init__.py`
(`product_suggestions`), plantillas con `data-sug="productos"`, `app/templates/cal_form.html`, `app/views/calidad.py`,
`app/services/semaforo_lotes.py`, `app/views/almacen.py` (`_semaforo_lotes`), `app/templates/v130_semaforo_lotes.html`,
`app/templates/_v130_sem_tabs.html`, `app/templates/v70_semaforo.html`, `app/catalogs.py`, `tests/test_v130.py`.
