"""V302: Pre-guías con filtro por fecha de despacho y quién picó y validó el picking."""


def test_preguias_filtro_y_registro(app, s, U, cust):
    from datetime import timedelta
    from app.services import guides
    from .test_v18 import _preguia
    from .test_web import login
    r, o = _preguia(s, U, cust)
    s.commit()
    from app.models import PickingTask
    s.add(PickingTask(order_id=o.id, warehouse_code="ALM-001", fecha=o.fecha_compromiso, estado="LISTO",
                      asignados=[U("aux.almacen2").id],
                      validacion_final={"estado": "VALIDADO", "validado_por": "Líder Ficticio",
                                        "validado_ts": "2026-12-22T09:15:00"}))
    s.commit()
    reg = guides.registro_picking(o)
    assert reg[0]["ok"] and reg[0]["validado_por"] == "Líder Ficticio" and reg[0]["picaron"]
    c = app.test_client(); login(c, "asist.distribucion")
    h = c.get("/distribucion/preguias").get_data(as_text=True)
    assert 'name="despacho"' in h and "Picking:" in h and o.numero in h and "validado por <b>Líder Ficticio" in h
    h = c.get(f"/distribucion/preguias?despacho={o.fecha_compromiso.isoformat()}").get_data(as_text=True)
    assert o.numero in h and "por validar" in h
    otro = (o.fecha_compromiso + timedelta(days=40)).isoformat()
    h = c.get(f"/distribucion/preguias?despacho={otro}").get_data(as_text=True)
    assert f">{o.numero}<" not in h
