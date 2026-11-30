"""V83 (30-nov-2026): cantidad de importación en TM o kg, alerta de variación de costo a Costos y Presupuestos y
parámetros decididos (OTIF a la salida, promedio semanal, revisión de Calidad del desembalaje, envío de liquidaciones).
Solo datos ficticios."""
import io
from datetime import date, timedelta

import pytest

from .conftest import alerts_of
from .test_v64 import _cliente


def _prod(s):
    from app.models import Product
    return s.query(Product).filter(Product.tipo == "GR").first()


def test_cantidad_en_toneladas_o_kilos(s, U):
    from app.services import abastecimiento_v81 as av
    p = _prod(s)
    a = av.guardar_costo(U("importaciones"), {"product_code": p.code, "proveedor": "Prov A", "cantidad": 24,
                                              "unidad": "TM", "costo_tm": 600, "tc": 3.5})
    b = av.guardar_costo(U("importaciones"), {"product_code": p.code, "proveedor": "Prov B", "cantidad": 24000,
                                              "unidad": "KG", "costo_tm": 600, "tc": 3.5})
    ka, kb = av.calculo(a), av.calculo(b)
    assert ka["tm"] == kb["tm"] == 24 and ka["kg"] == kb["kg"] == 24000 and ka["total"] == kb["total"] == 14400
    from openpyxl import load_workbook
    fila = [c.value for c in load_workbook(io.BytesIO(av.exportar_costos([b]))).active[3]]
    assert fila[10] == 24 and fila[11] == 24000


def test_importar_excel_con_unidad_elegida(s, U, tmp_path):
    from openpyxl import Workbook
    from app.services import abastecimiento_v81 as av
    p = _prod(s)
    wb = Workbook()
    ws = wb.active
    ws.append(["SKU", "PROVEEDOR", "ESTADO", "CANTIDAD (TM)", "COSTO (TM)", "TC"])
    ws.append([p.code, "PROV FICT", "COTIZACIÓN", 260820, 700, 3.45])
    f = tmp_path / "c.xlsx"
    wb.save(f)
    av.importar_costos(U("importaciones"), str(f), "c.xlsx", "KG")
    x = av.costos(proveedor="PROV FICT")[0]
    assert x.unidad == "KG" and av.calculo(x)["tm"] == pytest.approx(260.82)
    assert av.calculo(x)["total"] == pytest.approx(260.82 * 700)


def test_alerta_variacion_costo_importacion(s, U):
    from app.services import abastecimiento_v81 as av
    p = _prod(s)
    av.guardar_costo(U("importaciones"), {"product_code": p.code, "proveedor": "Prov 1", "cantidad": 10, "costo_tm": 600})
    x2 = av.guardar_costo(U("importaciones"), {"product_code": p.code, "proveedor": "Prov 2", "cantidad": 10, "costo_tm": 612})
    assert not alerts_of(s, "COSTO_VARIACION", x2.id)  # 2 %: bajo el umbral de 5 %
    x3 = av.guardar_costo(U("importaciones"), {"product_code": p.code, "proveedor": "Prov 3", "cantidad": 10, "costo_tm": 700})
    al = alerts_of(s, "COSTO_VARIACION", x3.id)
    assert al and "COSTOS_PRESUPUESTOS" in (al[0].roles or [])


def test_alerta_variacion_precio_de_mercado(s, U):
    from app.services import abastecimiento_v81 as av
    p = _prod(s)
    hoy = date.today()
    av.registrar_visita(U("compras"), hoy - timedelta(days=3), "Mercado A", [(p.code, "5.00", "", "")])
    v2 = av.registrar_visita(U("compras"), hoy - timedelta(days=1), "Mercado B", [(p.code, "5.10", "", "")])
    assert not alerts_of(s, "COSTO_VARIACION", v2.id)
    v3 = av.registrar_visita(U("compras"), hoy, "Mercado C", [(p.code, "5.80", "", "")])
    assert alerts_of(s, "COSTO_VARIACION", v3.id)


def test_parametros_decididos(s):
    from app.services.core import param
    assert param("otif_definicion") == "SALIDA" and param("precio_mercado_semana") == "PROMEDIO"
    assert param("desembalaje_requiere_calidad") is True and param("sap_escritura_liquidacion") is True


def test_pantalla_unidad(app, s, U):
    html = _cliente(app, "importaciones").get("/abastecimiento/importaciones/costos").get_data(as_text=True)
    assert 'name="unidad"' in html and "Cantidad (kg)" in html and "Costos y Presupuestos" in html
