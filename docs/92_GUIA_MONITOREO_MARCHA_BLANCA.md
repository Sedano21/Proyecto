# 92 · Guía de monitoreo de la marcha blanca (Logística y Almacén, Producción y Calidad)

Fuente: el pedido del usuario del 01-dic-2026. Se pidió una guía para monitorear la marcha blanca en Logística (Almacén),
Producción y Calidad, con todas las funciones, capturas y lo que hace cada rol.

## Entregables
- **PDF imprimible:** `docs/capacitacion/marcha_blanca/Guia_monitoreo_marcha_blanca.pdf`.
  - A4, 123 páginas.
- **Página web:** la misma guía, publicada para compartir, con navegación por secciones.

## Contenido
1. **Ritmo del día:** línea de tiempo de 07:00 a 18:00 con un carril por área. Muestra quién hace qué y a qué hora.
   - Una tabla indica dónde se comprueba cada paso en el sistema.
2. **Controles diarios:** 24 controles, 8 por área, cada uno con la pantalla donde se ve.
   - Incluye cómo reportar: observación, avería, código de fallo y diferencias con SAP.
3. **Fichas por rol:** 15 roles, cada uno con:
   - qué hace y qué hace cada día;
   - qué revisa quien monitorea;
   - qué no hace;
   - su Inicio y sus pantallas principales con captura;
   - la lista completa de las funciones de su menú.
4. **Catálogo de pantallas:** 106 pantallas del menú de esos roles, más 4 de detalle: tarea de picking, parte en proceso,
   parte liquidado y certificado. Cada una tiene:
   - captura;
   - para qué sirve;
   - qué revisar;
   - quién la usa.

## Roles cubiertos
| Área | Roles |
|---|---|
| Logística y Almacén | Jefatura de Logística, Coordinación de Logística, Supervisores de Almacén 1560 y 1524, Supervisión por almacén, Líder Operativo, Asistente y Auxiliar de Almacén, Montacarguista |
| Producción | Jefatura de Producción, Asistente de Producción |
| Calidad | Jefatura, Supervisor y Asistente de Calidad |
| Monitoreo general | Jefatura de Operaciones |

## Cómo se armó
- **Funciones de cada rol:** se tomaron del menú real que el sistema muestra a cada usuario de prueba. Ese menú depende
  de los permisos; no se escribieron a mano.
- **Acciones críticas:** quién libera lotes, aprueba certificados, valida conteos, autoriza traslados, asigna picking y
  liquida se comprobó con la matriz de permisos.
- **Para qué sirve cada pantalla:** se toma del texto de ayuda que la pantalla muestra, salvo donde se escribió una
  descripción propia (`contenido.py`).
- **Capturas:** son de la base de demostración (datos ficticios), completada con un picking en curso, un pedido de
  última hora, un movimiento, un conteo, una solicitud de fumigación, un parte en proceso y un certificado completo.
- **Asistente de Producción:** la guía describe el caso normal (`asist.produccion2`). El Asistente 1 de la demostración
  tiene además los permisos del Jefe, porque está designado como su reemplazo.

## Regenerar
Los scripts están en `docs/capacitacion/marcha_blanca/generador/`. Se necesitan Node con Playwright y Chromium.
1. Crear la base de demostración y levantar el sistema en el puerto 5088:
   - `python -m app.cli demo` y `python -m app.cli demo-dia`;
   - `python generador/preparar.py`;
   - `PORT=5088 python run.py`.
2. En la carpeta del generador:
   - `node menus.js menus.json`;
   - `node caps.js menus.json img2`.
     Revise los números de la tarea de picking, los partes y el certificado de la lista `DET`, porque dependen de la base.
3. Armar y exportar:
   - `python armar.py site/index.html`;
   - copiar `img2/` a `site/img/`;
   - `node pdf.js <ruta del PDF>`.

## Observación encontrada
- **Qué falla:** el detalle de los certificados ficticios que crea `demo-dia` responde con error 500, porque esos
  certificados se guardan sin los datos de humedad.
- **Por qué no afecta la operación:** los certificados que genera el flujo normal sí guardan esos datos, como se comprobó.
- **Recomendación:** hacer que la pantalla del certificado tolere datos incompletos, por si existiera un certificado
  antiguo con datos parciales.
