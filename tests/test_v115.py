"""V115 (03-dic-2026): observaciones de Almacén y Calidad.
- Fumigación: el resultado del registro era automático (V115); desde V261 lo elige quien registra (Conforme / No conforme).
- Picking: asignar todas las OV de un cliente desde la lista (sin entrar a cada una) y adelantar el picking de otro día.
- El auxiliar ve en «Mis tareas» el picking que le asignaron (y solo su picking en la pantalla de picking).
Solo datos ficticios."""
from datetime import date, timedelta

from sqlalchemy import select

from .test_v64 import _cliente


def test_fumigacion_resultado_lo_elige_quien_registra(app, s, U):
    """V261 (regla cambiada por el usuario: «debe salir al final para que seleccione, conforme o no conforme»; antes,
    V115, era automático)."""
    import pytest
    from app.services import quality as q
    from app.services.core import BusinessError
    html = _cliente(app, "superv.calidad").get("/calidad/registro/nuevo/FUMIGACION").get_data(as_text=True)
    assert 'name="resultado" value="CONFORME" required' in html and 'value="NO_CONFORME"' in html
    lot = next(iter(s.execute(select(__import__("app.models", fromlist=["x"]).StockLot)).scalars()))
    c = _cliente(app, "superv.calidad")
    from .test_web import csrf
    url = "/calidad/registro/nuevo/FUMIGACION"
    rv = c.post(url, data={"_csrf": csrf(c, url), "inicio_fecha": date.today().isoformat(), "lot_id": lot.id},
                follow_redirects=True)
    assert "Elija el resultado al final: Conforme o No conforme" in rv.get_data(as_text=True)
    with pytest.raises(BusinessError):
        q.register(U("superv.calidad"), "FUMIGACION", {"inicio_fecha": date.today().isoformat(), "lineas": []},
                   lot_id=lot.id, resultado="DESAPROBADO")
    rec = q.register(U("superv.calidad"), "FUMIGACION", {"inicio_fecha": date.today().isoformat(), "lineas": []},
                     lot_id=lot.id, resultado="NO_CONFORME")
    assert rec.resultado == "NO_CONFORME" and "_evaluacion_automatica" in rec.datos


def _tareas(s, U, new_order, n=2):
    from app.services import orders as osvc
    from app.services import picking as pk
    os_ = [new_order([("PT-905", 5)]) for _ in range(n)]
    ts = []
    for o in os_:
        osvc.validate_picking_plan(o, U("lider.almacen"))
        ts += pk.tasks_of(o) or pk.preschedule(o, U("lider.almacen"))
    s.commit()
    return os_, ts


def test_asignar_todas_las_ov_del_cliente_desde_la_lista(app, s, U, new_order):
    from app.services import picking as pk
    os_, ts = _tareas(s, U, new_order)
    assert ts and len({t.order.customer_id for t in ts}) == 1
    t0 = ts[0]
    aux = next(u for u in pk.staff(t0.warehouse_code) if u.role_code == "AUX_ALMACEN")
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/picking?fecha={t0.fecha.isoformat()}").get_data(as_text=True)
    assert "Asignar las" in html and "Ver consolidado" in html
    fecha = os_[0].fecha_compromiso.isoformat()
    r = c.post(f"/almacen/picking/cliente/{t0.order.customer_id}/{fecha}/{t0.warehouse_code}",
               data={"accion": "asignar", "persona": [aux.id], "volver": "/almacen/picking"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/almacen/picking")
    s.expire_all()
    assert all(aux.id in (t.asignados or []) for t in ts if t.warehouse_code == t0.warehouse_code)


def test_el_auxiliar_ve_su_picking_en_mis_tareas(app, s, U, new_order):
    from app.services import alerts
    from app.services import picking as pk
    os_, ts = _tareas(s, U, new_order, n=1)
    t = ts[0]
    aux = next(u for u in pk.staff(t.warehouse_code) if u.role_code in ("AUX_ALMACEN", "AUX_DESPACHO"))
    pk.assign(t, U("lider.almacen"), [aux.id])
    s.commit()
    mias = alerts.my_tasks(aux)
    assert any(a.type_code == "PICKING_ASIGNADO" and os_[0].numero in a.titulo for a in mias)
    html = _cliente(app, aux.username).get("/").get_data(as_text=True)
    # V237: el título lleva el cliente y su conjunto de OV («Picking asignado: CLIENTE · OV n…»)
    assert "Picking asignado: " in html and f"OV {os_[0].numero}" in html
    # solo su picking en la pantalla de picking (no el de sus compañeros)
    otro = next(u for u in pk.staff(t.warehouse_code) if u.id != aux.id and u.role_code in ("AUX_ALMACEN", "AUX_DESPACHO"))
    vista = pk.schedule(otro, t.fecha, t.fecha, solo_mios=True)
    assert t not in vista
    # al reasignarlo a otra persona, la tarea anterior se cierra
    pk.assign(t, U("lider.almacen"), [otro.id])
    s.commit()
    assert not any(a.type_code == "PICKING_ASIGNADO" and os_[0].numero in a.titulo for a in alerts.my_tasks(aux))
    assert any(a.type_code == "PICKING_ASIGNADO" for a in alerts.my_tasks(otro))


def test_adelantar_picking_de_otro_dia(app, s, U, new_order):
    from app.services import picking as pk
    os_, ts = _tareas(s, U, new_order, n=1)
    t = ts[0]
    t.fecha = date.today() + timedelta(days=1)
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/picking?fecha={date.today().isoformat()}&adelantar_de={t.fecha.isoformat()}").get_data(as_text=True)
    assert "Adelantar picking de otro día" in html and os_[0].numero in html
    r = c.post("/almacen/picking/adelantar", data={"tid": [t.id], "fecha": date.today().isoformat()})
    assert r.status_code == 302
    s.expire_all()
    assert s.get(type(t), t.id).fecha == date.today()
    import pytest
    from app.services.core import BusinessError
    with pytest.raises(BusinessError):
        pk.adelantar(U("vendedor1"), [t])  # solo quien asigna el picking


def test_calidad_acepta_guion_cuando_no_aplica(app, s, U):
    """«La normativa pide colocar guion cuando no aplica, pero no lo permite»."""
    import pytest
    from app.services import quality as q
    from app.services.core import BusinessError
    formato = next(f for f, d in q.FORMATOS.items() if f not in q.FORMATOS_RETIRADOS
                   and sum(1 for _, _, t in d[2] if t == "number") >= 2)
    nums = [(k, lbl) for k, lbl, t in q.FORMATOS[formato][2] if t == "number"]
    datos = q.parse_form(formato, {nums[0][0]: "-", nums[1][0]: "12,5"})
    assert datos[nums[0][0]] is None and datos["_no_aplica"] == [nums[0][0]] and datos[nums[1][0]] == 12.5
    with pytest.raises(BusinessError, match="o «-» si no aplica"):
        q.parse_form(formato, {nums[0][0]: "abc"})
    html = _cliente(app, "superv.calidad").get(f"/calidad/registro/nuevo/{formato}").get_data(as_text=True)
    assert 'title="Número, o «-» si no aplica"' in html and f'name="{nums[0][0]}" value="" placeholder="número o -"' in html
