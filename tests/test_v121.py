"""V121 (04-dic-2026): Stock muestra lo fumigado (filtro, resumen y etiqueta por lote); la asignación de picking por
cliente con un panel de casillas; hoy también sale lo que quedó sin picar de días anteriores y el cliente se pinta según
esté picado o no; «MUCHOS» en la OV de la programación toma las OV del cliente para esa fecha. Solo datos ficticios."""
from datetime import date, datetime, timedelta

from openpyxl import Workbook
from sqlalchemy import select

from .test_v64 import _cliente


def test_stock_muestra_lo_fumigado(app, s, U):
    from app.models import StockLot
    from app.services.stock import product_stock_summary
    hoy = date.today()
    lot = StockLot(product_code="GR-901", lote="FUMV121", warehouse_code="ALM-001", cantidad=500, estado="PENDIENTE_REVISION",
                   fumigacion={"inicio": (hoy - timedelta(days=3)).isoformat(), "fin": hoy.isoformat()})
    s.add(lot)
    s.commit()
    assert product_stock_summary("GR-901")["FUMIGADO"] >= 500
    c = _cliente(app, "coord.almacen")
    html = c.get("/almacen/stock?q=FUMV121&estado=FUMIGADO").get_data(as_text=True)
    assert "FUMV121" in html and "Fumigado (fumigación terminada)" in html and f"Fumigado {hoy:%d/%m}" in html
    assert "falta la liberación de Calidad" in html  # por qué sale «pendiente de revisión»


def _tareas(s, U, new_order, n=1):
    from app.services import orders as osvc
    from app.services import picking as pk
    os_ = [new_order([("PT-905", 5)]) for _ in range(n)]
    ts = []
    for o in os_:
        osvc.validate_picking_plan(o, U("lider.almacen"))
        ts += pk.tasks_of(o) or pk.preschedule(o, U("lider.almacen"))
    s.commit()
    return os_, ts


def test_asignar_con_casillas_y_pendientes_de_dias_anteriores(app, s, U, new_order):
    os_, ts = _tareas(s, U, new_order, n=2)
    ts[0].fecha = date.today() - timedelta(days=1)  # ayer no se terminó de picar
    ts[1].fecha = date.today()
    s.commit()
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?fecha={date.today().isoformat()}").get_data(as_text=True)
    assert os_[0].numero in html and os_[1].numero in html  # lo de ayer sin picar también sale hoy
    assert 'class="pk-persona"' in html and 'type="checkbox" name="persona"' in html  # casillas, no una lista múltiple
    assert "Por picar" in html and "pk-pend" in html
    for t in ts:
        t.estado = "LISTO"
    s.commit()
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?fecha={date.today().isoformat()}").get_data(as_text=True)
    # V249 (regla del usuario: los mismos nombres del avance): la tarjeta dice «Cerrado completo · por validar»
    assert "pk-listo" in html and "Cerrado completo · por validar" in html and os_[0].numero not in html  # lo de ayer ya picado no se arrastra


def test_muchos_toma_las_ov_del_cliente_para_esa_fecha(app, s, U, new_order, tmp_path):
    from app.services import rutas_excel as rx
    from .test_v105 import _manana
    man = _manana()
    o1, o2 = new_order([("PT-901", 2)]), new_order([("PT-901", 3)])  # mismo cliente
    o1.fecha_compromiso = o2.fecha_compromiso = man
    s.commit()
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(["Fecha despacho", "OV", "Cliente (referencia)", "Peso kg (referencia)", "Placa", "Chofer"])
    ws.append([datetime(man.year, man.month, man.day), "MUCHOS", o1.customer.nombre, 50, "DEM-4T5", "Chofer 1"])
    p = tmp_path / "p.xlsx"
    wb.save(p)
    r = rx.procesar(U("coord.distribucion"), str(p), aplicar=False)["rutas"][0]
    assert {o1.numero, o2.numero} <= set(r["ov"]) and any("MUCHOS" in a for a in r["avisos"])
