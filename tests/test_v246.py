"""V246 (18-dic-2026): informe de lo que se hizo en el picking durante el día, en PDF y Excel. Datos ficticios."""
import io
from datetime import date

import openpyxl

from app.services import picking as pk
from app.services import picking_informe as pi

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_informe_del_dia(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    pk.finish(t, U("aux.almacen2"), "fin.jpg", "falta el resto", declarado="INCOMPLETO")
    s.commit()
    d = pi.informe(date.today())
    r = d["resumen"]
    assert r["registros"] == 1 and r["unidades"] == 6 and r["auxiliares"] == 1
    fila = next(x for x in d["ovs"] if x["ov"] == o.numero)
    assert fila["estado"] == "Cerrado incompleto · por validar" and fila["inicio"] and fila["cierre"]
    assert d["detalle"][0]["lote"] == res.lot.lote and d["por_aux"][0]["unidades"] == 6
    assert pi.informe(date.today(), "NO-EXISTE")["resumen"]["ovs"] == 0


def test_descarga_pdf_y_excel(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 3, res.lot.lote)
    s.commit()
    c = _cliente(app, "lider.almacen")
    hoy = date.today().isoformat()
    html = c.get(f"/almacen/picking?fecha={hoy}").get_data(as_text=True)
    assert "Informe del día" in html
    r = c.get(f"/almacen/picking/informe-dia?fecha={hoy}")
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
    r = c.get(f"/almacen/picking/informe-dia?fecha={hoy}&formato=xlsx")
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    assert wb.sheetnames[0] == "Resumen" and "Detalle de lo picado" in wb.sheetnames
    assert any(o.numero in [str(v) for v in row] for row in wb["Por cliente y OV"].iter_rows(values_only=True))
    # el auxiliar no lo descarga
    assert _cliente(app, "aux.almacen2").get(f"/almacen/picking/informe-dia?fecha={hoy}").status_code in (302, 403)
