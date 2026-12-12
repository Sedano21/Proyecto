"""V159 (12-dic-2026): picking con el celular como RF. El EAN-13 (unidad) o EAN-14 (paquete) dice el producto y la
presentación; el lote se elige de la lista en vivo de lotes del producto en el almacén (o por sus últimos caracteres).
La tabla EAN ↔ SAP se carga aunque el Excel tenga muchas hojas. Datos ficticios."""
import json
import re

from app.models import ProductGTIN

from .test_v116 import _tarea
from .test_v64 import _cliente


def test_la_tabla_ean_se_carga_de_la_hoja_eans_entre_otras(app, s, U):
    from openpyxl import Workbook
    from app.services import parte as pt
    wb = Workbook()
    wb.active.title = "OTRA HOJA"
    wb.active.append(["Fecha", "Cliente", "Total"])
    ws = wb.create_sheet("EANS")
    ws.append([None, "EAN-13 Y EAN-14"])
    ws.append(["Estándar", "Código", "Marca", "Descripción", "Envase", "Contenido", "Unidad", "Código interno"])
    ws.append(["GTIN13", "7700000159013", "MARCA DEMO", "QUINUA DEMO", "BOLSA", "250", "GRAMOS", "PT-905"])
    ws.append(["GTIN14", "17700000159010", "MARCA DEMO", "QUINUA DEMO PACK", "PACK", "4", "UNIDADES", "PT-905"])
    path = "/dev/shm/gs1_v159.xlsx"
    wb.save(path)
    n, errores, sin = pt.import_gtins(U("jefe.produccion"), path)
    assert n == 2 and not errores
    assert s.get(ProductGTIN, "17700000159010").product_code == "PT-905"


def test_pantalla_escanea_ean_y_lista_lotes_en_vivo(app, s, U, new_order):
    from datetime import datetime
    o, t = _tarea(s, U, new_order)
    t.estado, t.inicio_ts = "EN_PROCESO", datetime.now()
    s.add(ProductGTIN(gtin="7700000159013", tipo="EAN13", product_code="PT-905", descripcion="QUINUA DEMO"))
    s.add(ProductGTIN(gtin="7700000159020", tipo="EAN13", product_code="PT-901", descripcion="ARVEJA DEMO"))
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/picking/{t.id}?modo=escaneo").get_data(as_text=True)
    assert "EAN-13" in html and 'id="v159-lotes"' in html and "últimos caracteres del lote" in html
    assert html.index("1. Escanee el código de barras") < html.index("Ayuda: leer el sticker con una foto")
    datos = json.loads(re.search(r'<script id="esc-datos" type="application/json">(.*?)</script>', html, re.S).group(1))
    linea = datos[0]
    assert "7700000159013" in linea["gtins"] and "upb" in linea
    reservado = next(v for v in linea["lotes_info"].values() if v["estado"] == "RESERVADO")
    assert "ubicacion" in reservado and "stock" in reservado
    # un EAN de otro producto: la búsqueda dice de qué producto es (aviso «otra presentación»)
    d = c.get(f"/almacen/picking/{t.id}/buscar-lote?ean=7700000159020").get_json()
    assert d["ean"]["sku"] == "PT-901"
    assert c.get(f"/almacen/picking/{t.id}/buscar-lote?ean=7799999999999").get_json()["ean"] is None
