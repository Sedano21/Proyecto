"""V238 (18-dic-2026): Consolidado del picking: el estado del pedido sobre el botón, el nombre de quien picó aunque ya
terminó, y ya no sale «sin asignar» cuando el pedido está picado y validado; la Programación de picking de los
supervisores no cae (error 500 «validaciones»). Datos ficticios."""
from app.services import picking as pk

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_estado_del_pedido_y_validado_incompleto_no_es_sin_asignar(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    assert pk.estado_pedido([o]) == "PICANDO"
    pk.record(t, U("aux.almacen2"), line.id, 4, res.lot.lote)
    t.estado = "LISTO"
    t.validacion_final = {"estado": "POR_VALIDAR"}
    s.commit()
    assert pk.estado_pedido([o]) == "POR_VALIDAR"
    t.validacion_final = {"estado": "VALIDADO", "incompleto": True}
    s.commit()
    assert pk.faltante_decidido(o) and not pk.sin_asignar(o)
    assert pk.estado_pedido([o]) == "VALIDADO_INCOMPLETO"
    t.validacion_final = {"estado": "OBSERVADO"}
    s.commit()
    assert pk.estado_pedido([o]) == "DEVUELTO"


def test_consolidado_muestra_estado_y_quien_pico(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 10, res.lot.lote)
    t.estado = "LISTO"
    t.validacion_final = {"estado": "VALIDADO"}
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/consolidado?fecha={o.fecha_compromiso.isoformat()}").get_data(as_text=True)
    assert "Ya picado y validado" in html and "lo picó" in html and U("aux.almacen2").nombre in html
    assert "· sin asignar" not in html


def test_programacion_de_supervisores_sin_error(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    for u in ("superv.almacen", "superv.almacen.mp", "lider.almacen"):
        r = _cliente(app, u).get(f"/almacen/picking?fecha={t.fecha.isoformat()}")
        assert r.status_code == 200, u


def test_alertas_antiguas_se_ven_con_el_cliente(app, s, U, new_order):
    """V239: las alertas creadas antes de V237 (título «OV n…» guardado) se muestran con el cliente y sus OV; el dato
    guardado no se toca."""
    from app.models import Alert
    from app.services import alerts
    o = new_order([("PT-905", 2)])
    a = alerts.emit("OV_FECHA_CAMBIADA_SAP", "x", "", "SalesOrder", o.id)
    a.titulo = f"OV {o.numero}: despacho cambiado en SAP al 22/12/2026"  # como quedaron las antiguas
    s.commit()
    with app.test_request_context():
        assert app.jinja_env.filters["titulo_alerta"](a) == f"{o.customer.nombre} · OV {o.numero}: despacho cambiado en SAP al 22/12/2026"
    html = _cliente(app, "coord.distribucion").get(f"/alertas/{a.id}").get_data(as_text=True)
    assert f"{o.customer.nombre} · OV {o.numero}: despacho cambiado" in html
    assert s.get(Alert, a.id).titulo.startswith(f"OV {o.numero}")
