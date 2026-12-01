# Ronda V92 (01-dic-2026): eliminar los registros de prueba antes de la marcha blanca

## Observación

«¿Puedes eliminar los tickets de mantenimiento y sistemas, también las observaciones de la marcha blanca, también los
movimientos punto a punto de montacarguista? Porque a partir de hoy, 1 de diciembre, recién va a ir la marcha blanca».

## Qué se hizo

Nueva pantalla **Sistemas → Eliminar registros de prueba** (`/sistemas/inicio-marcha-blanca`). Solo la ve Sistemas
(permiso `usuarios.administrar`).

**Qué se elimina**
- Los registros creados **antes de la fecha de corte**, que por defecto es el 01/12/2026. Lo registrado desde ese día no
  se toca.
- Categorías que se pueden elegir:
  - tickets de mantenimiento y sistemas;
  - observaciones (botón «Reportar observación»);
  - movimientos punto a punto del montacarguista.

**Pasos de seguridad**
1. La pantalla muestra primero cuántos registros hay de cada categoría.
2. Para eliminar hay que escribir **ELIMINAR**.
3. Antes de eliminar se genera un **respaldo completo** de la base (Sistemas → Respaldos), que permite recuperarlos.

**Lo que se conserva**
- Las alertas y tareas que apuntaban a esos registros se cierran con el motivo «Registro de prueba eliminado al iniciar
  la marcha blanca». No se borran y quedan en el historial.
- Las órdenes de trabajo de mantenimiento creadas desde un ticket se conservan, sin el enlace al ticket.
- La eliminación queda en la auditoría.

## Importante

La eliminación se hace en el servidor, desde esa pantalla, por un usuario de Sistemas. Desde aquí no hay acceso a la base
del servidor, así que no se ha borrado nada todavía.

Pruebas: `tests/test_v92.py`.
