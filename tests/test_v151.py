"""V151 (07-dic-2026): R3 y Famipack tampoco botan merma (sin validación de Calidad); si igual sale merma en esas
líneas se avisa a Operaciones y Producción; la validación de merma detalla producto y lote; Calidad corrige sus
registros (también quien los registró) y agrega o quita fotos. Datos ficticios."""
from datetime import date

import pytest
from werkzeug.datastructures import FileStorage, MultiDict

from app.services.core import BusinessError

from .conftest import alerts_of


def _parte(s, linea, pct, kg=100.0):
    from app.models import ProductionReport
    r = ProductionReport(linea=linea, tipo="ENVASADO", fecha=date.today(), product_code="PT-905", peso_entrada_kg=kg,
                         desmedro_pct=pct, desmedro_kg=round(kg * pct / 100, 3), lote="LV151", estado="PENDIENTE")
    s.add(r)
    s.flush()
    return r


def test_r3_y_famipack_sin_merma_y_aviso_a_operaciones(app, s, U):
    from app.models import ProductionLine
    from app.seed import sync_catalogs
    from app.services.parte import _alert_merma, sin_merma
    from app.services.quality_v13 import open_merma_validation
    sync_catalogs()
    s.add(ProductionLine(code="ENV_FP", nombre="FAMIPACK (envasado)"))
    s.flush()
    assert sin_merma("R3") and sin_merma("ENV_FP") and sin_merma("R1") and not sin_merma("CIMBRIA")
    r = _parte(s, "R3", 9.64)
    assert open_merma_validation(r) is None  # no va a Calidad
    _alert_merma(r, U("asist.produccion"))
    s.flush()
    a = alerts_of(s, "MERMA_MAL_MANEJO", r.id)
    assert a and set(a[0].roles) == {"JEFE_OPERACIONES", "JEFE_PRODUCCION"} and "lote LV151" in a[0].mensaje
    ok = _parte(s, "R2", 0)
    _alert_merma(ok, U("asist.produccion"))
    s.flush()
    assert not alerts_of(s, "MERMA_MAL_MANEJO", ok.id)


def test_validacion_de_merma_detalla_producto_y_lote(app, s, U):
    from app.services.quality_v13 import open_merma_validation
    r = _parte(s, "CIMBRIA", 8.1)
    mv = open_merma_validation(r)
    s.flush()
    a = alerts_of(s, "MERMA_VALIDAR", mv.id)[0]
    assert "PT-905 lote LV151" in a.titulo and "lote LV151" in a.mensaje


def _registro(s, U, quien="asist.calidad"):
    from app.services import quality
    datos = quality.parse_form("CONTROL_GRANOS", MultiDict({"humedad": "12"}))
    r = quality.register(U(quien), "CONTROL_GRANOS", datos, "PT-905", "LV151")
    r.adjuntos = ["foto_a.jpg"]
    s.flush()
    return r


def test_quien_registro_corrige_y_agrega_o_quita_fotos(app, s, U):
    from app.services import calidad_v74 as c74
    r = _registro(s, U)
    assert c74.puede_corregir(U("asist.calidad"), r) and c74.puede_corregir(U("jefe.calidad"), r)
    f = MultiDict({"humedad": "13", "motivo": "digitó mal la humedad", "quitar_adjunto": "foto_a.jpg"})
    cambios = c74.editar_registro(U("asist.calidad"), r, f, ["foto_b.jpg", "foto_c.jpg"])
    assert "humedad" in cambios and r.adjuntos == ["foto_b.jpg", "foto_c.jpg"] and r.datos["humedad"] == 13
    otro = _registro(s, U, "jefe.calidad")
    with pytest.raises(BusinessError, match="quien lo registró"):
        c74.editar_registro(U("asist.calidad"), otro, MultiDict({"humedad": "1", "motivo": "x"}))


def test_pantalla_de_correccion_con_fotos(app, s, U):
    import io
    r = _registro(s, U)
    s.commit()
    from .test_v64 import _cliente
    c = _cliente(app, "asist.calidad")
    html = c.get(f"/calidad/registro/{r.id}").get_data(as_text=True)
    assert "Corregir este registro" in html and 'name="adjuntos"' in html and 'enctype="multipart/form-data"' in html
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
    rv = c.post(f"/calidad/registro/{r.id}/corregir", data={
        "humedad": "12", "motivo": "agrego fotos",
        "adjuntos": [FileStorage(io.BytesIO(png), "uno.png"), FileStorage(io.BytesIO(png), "dos.png")]},
        content_type="multipart/form-data")
    assert rv.status_code == 302
    s.expire_all()
    from app.models import QualityRecord
    assert len(s.get(QualityRecord, r.id).adjuntos) == 3
