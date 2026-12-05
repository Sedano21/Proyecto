"""V124 (04-dic-2026): observaciones de Almacén, Calidad y Producción.
- Programación de picking: «Asignar» abre una ventana (no se despliega dentro de la tarjeta); cada cliente muestra el
  listado del consolidado (producto × OV, con cuánto de cada OV), igual en «Preparación por prioridad»; el consolidado
  indica la cantidad de cada OV; hoy no arrastra lo sin picar de hace semanas (queda aparte, plegado).
- Calidad: «Lotes pendientes de revisión / liberación» solo muestra lo observado, en fumigación o fumigado por liberar.
- RAUMAK 1 y 2 no botan merma: no se abren ni quedan alertas de merma. Solo datos ficticios."""
from datetime import date, timedelta

from .test_v64 import _cliente
from .test_v121 import _tareas


def test_asignar_en_ventana_y_listado_consolidado(app, s, U, new_order):
    os_, ts = _tareas(s, U, new_order, n=2)
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?vista=semana&fecha={ts[0].fecha.isoformat()}").get_data(as_text=True)
    assert '<dialog class="modal" id="asig-' in html and 'data-open="asig-' in html and 'class="pk-asig"' not in html
    assert "v128-tabla" in html and "OV (cantidad de cada una)" in html  # V128: una sola tabla (OV arriba, productos)
    assert f"<b>{os_[0].numero}</b> · 5.00" in html and f"<b>{os_[1].numero}</b> · 5.00" in html  # 10 en total, 5 de cada OV
    assert "Productos a preparar" in html
    prep = _cliente(app, "lider.almacen").get("/ov/preparacion").get_data(as_text=True)
    assert "v128-tabla" in prep and os_[0].numero in prep


def test_consolidado_indica_cuanto_de_cada_ov(app, s, U, new_order):
    from app.services import almacen_v66 as a66
    os_, _ = _tareas(s, U, new_order, n=2)
    d = a66.consolidado(os_[0].fecha_compromiso, os_[0].fecha_compromiso)
    p = next(p for g in d["grupos"] for p in g["productos"].values() if p["codigo"] == "PT-905")
    assert p["por_ov"] == {os_[0].numero: 5, os_[1].numero: 5}
    cols, filas = a66.tabla_pdf(d)
    assert any(f"{os_[0].numero} (5.00)" in x for f in filas for x in f)


def test_no_arrastra_lo_de_hace_semanas(app, s, U, new_order):
    os_, ts = _tareas(s, U, new_order, n=2)
    hoy = date.today()
    os_[0].fecha_compromiso = ts[0].fecha = hoy - timedelta(days=9)  # p. ej. un despacho del mes pasado sin picar
    from app.views.almacen import _habil_atras
    with app.test_request_context():
        ant = _habil_atras(hoy, 1)
    os_[1].fecha_compromiso = ts[1].fecha = ant  # el día hábil anterior no se terminó: sí sale hoy (V128: 1 día)
    s.commit()
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?fecha={hoy.isoformat()}").get_data(as_text=True)
    principal, _, antiguos = html.partition('id="antiguos"')
    assert os_[1].numero in principal and os_[0].numero not in principal
    assert os_[0].numero in antiguos and "Sin picar de días anteriores" in html


def test_calidad_solo_observado_o_fumigacion(app, s, U):
    from app.models import StockLot
    hoy = date.today()
    s.add_all([StockLot(product_code="GR-901", lote="CARGASAP124", warehouse_code="ALM-001", cantidad=10, estado="PENDIENTE_REVISION"),
               StockLot(product_code="GR-901", lote="OBS124", warehouse_code="ALM-001", cantidad=10, estado="OBSERVADO"),
               StockLot(product_code="GR-901", lote="FUM124", warehouse_code="ALM-001", cantidad=10, estado="EN_FUMIGACION"),
               StockLot(product_code="GR-901", lote="LIB124", warehouse_code="ALM-001", cantidad=10, estado="PENDIENTE_REVISION",
                        fumigacion={"inicio": (hoy - timedelta(days=3)).isoformat(), "fin": hoy.isoformat()})])
    s.commit()
    html = _cliente(app, "jefe.calidad").get("/calidad/").get_data(as_text=True)
    sec = html.split("Lotes pendientes de revisión / liberación")[1].split("Planeamiento de fumigación")[0]
    assert "OBS124" in sec and "FUM124" in sec and "LIB124" in sec and "CARGASAP124" not in sec


def test_raumak_sin_alertas_de_merma(app, s, U):
    from app.models import Alert, ProductionReport
    from app.services import alerts
    from app.services.alertas_vigencia import cerrar_merma_lineas_sin_merma
    from app.services.quality_v13 import open_merma_validation
    r = ProductionReport(linea="R1", tipo="ENVASADO", fecha=date.today(), product_code="PT-901", peso_entrada_kg=100,
                         desmedro_pct=9.0, user_id=U("asist.produccion").id)
    s.add(r)
    s.flush()
    assert open_merma_validation(r) is None
    alerts.emit("MERMA_FUERA_PARAMETRO", "Desmedro 9.0% en R2 (OF 123)", "demo", "ProductionRequest", "")
    alerts.emit("MERMA_FUERA_PARAMETRO", "Desmedro 9.0% en R3 (OF 124)", "demo", "ProductionRequest", "")
    s.flush()
    assert cerrar_merma_lineas_sin_merma() == 1
    abiertas = [a.titulo for a in s.query(Alert).filter_by(type_code="MERMA_FUERA_PARAMETRO") if a.estado not in alerts.CERRADOS]
    assert any("R3" in t for t in abiertas) and not any("en R2" in t for t in abiertas)
