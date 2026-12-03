"""V117 (03-dic-2026): el caso de AWT-415 de la programación real. El 1er viaje lleva saldos de OV ya despachadas y el
2do, OV por despachar y más saldos. Deben quedar dos rutas (1er viaje: sale de la central, entrega y vuelve; 2do viaje:
carga de nuevo y sale) y, dentro de cada una, el orden de las filas del Excel. Solo datos ficticios."""
from .test_v105 import _manana
from .test_v114 import _archivo
from .test_v64 import _cliente


def test_dos_viajes_con_saldos_y_ov_en_el_orden_del_excel(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    from app.services.ruta_puntos import puntos
    man = _manana()
    s1, s2 = new_order([("PT-901", 2)]), new_order([("PT-901", 2)])      # saldos (ya despachadas)
    a, b, s3 = new_order([("PT-901", 3)]), new_order([("PT-901", 1)]), new_order([("PT-901", 1)])
    for o in (s1, s2, a, b, s3):
        o.fecha_compromiso = man
    for o in (s1, s2, s3):
        o.estado = "DESPACHADA"
    s.commit()
    p = _archivo(tmp_path / "prog.xlsx", man, [
        (s1.numero, s1.customer.nombre, 100, "1ER VIAJE", ""),
        (s1.numero, s1.customer.nombre, 40, "1ER VIAJE", ""),
        (s2.numero, s2.customer.nombre, 40, "1ER VIAJE", ""),
        ("", "", None, "", ""),
        (s3.numero, s3.customer.nombre, 3, "2DO VIAJE", ""),             # saldo antes que las OV por despachar
        (a.numero, a.customer.nombre, 120, "2DO VIAJE", ""),
        (b.numero, b.customer.nombre, 12, "2DO VIAJE", ""),
    ])
    res = rx.procesar(U("coord.distribucion"), p, fecha_defecto=man, aplicar=True)
    s.commit()
    assert not res["errores"] and res["ok"] == 2 and res["con_error"] == 0, res
    r1, r2 = sorted((s.get(Route, i) for i in res["creadas"]), key=lambda r: r.viaje)
    assert (r1.viaje, r2.viaje) == (1, 2) and r1.vehicle_id == r2.vehicle_id
    p1 = [x["cliente"] for x in puntos(r1)]
    assert len(p1) == 2 and all("saldo pendiente" in x for x in p1)          # 1er viaje: solo los saldos
    p2 = puntos(r2)
    assert [x["ov"] or x["cliente"].split(" ")[1] for x in p2] == [s3.numero, a.numero, b.numero]  # orden del Excel
    html = _cliente(app, "coord.distribucion").get(f"/distribucion/recorridos?fecha={man.isoformat()}").get_data(as_text=True)
    assert "2 vuelta(s)" in html and "1ER VIAJE" in html and "2DO VIAJE" in html and "carga el siguiente viaje" in html
    # volver a subir el mismo archivo reemplaza las rutas anteriores (no duplica)
    res2 = rx.procesar(U("coord.distribucion"), p, fecha_defecto=man, aplicar=True)
    s.commit()
    assert s.get(Route, r1.id).estado == "ANULADA" and s.get(Route, r2.id).estado == "ANULADA" and res2["ok"] == 2
