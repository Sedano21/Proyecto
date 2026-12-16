"""V190 (16-dic-2026): la Jefatura de Operaciones tiene todos los permisos de los perfiles de Distribución, Almacén,
Logística y Producción en todo el sistema (también los dados en Configuración). Datos ficticios."""
from sqlalchemy import select

from app.models import Role, RolePermission
from app.seed import _jefe_operaciones_todo


def _perms(s, rol):
    return {rp.perm_code for rp in s.execute(select(RolePermission).where(RolePermission.role_code == rol)).scalars()}


def test_tiene_los_permisos_de_las_cuatro_areas(app, s):
    jop = _perms(s, "JEFE_OPERACIONES")
    for r in s.execute(select(Role).where(Role.area.in_(["Distribución", "Almacén", "Logística", "Producción"]))).scalars():
        assert _perms(s, r.code) <= jop, r.code
    for p in ("picking.asignar", "picking.validar_final", "distribucion.guia_modificar", "produccion.liquidar"):
        assert p in jop


def test_toma_tambien_lo_dado_en_configuracion(app, s):
    s.add(RolePermission(role_code="COORD_LOGISTICA", perm_code="facturas.cargar", origen="DEFINIDO", fuente="prueba"))
    s.commit()
    _jefe_operaciones_todo()
    s.commit()
    assert "facturas.cargar" in _perms(s, "JEFE_OPERACIONES")
    assert _jefe_operaciones_todo() == 0  # no repite
