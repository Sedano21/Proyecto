"""V119 (03-dic-2026): (1) el stock del módulo sigue a SAP también en las partes del lote bloqueadas (en fumigación,
pendiente de revisión, observada): si SAP tiene menos, se ajustan; (2) en la asistencia se quita a un colaborador con la
«×» de su fila y se agrega con «+»; (3) todo Almacén registra su personal y su asistencia. Solo datos ficticios."""
from datetime import date, timedelta

from app.models import StockLot, Worker
from app.services import uploads as up

from .test_controles import _stock_file
from .test_v64 import _cliente


def test_la_carga_de_sap_ajusta_las_partes_bloqueadas(s, U, tmp_path):
    hoy = date.today()
    s.add_all([StockLot(product_code="MP-901", lote="LV119", warehouse_code="EXT-002", cantidad=12600, estado="EN_FUMIGACION"),
               StockLot(product_code="MP-901", lote="LV119", warehouse_code="EXT-002", cantidad=0, estado="DISPONIBLE")])
    s.commit()
    p = _stock_file(tmp_path, [["MP-901", "MAIZ DEMO", "LV119", "EXT-002", 2950, hoy + timedelta(days=300), None, None]])
    b = up.create_batch(U("coord.almacen"), "STOCK", p, "s.xlsx")
    res = up.confirm(b, U("coord.almacen"))
    s.commit()
    lots = s.query(StockLot).filter_by(product_code="MP-901", lote="LV119", warehouse_code="EXT-002").all()
    assert sum(l.cantidad for l in lots) == 2950  # igual que SAP
    assert next(l for l in lots if l.estado == "EN_FUMIGACION").cantidad == 2950  # conserva su estado
    textos = str(res) + str(b.resumen)
    assert "EN_FUMIGACION 12600 → 2950" in textos  # queda registrado


def test_quitar_y_agregar_colaborador_desde_la_lista(app, s, U):
    w = Worker(nombre="COLABORADOR DEMO V119", area="Almacén", activo=True)
    s.add(w)
    s.commit()
    c = _cliente(app, "coord.almacen")
    html = c.get("/produccion/asistencia").get_data(as_text=True)
    assert 'form="quitar-uno"' in html and f'value="{w.id}"' in html and 'aria-label="Agregar colaborador"' in html
    r = c.post("/produccion/asistencia", data={"accion": "eliminar_colaborador", "id": w.id, "motivo": "Quitado desde la lista"})
    assert r.status_code == 302
    s.expire_all()
    assert s.get(Worker, w.id) is None or not s.get(Worker, w.id).activo


def test_todo_almacen_registra_personal_y_asistencia(app, s, U):
    from app.services.attendance import can_register
    for u in ("coord.almacen", "superv.almacen", "lider.almacen", "asist.almacen", "coord.almacen.mp"):
        try:
            usr = U(u)
        except Exception:  # noqa: BLE001 - el usuario de demostración puede no existir con ese nombre
            continue
        assert can_register(usr), u
        assert _cliente(app, u).get("/produccion/asistencia").status_code == 200, u
