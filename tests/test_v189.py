"""V189 (15-dic-2026): la asignación de auxiliares ya no es automática al programar el picking; el Líder Operativo usa
«Asignar automáticamente» (solo la fecha de despacho filtrada) o asigna cada cliente; el botón «Asignar auxiliares» se
ve en color de alerta si falta asignar; una sola vez se quitan las asignaciones automáticas de los pickings que no se
iniciaron ni tienen avance. Datos ficticios."""
from app.models import AuditLog
from app.services import picking as pk
from app.services.core import set_param

from .test_v64 import _cliente
from .test_web import csrf


def test_al_programar_queda_sin_asignar_y_el_boton_asigna(app, s, U, new_order):
    o = new_order([("PT-905", 5)])
    t = pk.tasks_of(o)[0]
    assert t.asignados == [] and pk.sin_asignar(o)
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/consolidado?fecha={o.fecha_compromiso.isoformat()}"
    html = c.get(url).get_data(as_text=True)
    assert "Asignar automáticamente" in html and "v189-sin" in html and "sin auxiliar asignado" in html
    r = c.post("/almacen/consolidado/asignar-automatico", data={"_csrf": csrf(c, url), "fecha": o.fecha_compromiso.isoformat(),
                                                                 "volver": url})
    assert r.status_code == 302
    s.expire_all()
    t = pk.tasks_of(o)[0]
    assert t.asignados and t.asignado_por == U("lider.almacen").id and not pk.sin_asignar(o)


def test_desasigna_una_vez_solo_lo_automatico_sin_iniciar(app, s, U, new_order):
    set_param("picking_asignacion_automatica", True, U("sistemas"))  # como antes de V189
    o1 = new_order([("PT-905", 5)])
    o2 = new_order([("PT-905", 3)])
    o3 = new_order([("PT-905", 2)])
    t1, t2, t3 = pk.tasks_of(o1)[0], pk.tasks_of(o2)[0], pk.tasks_of(o3)[0]
    assert t1.asignados and t2.asignados and t3.asignados  # automáticas
    pk.assign(t2, U("lider.almacen"), [U("aux.almacen2").id])  # esta la asignó el líder
    pk.start(t3, U("aux.almacen2") if U("aux.almacen2").id in t3.asignados else U("lider.almacen"), "ini.jpg")
    s.query(AuditLog).filter_by(accion=pk.MARCA_DESASIGNAR).delete()
    s.commit()
    assert pk.desasignar_automaticas_una_vez() >= 1
    s.commit()
    assert t1.asignados == [] and t2.asignados and t3.asignados and t3.estado == "EN_PROCESO"
    assert pk.desasignar_automaticas_una_vez() == 0  # una sola vez
