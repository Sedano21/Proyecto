# Ronda V110 (03-dic-2026): alertas que se cierran solas al resolverse y observaciones de Comercial

Observaciones de la marcha blanca de Comercial (Ventas) del 03-dic-2026. Solo datos ficticios en pruebas
(`tests/test_v110.py`). Parte de `d4f370b`; el punto de recuperación local es la etiqueta `recuperacion/antes-v110`.

## 1. «Las alertas no se actualizan: si está resuelto ya no debería aparecer»
- **Causa:** las alertas de condición se cerraban solo si se volvía a revisar el mismo documento. Ejemplo de la
  observación: «OV …: falta precio mínimo para validar». Aunque luego se completara la lista de precios o se asignara el
  canal del cliente, nadie volvía a validar esa OV y la alerta quedaba abierta.
- **Qué se hizo:** servicio nuevo `services/alertas_vigencia.py`. Vuelve a revisar cada alerta abierta contra el estado
  actual de su documento y, si la condición desapareció, la cierra con el motivo (`close_by_system`). La alerta sale del
  panel y queda en el historial.

| Alerta | Se cierra cuando |
|---|---|
| Falta precio mínimo para validar | La OV ya tiene mínimo: se vuelve a validar y, si queda bajo el mínimo, se avisa como siempre. También cuando la OV ya salió o se canceló. |
| OV sin despachar (retraso), aviso al ejecutivo | La OV se despachó, se cerró o se canceló, o se reprogramó a una fecha que aún no vence. |
| OV en riesgo de no despacharse | La OV se despachó, se cerró o se canceló. |
| Precio bajo el mínimo, en el límite o bajo el costo | La OV se canceló o se cerró. |
| Lote por vencer o con tiempo máximo de almacén | El lote ya no tiene saldo o ya no está disponible. |
| Sobrecarga de la ruta | La ruta ya no tiene sobrecarga o terminó. |
| SOAT por registrar o sin SOAT | Se registró un SOAT vigente. |

- **Cuándo corre:**
  - en las verificaciones periódicas: paso `alertas_resueltas`, cada minuto con el hilo de verificaciones;
  - **en el momento** en que el Jefe Comercial carga la lista de precios, agrega o edita un precio, o asigna el canal de
    un cliente. Así, quien mira el panel ve el cambio al refrescarse (la lista de alertas se actualiza sola).
- **Qué no hace:**
  - no borra alertas;
  - no toca las que tienen una incidencia abierta;
  - no cierra tareas que una persona debe atender (aprobaciones, asignaciones).

## 2. Búsqueda de productos por nombre (punto 4)
- **Antes:** al escribir en «Producto» de la OV, la búsqueda por nombre solo encontraba el texto seguido. «arveja 5 kg»
  no encontraba «ARVEJA VERDE PARTIDA * 5 KG»; por código sí funcionaba.
- **Ahora:** busca todas las palabras escritas, en cualquier orden, y muestra hasta 60 coincidencias. Vale para todas
  las listas con sugerencias (productos, clientes…).
- **Dónde:** `static/v76.js` (versión 1.3).

## 3. Observaciones que requieren definición (consultadas al usuario)
1. **Direcciones de entrega del cliente.** La sincronización de clientes con SAP no trae las direcciones de entrega del
   socio de negocio; trae solo la dirección fiscal. La ficha y la OV solo muestran los lugares cargados a mano o por
   Excel.
2. **Ejecutivos.**
   - La lista sale de los usuarios con perfil Ejecutivo de Ventas, Coordinador de Ventas o Jefe de Ventas, con el nombre
     escrito al crear el usuario.
   - No se trae de SAP la lista de empleados de ventas.
   - Faltan nombres y algunos están mal escritos en esos usuarios.
3. **Plantilla de carga de OV sin valores predeterminados.** Hay que definir cuáles valores predeterminados se esperan.
4. **Canal en la OV (foto 1).** No se reprodujo: con un cliente sin canal, elegir CATERING solo en la lista deja crear
   la OV. Al estar el cliente sin canal hay que elegirlo en cada OV; se resuelve asignando el canal a los clientes
   (punto 5).
5. **Clientes sin ejecutivo ni canal (foto 2).** La sincronización con SAP no trae el empleado de ventas ni el grupo del
   cliente. Por eso no se asignan solos.
6. **Precio mínimo de SAP (foto 3).** El precio mínimo sale de la lista de precios que carga el Jefe Comercial en el
   módulo (Excel). Hoy el módulo no lee listas de precios de SAP.

Cambiar lo que se lee de SAP (direcciones, empleado de ventas, grupo y listas de precios) modifica la integración con
SAP, así que se consultó antes de hacerlo.

## Pruebas
- `tests/test_v110.py`: 5 pruebas.
  - La alerta «falta precio mínimo» se cierra al agregar el precio.
  - La misma alerta se cierra al asignar el canal del cliente.
  - La revisión periódica cierra la OV reprogramada y deja abierta la que sigue atrasada.
  - El paso nuevo está en las verificaciones.
  - Búsqueda por palabras.
- Se probó en el navegador (copia local con datos ficticios): búsqueda por palabras y creación de la OV eligiendo el
  canal solo en la lista.
- **Pruebas relacionadas** (20 archivos de precios, clientes, verificaciones y alertas, más migraciones y
  configuración): 269 aprobadas y 1 omitida.
- **Una prueba que depende de la hora:** `test_v17::test_tiempos_de_respuesta_y_desempeno` falló entre las 00:00 y las
  00:40 hora de Perú. Registra un movimiento terminado «hace 20 minutos», que a esa hora cae en el día anterior. No la
  causa esta ronda.
- Suite completa: **967 passed, 1 skipped** (16 min, corrida después de las 00:40 hora de Perú; línea base 962 + 5 nuevas, sin regresiones).
