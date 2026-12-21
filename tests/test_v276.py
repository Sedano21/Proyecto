"""V276: movimientos: reabrir uno cerrado por error y editar sus datos (con motivo e historial); solo lo de hoy."""
from datetime import datetime, timedelta

import pytest

from app.services.core import BusinessError

from .test_web import csrf, login


def _completado(s, U):
    from app.services import supply
    jp, mc = U("jefe.produccion"), U("montacarguista")
    m = supply.request_move(jp, "Línea R2", "Despacho", carga={"tipo": "MERMA", "kg": "8"}, asignado_id=mc.id)
    supply.start_move(mc, m, "i.jpg")
    supply.finish_move(mc, m, "f.jpg")
    s.commit()
    return m


def test_reabrir_y_editar(s, U):
    from app.services import movimientos_resumen as mr
    m = _completado(s, U)
    with pytest.raises(BusinessError, match="Reabren"):
        mr.reabrir(U("aux.almacen2"), m, "prueba")
    with pytest.raises(BusinessError, match="por qué"):
        mr.reabrir(U("jefe.produccion"), m, "")
    mr.reabrir(U("jefe.produccion"), m, "se cerró en una prueba antes de entregar")
    assert m.estado == "EN_CURSO" and m.fin_ts is None and not m.foto_fin
    h = [x for x in m.historial if x["tipo"] == "REABIERTO"][0]
    assert h["foto_fin_anterior"] == "f.jpg" and h["motivo"].startswith("se cerró")
    mr.editar(U("jefe.produccion"), m, {"destino": "Zona de despacho 2", "prioridad": "alta"}, "cambió el punto")
    assert m.destino == "Zona de despacho 2" and m.prioridad == "ALTA"
    with pytest.raises(BusinessError, match="No cambió"):
        mr.editar(U("jefe.produccion"), m, {"destino": "Zona de despacho 2"}, "nada")
    # quien lo hacía lo vuelve a terminar con su foto
    from app.services import supply
    supply.finish_move(U("montacarguista"), m, "f2.jpg")
    assert m.estado == "COMPLETADA" and m.foto_fin == "f2.jpg"


def test_pantalla_reabrir_y_fecha_del_pedido(app, s, U):
    m = _completado(s, U)
    c = app.test_client(); login(c, "jefe.produccion")
    h = c.get("/suministro/movimientos").get_data(as_text=True)
    assert "Editar o reabrir" in h
    r = c.post("/suministro/movimientos", data={"_csrf": csrf(c, "/suministro/movimientos"), "accion": "reabrir",
                                                "move_id": m.id, "motivo": "prueba cerrada antes de tiempo"})
    assert r.status_code == 302
    s.expire_all()
    assert s.get(type(m), m.id).estado == "EN_CURSO"
    c2 = app.test_client(); login(c2, "montacarguista")
    h2 = c2.get("/suministro/movimientos").get_data(as_text=True)
    assert "📅 Pedido" in h2 and "Editar o reabrir" not in h2


def test_reabierto_hoy_sale_aunque_se_pidio_antes(s, U):
    from datetime import date
    from app.services import movimientos_resumen as mr
    m = _completado(s, U)
    m.ts = datetime.now() - timedelta(days=2)
    s.flush()
    assert m not in mr.del_dia(U("montacarguista"), date.today())["lista"]
    mr.reabrir(U("jefe.produccion"), m, "se cerró en una prueba")
    s.flush()
    assert m in mr.del_dia(U("montacarguista"), date.today())["lista"]
