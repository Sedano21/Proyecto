"""V125 (04-dic-2026): Calidad no recibe la programación de distribución; ve todos los pickings (solo consulta) y recibe
una alerta si se pica un lote bloqueado (no Disponible o restringido para el cliente). Solo datos ficticios."""
from .test_v64 import _cliente
from .test_v121 import _tareas


def test_programacion_de_distribucion_no_llega_a_calidad(app, s, U):
    from app.models import Alert, AlertType
    from app.services import alerts
    from app.seed import sync_catalogs
    from app.services.alertas_vigencia import quitar_destinatarios_retirados
    sync_catalogs()  # como al desplegar: aplica el cambio de destinatarios una sola vez
    t = s.get(AlertType, "DIST_PROGRAMACION")
    assert not {"JEFE_CALIDAD", "SUPERV_CALIDAD"} & set(t.roles)
    a = alerts.emit("DIST_PROGRAMACION", "Programación demo", "demo")
    s.flush()
    assert not {"JEFE_CALIDAD", "SUPERV_CALIDAD"} & set(a.roles)
    a.roles = list(a.roles) + ["JEFE_CALIDAD"]  # una alerta enviada antes del cambio
    s.flush()
    assert quitar_destinatarios_retirados() == 1 and "JEFE_CALIDAD" not in s.get(Alert, a.id).roles


def test_calidad_ve_los_pickings_solo_consulta(app, s, U, new_order):
    os_, ts = _tareas(s, U, new_order, n=1)
    c = _cliente(app, "superv.calidad")
    html = c.get(f"/almacen/picking?vista=semana&fecha={ts[0].fecha.isoformat()}").get_data(as_text=True)
    assert os_[0].numero in html and 'data-open="asig-' not in html  # ve el picking, no asigna
    assert "Pickings (consulta)" in html
    assert c.get(f"/almacen/picking/{ts[0].id}").status_code == 200
    assert c.post(f"/almacen/picking/{ts[0].id}", data={"accion": "iniciar"}).status_code in (400, 403)


def test_alerta_si_se_pica_un_lote_bloqueado(app, s, U, new_order):
    from app.models import Alert
    from app.services import picking as pk
    os_, ts = _tareas(s, U, new_order, n=1)
    t = ts[0]
    aux = next(u for u in pk.staff(t.warehouse_code) if u.role_code == "AUX_ALMACEN")
    pk.assign(t, U("lider.almacen"), [aux.id])
    r = next(r for l in t.order.lines for r in l.reservations if r.estado == "ACTIVA")
    r.lot.estado = "OBSERVADO"  # Calidad lo observó después de reservarlo
    s.flush()
    pk.start(t, aux, "foto_demo.jpg")
    s.flush()
    al = s.query(Alert).filter_by(type_code="PICKING_LOTE_BLOQUEADO").all()
    assert len(al) == 1 and r.lot.lote in al[0].titulo and "JEFE_CALIDAD" in al[0].roles
    pk.record(t, aux, r.ov_line_id, 1, r.lot.lote)
    s.flush()
    assert s.query(Alert).filter_by(type_code="PICKING_LOTE_BLOQUEADO").count() == 1  # una vez por picking y lote


def test_sin_alerta_con_lote_disponible(app, s, U, new_order):
    from app.models import Alert
    from app.services import picking as pk
    os_, ts = _tareas(s, U, new_order, n=1)
    t = ts[0]
    aux = next(u for u in pk.staff(t.warehouse_code) if u.role_code == "AUX_ALMACEN")
    pk.assign(t, U("lider.almacen"), [aux.id])
    pk.start(t, aux, "foto_demo.jpg")
    s.flush()
    assert s.query(Alert).filter_by(type_code="PICKING_LOTE_BLOQUEADO").count() == 0
