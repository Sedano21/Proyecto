# Ronda V94 (01-dic-2026): eliminar unidades y choferes, y fotos sin límite

## Observaciones

- «Eliminar la unidad BHV890 – a chofer Jaramillo; hay 2 choferes de prueba que también hay que eliminar».
- «En la inspección del chofer debe dejarle tomar varias fotos al carro, porque solo deja tomar foto adelante y atrás».
- «Cuando distribución carga la foto de los vehículos, debe poder subir tantas fotos como sea posible; no limites la
  cantidad de fotos, esto como regla en general».

## 1. Eliminar unidades y conductores (Distribución → Flota y conductores)

Cada unidad y cada conductor tiene el botón **✕ Eliminar**. Lo usa quien administra la flota (permiso
`distribucion.flota`) y pide un motivo.

**Qué pasa al eliminar**
- **Sin historial:** se borra.
- **Con historial** (rutas, checklists, combustible, documentos, mantenimiento…): queda **de baja**. Ya no aparece en
  Flota, ni en las listas para asignar rutas, ni en el checklist, ni en mantenimiento, ni en la carga de la programación
  por Excel. Su historial se conserva y se ve con «Ver los dados de baja».
- **En una ruta activa:** no se elimina. Primero hay que quitarlo de la ruta, con el lápiz de la ruta.
- **Conductor con usuario:** se puede desactivar también su usuario (casilla marcada por defecto). Si su usuario sigue
  activo, el conductor queda de baja en lugar de borrarse, para que la ficha no se vuelva a crear sola.
- La eliminación queda en la auditoría.

**Importante:** la eliminación de BHV890, del chofer Jaramillo y de los 2 choferes de prueba se hace en el servidor,
desde esa pantalla. Desde aquí no hay acceso a la base del servidor, así que todavía no se ha eliminado nada.

## 2. Inspección del vehículo con todas las fotos que se quiera

En el checklist vehicular (inicio y fin del día) siguen siendo obligatorias la foto de adelante y la de atrás. Además hay
un campo **«Más fotos del vehículo»** (costados, llantas, cabina, daños…) **sin límite**. Todas se ven en el checklist y
en el panel de Seguridad.

## 3. Regla general: fotos sin límite de cantidad

**En el sistema**
- Se quitó el tope de fotos al guardar evidencias. Antes eran 10 por envío en la carga y 20 en la inspección.
- Las fotos de la ruta aceptan **varias fotos a la vez**:
  - etapas de la carga (Almacén, chofer, Seguridad);
  - incidencia durante la carga;
  - fotos del vehículo al retornar.

**En el celular**
- En todo campo de varias fotos, cada vez que se toca y se toma o elige una foto, esta **se agrega** a las anteriores:
  no se pierden las ya tomadas. El campo muestra cuántas fotos van.
- Las fotos grandes se reducen en el mismo celular (lado mayor de 1920 px) antes de enviarse. Así se pueden subir muchas
  fotos juntas.

**En el servidor**
- El tamaño máximo de un envío sube de 40 MB a 300 MB (variable `MAX_UPLOAD_MB`).
- Si hay un proxy delante del servidor (por ejemplo nginx), su límite de tamaño (`client_max_body_size`) debe ser por lo
  menos ese valor.

## Técnico

- Migración `0076`: columna `baja` en `vehicles` y `drivers`.
- `fleet.eliminar(user, tipo, id, motivo, desactivar_usuario)`.
- `save_evidences(..., maximo=None)` ya no corta la lista de fotos.
- `app/static/v94.js`: acumula las fotos y reduce las grandes.
- Pruebas: `tests/test_v94.py`.
