"""V126 (04-dic-2026): respuestas a V125.
1. Lo importado (recepción registrada por Calidad como importación con su lote) no pasa a fumigación.
2. No se puede picar un lote que Calidad bloqueó para el cliente de la OV.
3. La alerta de lote bloqueado llega también a Almacén (líder, supervisor, coordinador), Jefe de Logística y de Operaciones.
4. «MUCHOS» se contrasta con las guías de SAP del día para saber qué OV del cliente salieron (trazabilidad).
Solo datos ficticios."""
from datetime import date, datetime, timedelta

import pytest
from openpyxl import Workbook

from app.services.core import BusinessError
from .test_v105 import _manana
from .test_v121 import _tareas


def test_importado_no_pasa_a_fumigacion(app, s, U):
    from app.models import Product, QualityRecord, StockLot
    from app.services import quality as q
    p = s.get(Product, "GR-901")
    p.tiempo_max_almacen_dias = 10
    hoy = date.today()
    nac = StockLot(product_code="GR-901", lote="NAC126", warehouse_code="ALM-001", cantidad=100, estado="DISPONIBLE",
                   fecha_admision=hoy - timedelta(days=5))
    imp = StockLot(product_code="GR-901", lote="IMP126", warehouse_code="ALM-001", cantidad=100, estado="DISPONIBLE",
                   fecha_admision=hoy - timedelta(days=5))
    s.add_all([nac, imp])
    s.flush()
    s.add(QualityRecord(formato="RECEPCION_IMPORTADO", codigo_formato="REG-CAL-005", fecha=hoy, product_code="GR-901",
                        lote="IMP126", datos={}, user_id=U("superv.calidad").id))
    s.flush()
    plan = {x["lot"].lote for x in q.fumigation_plan(30)}
    assert "NAC126" in plan and "IMP126" not in plan
    assert q.es_importado(imp) and not q.es_importado(nac)


def test_no_se_pica_lote_bloqueado_para_el_cliente(app, s, U, new_order):
    from app.models import Alert
    from app.services import picking as pk
    os_, ts = _tareas(s, U, new_order, n=1)
    t = ts[0]
    aux = next(u for u in pk.staff(t.warehouse_code) if u.role_code == "AUX_ALMACEN")
    pk.assign(t, U("lider.almacen"), [aux.id])
    r = next(r for l in t.order.lines for r in l.reservations if r.estado == "ACTIVA")
    cli = t.order.customer
    r.lot.restriccion_clientes = {"modo": "EXCEPTO", "clientes": [{"id": cli.id, "nombre": cli.nombre}]}
    s.flush()
    pk.start(t, aux, "foto_demo.jpg")  # se puede iniciar (para cambiar el lote), pero avisa
    s.flush()
    a = s.query(Alert).filter_by(type_code="PICKING_LOTE_BLOQUEADO").one()
    assert "restringió" in a.mensaje
    with pytest.raises(BusinessError, match="bloqueado por Calidad"):
        pk.record(t, aux, r.ov_line_id, 1, r.lot.lote)
    r.lot.restriccion_clientes = {"modo": "EXCEPTO", "clientes": [{"id": cli.id + 999, "nombre": "Otro"}]}
    s.flush()
    pk.record(t, aux, r.ov_line_id, 1, r.lot.lote)  # bloqueado para otro cliente: para este sí se pica


def test_destinatarios_de_lote_bloqueado(app, s, U):
    from app.models import AlertType
    from app.seed import sync_catalogs
    sync_catalogs()
    roles = set(s.get(AlertType, "PICKING_LOTE_BLOQUEADO").roles)
    assert {"JEFE_CALIDAD", "LIDER_ALMACEN", "SUPERV_ALMACEN", "COORD_ALMACEN", "JEFE_LOGISTICA", "JEFE_OPERACIONES"} <= roles


def test_muchos_se_traza_con_las_guias(app, s, U, new_order, tmp_path):
    from app.models import Route, SapMovement
    from app.services import rutas_excel as rx
    man = _manana()
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(["Fecha despacho", "OV", "Cliente (referencia)", "Peso kg (referencia)", "Placa", "Chofer"])
    ws.append([datetime(man.year, man.month, man.day), "MUCHOS", "CLIENTE FICTICIO XYZ", 50, "DEM-4T5", "Chofer 1"])
    p = tmp_path / "p.xlsx"
    wb.save(p)
    out = rx.procesar(U("coord.distribucion"), str(p), aplicar=True)
    s.commit()
    r = s.get(Route, out["rutas"][0]["id"])
    x = r.carga_libre[0]
    assert x["varias_cli"] == "CLIENTE FICTICIO XYZ" and "guías de SAP" in x["motivo"]
    r.fecha = date.today()  # el día del despacho
    for i, ov in enumerate(("9126001", "9126002", "9126001")):
        s.add(SapMovement(clave=f"GUIA:126{i}:0", tipo="GUIA", docentry=1260 + i, fecha=date.today(), ov_numero=ov,
                          cliente="CLIENTE FICTICIO XYZ S.A.C."))
    s.add(SapMovement(clave="GUIA:1269:0", tipo="GUIA", docentry=1269, fecha=date.today(), ov_numero="9126999",
                      cliente="OTRO CLIENTE DEMO"))
    s.commit()
    assert rx.trazar_varias_por_guias() == 1
    s.commit()
    r = s.get(Route, r.id)
    assert r.carga_libre[0]["ovs_guia"] == ["9126001", "9126002"]
    assert any("según guías de SAP" in c["campo"] for c in r.cambios)
    assert rx.trazar_varias_por_guias() == 0
    from .test_v64 import _cliente
    html = _cliente(app, "coord.distribucion").get(f"/distribucion/?fecha={date.today().isoformat()}").get_data(as_text=True)
    assert "OV según las guías de SAP" in html and "9126002" in html
