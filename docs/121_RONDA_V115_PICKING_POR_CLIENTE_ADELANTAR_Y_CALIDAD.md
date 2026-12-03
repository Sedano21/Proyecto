# Ronda V115 (03-dic-2026): picking por cliente, adelantar picking, tareas del auxiliar y Calidad (resultado automático y «-» cuando no aplica)

Observaciones de la marcha blanca de Almacén y Calidad del 03-dic-2026. Solo datos ficticios en pruebas
(`tests/test_v115.py`). Parte de `9ed29d4`; el punto de recuperación local es la etiqueta `recuperacion/antes-v115`.

## 1. Fumigación: el resultado es automático
Observación: «en fumigación hay un select que dice automático; debe ser automático, no seleccionar, porque entonces no
tiene sentido».
- En el registro de fumigación ya no se elige el resultado: se muestra «Automático: lo da la evaluación del registro».
- En el servidor, el formato de fumigación ignora un resultado enviado a mano (`FORMATOS_RESULTADO_AUTOMATICO`).
- Los demás formatos siguen igual.

## 2. Calidad: guion cuando no aplica
Observación: «la normativa pide colocar guion cuando no aplica, pero no lo permite».
- **Qué acepta:** los campos numéricos de los formatos de Calidad (humedad, grano enfermo…) aceptan **«-»** (también
  «–», «—» o «N/A») además de números con coma o punto.
- **Cómo se guarda:** como «no aplica»; el campo queda vacío y su nombre en `_no_aplica`, sin contar en las
  evaluaciones. En el registro se muestra «- (no aplica)».
- **Corrección del registro:** acepta lo mismo, y pasar de número a «-» queda en el historial de ediciones.
- **Texto que no es número:** da el mensaje «Humedad (%): escriba un número, o «-» si no aplica».

## 3. Asignar picking por cliente
Observación: el Líder Operativo quiere ver por fuera los clientes del día (o del filtro) y, dentro de cada cliente con
despacho, el consolidado de sus OV, para asignar todo de una vez sin entrar OV por OV.
- La programación de picking ya agrupaba por cliente y tenía el consolidado «Un solo picking de las N OV» (V43).
- **Ahora**, en cada cliente, por fecha de despacho y almacén:
  - el botón dice «Un solo picking de las N OV · … · Ver consolidado»;
  - quien asigna tiene ahí mismo **«Asignar las N OV»**: elige una o varias personas y asigna todas las OV del cliente
    sin salir de la lista (`volver` regresa a la lista).

## 4. Adelantar picking de otro día
Observación: «a veces pican un día antes: debería salir un botón de adelantar picking de otro día».
- **Dónde:** en la vista diaria, para quien asigna, la sección **«Adelantar picking de otro día»**.
- **Qué muestra:** por defecto el picking pendiente del siguiente día hábil; se puede elegir otra fecha. Aparece por
  cliente, con sus OV.
- **Qué hace «Adelantar al dd/mm»:** pasa ese picking al día que se está viendo (hoy) y el personal asignado recibe de
  nuevo su tarea con la nueva fecha.
- **Restricciones:** no se adelanta a una fecha pasada ni lo hace quien no asigna picking.
- **Dónde:** `picking.adelantar`, ruta `alm.picking_advance`.

## 5. El auxiliar no veía en tareas el picking asignado
- **Causa:** «Mis tareas» del inicio mostraba solo lo designado a la persona o a su cargo. El aviso «Picking asignado» se
  dirige a la persona por nombre, así que no aparecía. Al Auxiliar de Despacho, que es de otra área, tampoco le aparecía
  en el panel de alertas.
- **Ahora:**
  - la tarea «Picking asignado» cuenta como designada a esa persona (`TAREAS_PERSONALES`): aparece en «Mis tareas» y en
    su panel, y la puede atender;
  - al reasignar el picking, la tarea de quien ya no lo tiene se cierra;
  - al terminar el picking, la tarea se cierra sola.
- **La pantalla de picking del auxiliar** ya mostraba solo lo que le asignaron (no el de sus compañeros). La prueba lo
  confirma.

**Dónde:**
- `services/quality.py` (`parse_form`, `register`), `services/calidad_v74.py`;
- `services/picking.py` (`assign`, `adelantar`, `cerrar_asignacion`, `finish`), `services/alerts.py`
  (`is_assignee`, `TAREAS_PERSONALES`);
- vistas de Almacén (`picking_schedule`, `picking_advance`, `picking_customer`);
- plantillas `cal_form.html`, `cal_record.html`, `picking_schedule.html`.

**Sin cambios de base de datos ni de catálogo.**

## Pendiente: picking con el celular como RF (escaneo de etiquetas)
Se trabaja en la ronda siguiente: modo escaneado (foto de la etiqueta de PT unidad, PT paquete o GR/MP) y modo
semimanual (lo de SAP, como ahora), siempre con validación de lo leído.

## Pruebas
- `tests/test_v115.py`: 5 pruebas.
  - Fumigación automática.
  - Asignar todas las OV del cliente desde la lista.
  - El auxiliar ve su picking en «Mis tareas» y solo su picking; la reasignación cierra su tarea.
  - Adelantar picking.
  - «-» cuando no aplica en Calidad.
- `tests/test_v43.py`: sigue pasando (el botón conserva «Un solo picking»).
- El patrón del campo numérico se verificó en el navegador (bandera `v`).
- Pruebas relacionadas: picking, tareas y alertas (39 archivos): 498 aprobadas y 1 omitida; Calidad (13 archivos): 150
  aprobadas.
- Suite completa: **987 passed, 1 skipped** (16 min; línea base 982 + 5 nuevas, sin regresiones).
