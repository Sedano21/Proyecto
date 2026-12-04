"""V131 (04-dic-2026): semáforo por stock (tiempo en almacén o grado de rotación) con los límites de Gerencia: verde hasta
3 meses en almacén, amarillo de 3 meses y 1 día a 6 meses, rojo vencidos o más de 6 meses (meses de calendario).
Solo datos ficticios."""
from datetime import date, timedelta

from app.models import StockLot
from app.services.semaforo_lotes import nivel_stock, sumar_meses


def _lot(ingreso, venc=None):
    return StockLot(product_code="GR-901", lote="X", warehouse_code="EXT-001", cantidad=1, fecha_admision=ingreso, fecha_venc=venc)


def test_limites_de_gerencia():
    hoy = date(2026, 12, 4)
    um = (3, 6)
    assert nivel_stock(_lot(date(2026, 9, 4)), hoy, um) == "VERDE"   # justo 3 meses
    assert nivel_stock(_lot(date(2026, 9, 3)), hoy, um) == "AMBAR"   # 3 meses y 1 día
    assert nivel_stock(_lot(date(2026, 6, 4)), hoy, um) == "AMBAR"   # justo 6 meses
    assert nivel_stock(_lot(date(2026, 6, 3)), hoy, um) == "ROJO"    # más de 6 meses
    assert nivel_stock(_lot(date(2026, 11, 1), hoy - timedelta(days=1)), hoy, um) == "ROJO"  # vencido
    assert nivel_stock(_lot(None), hoy, um) == "SIN_DATO"
    assert sumar_meses(date(2026, 11, 30), 3) == date(2027, 2, 28)


def test_excel_con_el_formato_de_gerencia(app, s, U):
    import io
    from openpyxl import load_workbook
    from .test_v64 import _cliente
    from .test_v130 import _lotes
    from app.services import semaforo_lotes as sl
    _lotes(s)
    sl.guardar_capacidad(U("jefe.logistica"), "EXT-001", 4, "ALQUILADO", "Contrato demo")
    s.commit()
    for vista in ("stock", "capacidad"):
        r = _cliente(app, "jefe.logistica").get(f"/almacen/semaforo?vista={vista}&formato=xlsx")
        assert r.status_code == 200
        wb = load_workbook(io.BytesIO(r.data))
        assert wb.sheetnames == ["SEMAFORO DE PRODUCTOS", "CAPACIDAD X ALMACEN"]
        ws = wb["SEMAFORO DE PRODUCTOS"]
        assert ws["A1"].value.startswith("SEMÁFORO DE PRODUCTOS - ALMACENES EXTERNOS") and ws["A3"].value == "LEYENDA SEMÁFORO"
        assert [ws.cell(row=6, column=j).value for j in range(1, 15)] == [
            "Número de Artículo", "Descripción del Artículo", "LOTE", "Almacén", "Cantidad Kilos", "ESTADO",
            "Fecha de vencimiento", "Fecha de Produccion", "Fecha de Ingreso al almacen", "Fecha Actual",
            "Tiempo en Almacen", "Meses", "Alerta Semaforo", "INFO DETALLADA"]
        assert ws["J4"].value >= 4 and "Tabla1" in ws.tables
        lotes = {ws.cell(row=i, column=3).value: ws.cell(row=i, column=13).value for i in range(7, ws.max_row + 1)}
        assert lotes["SEM-V"] == "NORMAL" and lotes["SEM-A"] == "ALERTA" and lotes["SEM-R"] == "CRÍTICO"
        wc = wb["CAPACIDAD X ALMACEN"]
        assert wc["A4"].value == "STATUS" and wc["O1"].value == "📊 ANÁLISIS DISTRIBUCIÓN"
        fila = next(i for i in range(5, 20) if wc.cell(row=i, column=2).value == "EXT-001")
        assert wc.cell(row=fila, column=1).value == "ALQUILADO" and wc.cell(row=fila, column=8).value == "🟠 CRÍTICO"
        assert len(wc._charts) == 1
    html = _cliente(app, "jefe.logistica").get("/almacen/semaforo?vista=capacidad").get_data(as_text=True)
    assert "Distribución de stock por almacén" in html and "Excel (formato Gerencia)" in html
