"""V137 (05-dic-2026):
- Movimientos: en «Pallet de PT» primero PT y luego MQ; «Materia prima» solo MP y «Granel» solo GR (por el código);
  los selectores pequeños sin buscador; «Asignar a» en casillas (sin scroll interno).
- Programación de picking, Preparación y Consolidado del picking: columna con el comentario de la OV (de SAP).
Solo datos ficticios."""
import re

from .test_v64 import _cliente
from .test_v121 import _tareas


def test_formulario_de_movimientos(app, s):
    html = _cliente(app, "lider.almacen").get("/suministro/movimientos").get_data(as_text=True)
    def codigos(dl):
        return re.findall(r'value="([A-Z0-9]{2})-', html.split(f'<datalist id="{dl}">')[1].split("</datalist>")[0])
    pt = codigos("dl-pt")
    assert pt and set(pt) <= {"PT", "MQ"} and pt == sorted(pt, key=lambda c: c != "PT")  # PT primero
    assert set(codigos("dl-mp")) <= {"MP"} and set(codigos("dl-gr")) <= {"GR"}
    assert re.search(r'<select name="origen_zona" required data-no-search>', html)
    assert '<input type="checkbox" name="equipo"' in html and 'name="equipo" multiple' not in html


def test_comentario_de_la_ov_en_picking(app, s, U, new_order):
    os_, ts = _tareas(s, U, new_order, n=2)
    os_[0].comentarios = "CAMPAMENTO DEMO NORTE · picado por partes"
    s.commit()
    c = _cliente(app, "lider.almacen")
    prog = c.get(f"/almacen/picking?vista=semana&fecha={ts[0].fecha.isoformat()}").get_data(as_text=True)
    assert "Comentario de la OV" in prog and "CAMPAMENTO DEMO NORTE" in prog
    prep = c.get("/ov/preparacion").get_data(as_text=True)
    assert "CAMPAMENTO DEMO NORTE" in prep
    cons = c.get(f"/almacen/consolidado?fecha={os_[0].fecha_compromiso.isoformat()}").get_data(as_text=True)
    assert "Comentario de la OV" in cons and f"<b>{os_[0].numero}:</b> CAMPAMENTO DEMO NORTE" in cons
    from app.services import almacen_v66 as a66
    d = a66.consolidado(os_[0].fecha_compromiso, os_[0].fecha_compromiso)
    cols, filas = a66.tabla_pdf(d)
    assert cols[-1] == "Comentario de la OV" and any("CAMPAMENTO DEMO NORTE" in f[-1] for f in filas)


def test_comentario_de_sap_se_actualiza_en_ov_existente(app, s, U, tmp_path):
    """La carga de OV desde SAP actualiza el comentario de una OV que ya existe en el módulo."""
    import os
    from datetime import date
    from openpyxl import load_workbook
    from app.demo_data import write_ovs
    from app.models import SalesOrder
    from app.services import uploads as up
    p = os.path.join(tmp_path, "ovs.xlsx")
    write_ovs(p, date.today())
    up.confirm(up.create_batch(U("coord.ventas"), "OV", p, "ovs.xlsx"), U("coord.ventas"))
    s.commit()
    wb = load_workbook(p)
    ws = wb["OVS"]
    cab = [c.value for c in ws[1]]
    col_n, col_c = cab.index("Número de documento") + 1, cab.index("Comentarios") + 1
    for r in range(2, ws.max_row + 1):
        if str(ws.cell(r, col_n).value) == "SAP-9001":
            ws.cell(r, col_c).value = "CAMPAMENTO DEMO SUR"
    wb.save(p)
    up.confirm(up.create_batch(U("coord.ventas"), "OV", p, "ovs2.xlsx"), U("coord.ventas"))
    s.commit()
    assert s.query(SalesOrder).filter_by(numero="SAP-9001").one().comentarios == "CAMPAMENTO DEMO SUR"
