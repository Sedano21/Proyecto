"""Carga de archivos SAP/Excel con validación previa, corrección y autorización (IF §2, §6.4, §8.1, §19).

Flujo: subir -> validar (errores y advertencias por fila; diferencias) -> quien carga corrige/excluye filas ->
autoriza (confirmar). No se incorpora nada mientras haya errores sin corregir.

Formatos soportados (encabezados tal como aparecen en los archivos fuente):
- STOCK       : hoja STOCK_LOTE de 'PCP 2026 - J.xlsm' (exportación SAP de stock por lote).
- BOM         : 'LISTA DE MATERIALES 2026.xlsx' (Hoja1).
- OV          : hoja OVS de 'PCP 2026 - J.xlsm' (exportación SAP de órdenes de venta).
- LIQUIDACION : hoja 'Dat.Prod' de 'Recep. pt.xlsx' (órdenes de fabricación SAP).
- PRODUCTOS   : hoja DATA de 'PCP 2026 - J.xlsm' (maestro: código, descripción, PPB, MAQ, TIPO, CALIDAD).
- SALIDAS     : hoja 'Qy' de 'Rotacion de inventario - Almacenes.xlsx' (historial de ventas/salidas).
"""
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

import openpyxl
from sqlalchemy import or_, select

from ..db import db
from ..models import (BOMLine, BOMVersion, Customer, Liquidation, PriceItem, Product, SalesHistory, SalesOrder, StockLot,
                      UploadBatch, UploadRow, User, Warehouse, now)
from . import alerts
from .core import BusinessError, audit, has_perm, param


def order_by_number(numero):
    from .orders import order_by_number as _f  # import diferido: orders importa servicios que importan este módulo
    return _f(numero)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().lower()


SPECS = {
    "STOCK": {
        "area": "Almacén", "nombre": "Stock por lote (SAP)", "perm": "stock.cargar", "confirm_perm": "stock.autorizar_carga",
        "hojas": ["STOCK_LOTE"],
        # V20: también los encabezados de la consulta de SAP (articulo, almacen, fecha_venc, fecha_fab, fecha_admision)
        "cols": {"articulo": ["Número de artículo", "ItemCode", "articulo", "artículo"],
                 "descripcion": ["Descripción del artículo", "ItemName", "descripción", "descripcion"],
                 "lote": ["Lote", "DistNumber"], "almacen": ["Almacén", "WhsCode", "almacen"], "cantidad": ["Cantidad", "Quantity"],
                 "fecha_venc": ["Fecha de vencimiento", "ExpDate", "fecha_venc"], "fecha_fab": ["Fecha de fabricación", "MnfDate", "fecha_fab"],
                 "fecha_admision": ["Fecha de admisión", "InDate", "fecha_admision"]},
        "req": ["articulo", "lote", "almacen", "cantidad"],
    },
    "BOM": {
        "area": "Producción", "nombre": "Lista de materiales (Excel)", "perm": "produccion.bom_cargar", "confirm_perm": "produccion.bom_cargar",
        "hojas": ["Hoja1"],
        "cols": {"padre": ["Articulo Padre"], "padre_desc": ["Descripcion Padre"], "tipo_bom": ["Tipo BOM"],
                 "cantidad_bom": ["Cantidad BOM"], "almacen_pt": ["Almacen PT"], "fecha_creacion": ["Fecha Creacion"],
                 "fecha_actualizacion": ["Fecha Actualizacion"], "orden": ["Orden"], "componente": ["Articulo Componente"],
                 "componente_desc": ["Descripcion Componente"], "cantidad": ["Cantidad Componente"],
                 "almacen_comp": ["Almacen Componente"], "um": ["UM"], "metodo": ["Metodo Emision"]},
        "req": ["padre", "padre_desc", "cantidad_bom", "componente", "componente_desc", "cantidad", "almacen_comp"],
    },
    "OV": {
        "area": "Comercial", "nombre": "Órdenes de venta (exportación SAP)", "perm": "ov.importar", "confirm_perm": "ov.importar",
        "hojas": ["OVS"],
        "cols": {"numero": ["Número de documento"], "estado": ["Estado"], "fecha_emision": ["Fecha de Emisión"],
                 "fecha_compromiso": ["Fecha de Vencimiento"], "vendedor": ["Vendedor"], "ruc": ["Ruc"],
                 "cliente": ["Nombre de cliente"], "grupo": ["Grupo de cliente"], "direccion": ["Dirección"],
                 "distrito": ["Distrito"], "provincia": ["Provincia"], "producto": ["Código de Producto"],
                 "descripcion": ["Descripción de Producto"], "solicitado": ["Solicitado"], "entregado": ["Entregado"],
                 "um": ["Unidad de medida"], "peso": ["Peso"], "tipo": ["T"], "comentarios": ["Comentarios"],
                 "precio": ["P. Unitario SOLES", "Precio Unitario", "P. Unitario", "Precio unitario SOLES", "Precio"],
                 "tipo_venta": ["Tipo de Venta", "Tipo de venta"],
                 "hora_creacion": ["Hora de creación", "Hora de Creación", "Hora de creacion"],  # V243
                 "forma_pago": ["Forma de pago", "Condición de pago", "Condicion de pago", "Términos de pago"],
                 "moneda": ["Moneda"], "descuento": ["Descuento"], "tax_code": ["TaxCode", "Tax Code", "Código de impuesto"],
                 "codigo_cliente": ["Código de cliente", "Código SN", "CardCode"],
                 # V29: orden de venta u orden de servicio (según la serie de SAP)
                 "clase": ["Clase"], "serie": ["Serie"]},
        "req": ["numero", "fecha_compromiso", "ruc", "cliente", "producto", "solicitado"],
    },
    "LIQUIDACION": {
        "area": "Producción", "nombre": "Liquidación de producción (SAP/Excel)", "perm": "produccion.liquidar", "confirm_perm": "produccion.liquidar",
        "hojas": ["Dat.Prod"],
        "cols": {"numero": ["Número de documento"], "tipo_op": ["Tipo de Operación"], "almacen": ["Almacén"],
                 "fecha": ["Fecha de creación"], "producto": ["Código de producto"], "descripcion": ["Descripción de producto"],
                 "planificada": ["Cantidad Planificada"], "completada": ["Cantidad Completada"], "um": ["Unidad de medida"],
                 "valorizado": ["Valorizado"], "estado": ["Estado"], "realizado_por": ["Realizado por"],
                 "comentarios": ["Comentarios"], "lote": ["Lote"], "fecha_fab": ["Fecha de admisión"],
                 "fecha_venc": ["Fecha de vencimiento"],
                 # V21: entrada de SAP (traída por el Service Layer): ya trae la cantidad real de cada lote
                 "entrada_sap": ["Entrada SAP"]},
        "req": ["numero", "producto", "completada", "lote"],
    },
    "DESPACHOS": {
        # marcha blanca (22-oct-2026): guías y facturas de SAP para conciliar con lo despachado en el módulo.
        # Encabezados propuestos: el área de SAP ajusta su consulta a estos nombres (o se agregan sinónimos).
        "area": "Distribución", "nombre": "Despachos de SAP (guías y facturas)", "perm": "distribucion.documentos",
        "confirm_perm": "distribucion.documentos",
        "hojas": ["DESPACHOS"],
        "cols": {"ov": ["Número de OV", "OV", "Pedido", "Orden de venta"], "guia": ["Número de guía", "Guía", "N° Guía"],
                 "factura": ["Número de factura", "Factura", "N° Factura"], "fecha": ["Fecha", "Fecha de despacho"],
                 "producto": ["Código de producto", "Código de Producto"], "cantidad": ["Cantidad", "Cantidad despachada"]},
        "req": ["ov", "producto", "cantidad"],
    },
    "PRODUCTOS": {
        "area": "Configuración", "nombre": "Maestro de artículos (tabla DATA)", "perm": "config.editar", "confirm_perm": "config.editar",
        "hojas": ["DATA"],
        "cols": {"codigo": ["Código de Producto"], "descripcion": ["Descripción de Producto"], "ppb": ["PPB"],
                 "maq": ["MAQ"], "tipo": ["TIPO"], "calidad": ["CALIDAD"]},
        "req": ["codigo", "descripcion"],
    },
    "SALIDAS": {
        "area": "Almacén", "nombre": "Historial de salidas/ventas", "perm": "stock.cargar", "confirm_perm": "stock.autorizar_carga",
        "hojas": ["Qy"],
        "cols": {"producto": ["Código de Producto"], "cantidad": ["Cantidad"], "fecha": ["Fecha de Emisión"],
                 "documento": ["Número de documento"]},
        "req": ["producto", "cantidad", "fecha"],
    },
    "CLIENTES_CONDICIONES": {
        "area": "Comercial", "nombre": "Clientes: penalidades, lotes y vida útil", "perm": "clientes.canal", "confirm_perm": "clientes.canal",
        "hojas": ["Hoja1"],
        "cols": {"ejecutivo": ["EJECUTIVO"], "canal": ["CANAL"], "cliente": ["CLIENTE"], "ruc": ["RUC", "Ruc"],
                 "solicitud": ["SOLICITUD"],
                 "lote": ["LOTE"], "vida": ["VIDA UTIL", "VIDA ÚTIL"], "penalidad": ["PENALIDAD", "PENALIDADES", "Columna1"]},
        "req": ["cliente", "lote"],
    },
    "CLIENTES": {
        "area": "Comercial", "nombre": "Clientes (maestro SAP: ficha y lugares de entrega)", "perm": "ov.importar", "confirm_perm": "ov.importar",
        "hojas": [],
        "cols": {"ruc": ["RUC", "Ruc", "Número de identificación fiscal", "N° documento", "LicTradNum"],
                 "nombre": ["Nombre de cliente", "Nombre SN", "Razón social", "Nombre", "CardName"],
                 "codigo": ["Código de cliente", "Código SN", "CardCode"], "grupo": ["Grupo de cliente", "Grupo"],
                 "direccion": ["Dirección", "Dirección fiscal"], "distrito": ["Distrito"], "provincia": ["Provincia"],
                 "telefono": ["Teléfono", "Teléfono 1", "Telefono"], "correo": ["Correo electrónico", "Correo", "E-mail", "Email"],
                 "contacto": ["Persona de contacto", "Contacto"],
                 "lugar": ["Lugar de entrega", "Destino", "Nombre dirección de entrega", "Almacén cliente"],
                 "dir_entrega": ["Dirección de entrega", "Dirección destino"], "distrito_entrega": ["Distrito de entrega"],
                 "provincia_entrega": ["Provincia de entrega"], "pais": ["País", "Pais", "Country"]},
        "req": ["ruc", "nombre"],
    },
    "COSTOS": {
        "area": "Comercial", "nombre": "Costos de la empresa por artículo", "perm": "costos.cargar", "confirm_perm": "costos.cargar",
        "hojas": [],
        "cols": {"sku": ["SKU", "Código de Producto", "Codigo", "Código"], "descripcion": ["DESCRIPCIÓN", "Descripción", "DESCRIPCION"],
                 "costo": ["COSTO EMPRESA", "COSTO", "Costo", "COSTO UNITARIO", "Costo unitario", "COSTO X KG", "COSTO POR KG"],
                 "unidad": ["UNIDAD", "UM", "Unidad de medida"]},
        "req": ["sku", "costo"],
    },
    "MERCADO": {
        "area": "Comercial", "nombre": "Precios de mercado (referencias MIDAGRI u otras)", "perm": "costos.cargar", "confirm_perm": "costos.cargar",
        "hojas": [],
        "cols": {"producto": ["PRODUCTO", "Producto"], "variedad": ["VARIEDAD", "Variedad"],
                 "precio_kg": ["PRECIO", "PRECIO KG", "PRECIO X KG", "S/ x kg", "Precio (S/ por kg)"],
                 "tipo_precio": ["TIPO", "TIPO PRECIO", "Tipo de precio"], "mercado": ["MERCADO", "Mercado", "LUGAR"],
                 "fecha": ["FECHA", "Fecha", "FECHA DATO"], "fuente": ["FUENTE", "Fuente"], "url": ["URL", "ENLACE"]},
        "req": ["producto", "precio_kg", "fecha"],
    },
    "PRECIOS": {
        "area": "Comercial", "nombre": "Lista de precios por canal (PRICE_LIST)", "perm": "precios.editar", "confirm_perm": "precios.editar",
        "hojas": ["Hoja1"], "canales": True,
        "cols": {"sku": ["SKU"], "descripcion": ["GRANEL", "DESCRIPCIÓN", "Descripción"], "costo": ["COSTO EMPRESA"]},
        "req": ["sku", "descripcion"],
    },
    "PRECIOS_GRANEL": {
        "area": "Comercial", "nombre": "Lista de precios mayorista granel (PRICE_LIST_GRANEL)", "perm": "precios.editar",
        "confirm_perm": "precios.editar", "hojas": ["Hoja1"],
        "cols": {"sku": ["SKU"], "descripcion": ["DESCRIPCIÓN", "Descripción"], "costo": ["COSTO EMPRESA"],
                 "precio_kg": ["PRECIO X KG"], "kg_saco": ["CANTIDAD KG X SACO"], "precio_saco": ["PRECIO X SACO"]},
        "req": ["sku", "precio_saco", "kg_saco"],
    },
}


def _price_rows(spec, header, margins, rows):
    """Lista de precios: columnas de canal dinámicas; recalcula fórmulas sin valor. El costo (COSTO EMPRESA) se conserva
    aparte como costo del artículo (visibilidad restringida a 'costos.ver')."""
    alias = {norm(a) for names in spec["cols"].values() for a in names}
    canales = {}
    for j, v in enumerate(header):
        if v is None or norm(v) in alias:
            continue
        nombre = str(v).split("\n")[0].strip().upper()
        if nombre:
            canales[nombre] = j
    out = []
    for n, datos, raw in rows:
        costo = datos.pop("costo", None)
        try:
            costo = float(costo) if costo not in (None, "") else None
        except (TypeError, ValueError):
            costo = None
        datos["costo"] = costo
        if spec.get("canales"):
            precios = {}
            for c, j in canales.items():
                v = raw[j] if j < len(raw) else None
                if isinstance(v, str) and v.strip().startswith("="):
                    v = None
                if v is None and costo is not None and isinstance(margins.get(j), (int, float)) and margins[j] < 1:
                    v = round(costo / (1 - margins[j]), 6)  # misma fórmula que el Excel: costo / (1 − margen)
                precios[c] = v
            datos["precios"] = precios
            datos["bajo_costo"] = [c for c, v in precios.items() if costo is not None and isinstance(v, (int, float)) and v < costo]
        else:
            if datos.get("precio_kg") in (None, "") and datos.get("precio_saco") not in (None, "") and datos.get("kg_saco"):
                try:
                    datos["precio_kg"] = float(datos["precio_saco"]) / float(datos["kg_saco"])
                except (TypeError, ValueError, ZeroDivisionError):
                    pass
            try:
                datos["bajo_costo"] = bool(costo is not None and datos.get("precio_kg") is not None
                                           and float(datos["precio_kg"]) < costo)
            except (TypeError, ValueError):
                datos["bajo_costo"] = False
        out.append((n, datos))
    return out


AREAS = ["Comercial", "Almacén", "Producción", "Distribución", "Configuración"]


def specs_for(user, area=None):
    """Tipos de carga que el usuario puede subir, opcionalmente de un área (cada área ve solo sus cargas)."""
    return {k: v for k, v in SPECS.items() if has_perm(user, v["perm"]) and (not area or v.get("area") == area)}


# ------------------------------- lectura -----------------------------------
def _cell(v):
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, str):
        v = v.strip()
        if v.startswith("="):
            return None  # fórmula sin valor calculado
        return v
    return v


def _pdf_tables(path, alias, req):
    """Lee las tablas de un PDF con texto (no escaneado) en la vista de diseño: ubica la fila de encabezados (con las
    columnas requeridas del tipo de carga) y asigna cada valor a la columna con la que se superpone horizontalmente.
    Devuelve las filas como tuplas, encabezado incluido. Obs. demo v0.7: «cargar archivos en Excel y PDF»."""
    try:
        from pypdf import PdfReader
    except ImportError as e:  # pragma: no cover
        raise BusinessError("No está instalada la lectura de PDF (pypdf).") from e
    try:
        reader = PdfReader(path)
        lineas = []
        for page in reader.pages:
            try:
                txt = page.extract_text(extraction_mode="layout") or ""
            except TypeError:  # versiones antiguas de pypdf
                txt = page.extract_text() or ""
            lineas += [ln.rstrip() for ln in txt.splitlines() if ln.strip()]
    except BusinessError:
        raise
    except Exception as e:  # noqa: BLE001
        raise BusinessError(f"No se pudo leer el PDF: {e}") from None
    if not lineas:
        raise BusinessError("El PDF no tiene texto legible (¿es una imagen escaneada?). Cárguelo en Excel.")
    def _partir(ln):  # separa por 2+ espacios conservando posiciones
        out, pos = [], 0
        for trozo in re.split(r"( {2,})", ln):
            if trozo and not trozo.isspace():
                out.append((pos, pos + len(trozo), trozo.strip()))
            pos += len(trozo)
        return out
    cab, cols = None, None
    for i, ln in enumerate(lineas):
        partes = _partir(ln)
        claves = {alias.get(norm(t)) for _, _, t in partes}
        if all(r in claves for r in req):
            cab, cols = i, partes
            break
    if cab is None:
        return []
    filas = [tuple(t for _, _, t in cols)]
    for ln in lineas[cab + 1:]:
        partes = _partir(ln)
        if not partes:
            continue
        if {alias.get(norm(t)) for _, _, t in partes} >= set(req):
            continue  # encabezado repetido en otra página
        fila = [None] * len(cols)
        for a, b, t in partes:
            mejor, solape = None, 0
            for j, (ca, cb, _) in enumerate(cols):
                o = min(b, cb + 2) - max(a, ca - 2)
                if o > solape:
                    mejor, solape = j, o
            if mejor is None:  # sin superposición: la columna más cercana por el centro
                c = (a + b) / 2
                mejor = min(range(len(cols)), key=lambda j: abs((cols[j][0] + cols[j][1]) / 2 - c))
            fila[mejor] = t if fila[mejor] is None else f"{fila[mejor]} {t}"
        filas.append(tuple(fila))
    return filas


class _Hoja:
    """Hoja en memoria con la misma interfaz que openpyxl (para leer PDF con el mismo flujo que el Excel)."""
    def __init__(self, filas):
        self.filas = filas

    def iter_rows(self, values_only=True):
        return iter(self.filas)


class _LibroPDF:
    def __init__(self, filas):
        self.sheetnames = ["PDF"]
        self._h = _Hoja(filas)

    def __getitem__(self, k):
        return self._h

    def close(self):
        pass


def read_rows(path, tipo, hoja=None):
    spec = SPECS[tipo]
    alias = {norm(a): key for key, names in spec["cols"].items() for a in names}
    if str(path).lower().endswith(".pdf"):
        filas = _pdf_tables(path, alias, spec["req"])
        if not filas:
            raise BusinessError(f"No se encontró en el PDF una tabla con los encabezados requeridos para '{spec['nombre']}': "
                                + ", ".join(spec["cols"][r][0] for r in spec["req"]))
        wb = _LibroPDF(filas)
        hoja = "PDF"
    else:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    candidates = [hoja] if hoja else [h for h in spec["hojas"] if h in wb.sheetnames] + wb.sheetnames
    for sheet in dict.fromkeys(candidates):
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        rows_iter = ws.iter_rows(values_only=True)
        header_idx = None
        buffer = []
        for i, row in enumerate(rows_iter):
            buffer.append(row)
            mapping = {}
            for j, v in enumerate(row):
                k = alias.get(norm(v))
                if k and k not in mapping:
                    mapping[k] = j
            if all(r in mapping for r in spec["req"]):
                header_idx = i
                break
            if i > 15:
                break
        if header_idx is None:
            continue
        out = []
        n = header_idx + 1
        for row in rows_iter:
            n += 1
            if row is None or all(v is None or (isinstance(v, str) and not v.strip()) for v in row):
                continue
            datos = {k: _cell(row[j]) if j < len(row) else None for k, j in mapping.items()}
            out.append((n, datos, row) if tipo.startswith("PRECIOS") else (n, datos))
        if tipo.startswith("PRECIOS"):
            margins = {}
            for prev in buffer[:-1]:
                for j, v in enumerate(prev or ()):
                    if isinstance(v, (int, float)):
                        margins[j] = v
            out = _price_rows(spec, buffer[-1], margins, out)
        wb.close()
        return sheet, out, sorted(set(spec["cols"]) - set(mapping))
    wb.close()
    raise BusinessError(f"No se encontró una hoja con los encabezados requeridos para '{spec['nombre']}': "
                        + ", ".join(spec["cols"][r][0] for r in spec["req"]))


# ------------------------------- conversiones -----------------------------
def _num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        raise ValueError(f"'{v}' no es numérico")


def _date(v):
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and 20000 < v < 80000:  # número de serie de fecha de Excel
        return date(1899, 12, 30) + timedelta(days=int(v))
    s = str(v).strip()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    if len(s) == 8 and s.isdigit():  # V16: AAAAMMDD, como lo devuelven las consultas SQL del Service Layer
        s = f"{s[:4]}-{s[4:6]}-{s[6:]}"
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y"):
        try:
            d = datetime.strptime(s[:10] if fmt == "%Y-%m-%d" else s, fmt).date()
        except ValueError:
            continue
        if not 1990 <= d.year <= 2100:
            raise ValueError(f"fecha '{v}' fuera de rango")
        return d
    raise ValueError(f"fecha '{v}' no reconocida")


def _txt(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


PRESENT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(KG|K|G|GR|GRS)\b", re.I)


def parse_presentation(desc):
    """'ARVEJA VERDE PARTIDA * 500 G - CANTACLARO' -> ('500 G', 0.5)."""
    m = None
    for m in PRESENT_RE.finditer(desc or ""):
        pass
    if not m:
        return "", None
    q = float(m.group(1).replace(",", "."))
    unit = m.group(2).upper()
    kg = q if unit in ("KG", "K") else q / 1000.0
    return f"{m.group(1)} {unit}", kg


def product_base(desc):
    d = (desc or "").upper()
    base = d.split("*")[0] if "*" in d else d.split(" - ")[0]
    return re.sub(r"\s+", " ", base).strip()


# ------------------------------- validación -------------------------------
def create_batch(user, tipo, path, filename, hoja=None):
    spec = SPECS.get(tipo)
    if spec is None:
        raise BusinessError("Tipo de carga no válido.")
    if not has_perm(user, spec["perm"]):
        raise BusinessError(f"Su rol no puede cargar '{spec['nombre']}'.")
    sheet, rows, faltantes = read_rows(path, tipo, hoja)
    b = UploadBatch(tipo=tipo, archivo=filename, hoja=sheet, user_id=user.id, estado="LISTO")
    if faltantes:
        b.errores_generales = [f"Columnas opcionales no encontradas: {', '.join(faltantes)}"]
    for n, datos in rows:
        b.rows.append(UploadRow(fila=n, datos=datos))
    db().add(b)
    db().flush()
    validate_batch(b)
    audit(user, "CARGA_SUBIDA", "UploadBatch", b.id, {"tipo": tipo, "archivo": filename, "hoja": sheet, "filas": len(rows)})
    # V21: si quien carga no puede autorizarla (p. ej. Sistemas trae el stock de SAP), se avisa a quienes sí pueden
    if not has_perm(user, spec["confirm_perm"]):
        roles = autorizadores(tipo)
        if roles:
            from . import alerts
            alerts.emit("CARGA_POR_AUTORIZAR", f"Carga #{b.id} por autorizar: {spec['nombre']}",
                        f"Subida por {user.nombre} ({len(rows)} filas). Revísela y autorícela en Cargas de archivos.",
                        "UploadBatch", b.id, extra_roles=roles, dedup_key=f"CARGA_POR_AUTORIZAR:{b.id}", creado_por=user)
    return b


def autorizadores(tipo):
    """Perfiles que pueden autorizar un tipo de carga (según su permiso de confirmación)."""
    from ..models import RolePermission
    perm = SPECS[tipo]["confirm_perm"]
    return sorted(set(db().execute(select(RolePermission.role_code).where(RolePermission.perm_code == perm)).scalars()))


def validate_batch(b):
    fn = {"STOCK": _v_stock, "BOM": _v_bom, "OV": _v_ov, "LIQUIDACION": _v_liq, "PRODUCTOS": _v_prod,
          "SALIDAS": _v_salidas, "PRECIOS": _v_precios, "PRECIOS_GRANEL": _v_precios,
          "CLIENTES_CONDICIONES": _v_condiciones, "COSTOS": _v_costos, "MERCADO": _v_mercado,
          "CLIENTES": _v_clientes, "DESPACHOS": _v_despachos}[b.tipo]
    for r in b.rows:
        r.errores, r.advertencias = [], []
    fn(b)
    activos = [r for r in b.rows if not r.excluida]
    req = SPECS.get(b.tipo, {}).get("req", [])
    for r in activos:  # V30: fila incluida tal como viene, con motivo: sus observaciones pasan a advertencias
        inc = r.inclusion or {}
        if not inc or not r.errores:
            continue
        faltan = [k for k in req if (r.datos or {}).get(k) in (None, "")]
        if faltan:
            r.errores = r.errores + [f"No se puede incluir sin corregir: falta {', '.join(faltan)}."]
            continue
        r.advertencias = r.advertencias + [f"Incluida con motivo por {inc.get('user', '')}: {inc.get('motivo', '')} "
                                           f"(observación: {e})" for e in r.errores]
        r.errores = []
    n_err = sum(1 for r in activos if r.errores)
    n_adv = sum(1 for r in activos if r.advertencias)
    res = dict(b.resumen or {})
    res.update({"filas": len(b.rows), "activas": len(activos), "excluidas": len(b.rows) - len(activos),
                "con_error": n_err, "con_advertencia": n_adv, "editadas": sum(1 for r in b.rows if r.editada)})
    b.resumen = res
    if b.estado not in ("CONFIRMADO", "DESCARTADO"):
        b.estado = "VALIDADO_CON_ERRORES" if n_err else "LISTO"
    return b


def _tri(d):
    return (_txt(d.get("articulo")), _txt(d.get("lote")) or "SIN LOTE", _txt(d.get("almacen")))


def _dup_check(rows, keyfn, label):
    c = Counter()
    keys = {}
    for r in rows:
        try:
            k = keyfn(r.datos)
        except Exception:  # noqa: BLE001
            continue
        keys[r.id] = k
        c[k] += 1
    for r in rows:
        k = keys.get(r.id)
        if k is not None and c[k] > 1:
            r.errores = r.errores + [f"Duplicado ({label}: {' / '.join(map(str, k))})"]


def _v_stock(b):
    s = db()
    activos = [r for r in b.rows if not r.excluida]
    whs_obj = {w.code: w for w in s.execute(select(Warehouse)).scalars()}
    whs = set(whs_obj)
    prods = set(s.execute(select(Product.code)).scalars())
    for r in activos:
        d = r.datos
        e, w = [], []
        if not _txt(d.get("articulo")):
            e.append("Número de artículo vacío")
        if not _txt(d.get("almacen")):
            e.append("Almacén vacío")
        elif _txt(d.get("almacen")) not in whs:
            w.append(f"Almacén {_txt(d.get('almacen'))} no configurado: se registra deshabilitado y la fila no se carga "
                     "(habilítelo en Configuración → Almacenes y vuelva a cargar)")
        elif not whs_obj[_txt(d.get("almacen"))].habilitado:
            w.append(f"Almacén {_txt(d.get('almacen'))} no habilitado en Configuración: la fila no se carga")
        elif whs_obj[_txt(d.get("almacen"))].uso == "NO_UTILIZADO":
            w.append(f"Almacén {_txt(d.get('almacen'))} indicado como no utilizado (Q5): se registra sin reservar")
        elif whs_obj[_txt(d.get("almacen"))].uso == "TRANSITO_PRODUCCION":
            w.append(f"Almacén {_txt(d.get('almacen'))} = tránsito de Producción (Q5): no reservable hasta validarse en Almacén")
        if not _txt(d.get("lote")):
            w.append("Lote vacío: se registrará como 'SIN LOTE'")
        elif not re.match(r"^[A-Za-z0-9/\-]+$", _txt(d.get("lote"))):
            lt = _txt(d.get("lote"))
            from . import lotes as _lotes
            if re.match(r"^[A-Za-z0-9/\-]+\.+$", lt) or re.match(r"^[A-Za-z0-9\-]+\.\d{3}$", lt):
                pass  # V20 (también la numeración con sufijo .001, .002 que se usa en algunos lotes): variante por puntos = el mismo lote producido en otra fecha (regla de Producción); no es error
            elif re.match(r"^[A-Za-z0-9/\-]+[.,]+$", lt):
                w.append(f"Lote con coma: '{lt}'. Se toma como «{_lotes.normal(lt)}» (la coma es un error de digitación del "
                         "punto); corríjalo en SAP cuando pueda")
            else:
                w.append(f"Lote con caracteres inusuales: '{lt}' (verifique en SAP)")
        try:
            q = _num(d.get("cantidad"))
            if q is None:
                e.append("Cantidad vacía")
            elif q < 0:
                e.append("Cantidad negativa")
        except ValueError as ex:
            e.append(f"Cantidad: {ex}")
        for k in ("fecha_venc", "fecha_fab", "fecha_admision"):
            try:
                _date(d.get(k))
            except ValueError as ex:
                e.append(f"{k}: {ex}")
        if _txt(d.get("articulo")) and _txt(d.get("articulo")) not in prods:
            w.append("Artículo no existe en el catálogo: se creará con la descripción del archivo")
        r.errores, r.advertencias = e, w
    # V240/V244: «todo se debe traer de SAP»: ninguna fila del stock se rechaza por repetida. El mismo lote con las MISMAS
    # fechas (o ambas sin fechas) «normal se suma» (con aviso, por si fue una fila copiada por error); con otras fechas
    # (también si una trae fechas y otra no) queda como variante del lote, por separado
    vistas = defaultdict(list)
    for r in activos:
        vistas[_tri(r.datos) + (_txt(r.datos.get("fecha_fab")), _txt(r.datos.get("fecha_venc")))].append(r)
    for k, filas in vistas.items():
        if len(filas) > 1:
            for r in filas:
                r.advertencias = list(r.advertencias or []) + [
                    f"Fila repetida del lote {k[1]} ({k[0]}, {k[2]}) con las mismas fechas: se sumó "
                    f"({len(filas)} filas). Revise que no sea una fila copiada por error."]
    # V20: dos variantes del mismo lote (mismo número con distinta cantidad de puntos) con las mismas fechas: posible duplicado
    from . import lotes as _lotes
    por_base = defaultdict(list)
    for r in activos:
        lt = _txt(r.datos.get("lote"))
        if lt:
            por_base[(_txt(r.datos.get("articulo")), _lotes.base(lt))].append(r)
    for (_art, lb), filas in por_base.items():
        if len({_txt(f.datos.get("lote")) for f in filas}) < 2:
            continue
        fechas = defaultdict(list)
        for f in filas:
            fechas[(_txt(f.datos.get("fecha_fab")), _txt(f.datos.get("fecha_venc")))].append(f)
        for (fp, fv), mismas in fechas.items():
            distintos = sorted({_txt(f.datos.get("lote")) for f in mismas})
            if len(distintos) > 1 and (fp or fv):
                for f in mismas:
                    f.advertencias = list(f.advertencias or []) + [
                        f"Posible duplicado: las variantes {', '.join(distintos)} del lote {lb} tienen las mismas fechas "
                        f"(FP {fp or '—'}, FV {fv or '—'}); cada variante debería ser otra producción"]
    # diferencias contra el stock del sistema (en los almacenes incluidos en el archivo)
    file_whs = {_txt(r.datos.get("almacen")) for r in activos}
    actual = defaultdict(float)
    reservado = defaultdict(float)
    from .stock import reserved_qty
    for lot in s.execute(select(StockLot).where(StockLot.warehouse_code.in_(file_whs))).scalars():
        k = (lot.product_code, lot.lote, lot.warehouse_code)
        actual[k] += lot.cantidad
        reservado[k] += reserved_qty(lot)
    nuevo = defaultdict(float)
    for r in activos:
        if r.errores:
            continue
        d = r.datos
        nuevo[(_txt(d["articulo"]), _txt(d.get("lote")) or "SIN LOTE", _txt(d["almacen"]))] += _num(d["cantidad"]) or 0
    nuevos = [k for k in nuevo if k not in actual]
    cambiados = [(k, actual[k], nuevo[k]) for k in nuevo if k in actual and abs(actual[k] - nuevo[k]) > 1e-9]
    ausentes = [k for k in actual if k not in nuevo and actual[k] > 0]
    afecta = [(k, reservado[k], nuevo.get(k, 0)) for k in reservado if reservado[k] > nuevo.get(k, 0) + 1e-9]
    b.resumen = {"almacenes_en_archivo": sorted(file_whs), "lotes_nuevos": len(nuevos), "lotes_modificados": len(cambiados),
                 "lotes_ausentes_quedaran_en_0": len(ausentes), "reservas_afectadas": len(afecta),
                 "detalle_modificados": [{"clave": list(k), "antes": a, "despues": n} for k, a, n in cambiados[:200]],
                 "detalle_ausentes": [list(k) for k in ausentes[:200]],
                 "detalle_reservas_afectadas": [{"clave": list(k), "reservado": rv, "nuevo": n} for k, rv, n in afecta[:200]]}


def _v_bom(b):
    s = db()
    prods = set(s.execute(select(Product.code)).scalars())
    activos = [r for r in b.rows if not r.excluida]
    for r in activos:
        d = r.datos
        e, w = [], []
        for k, lbl in (("padre", "Artículo padre"), ("padre_desc", "Descripción padre"), ("componente", "Artículo componente"),
                       ("componente_desc", "Descripción componente"), ("almacen_comp", "Almacén componente")):
            if not _txt(d.get(k)):
                e.append(f"{lbl} vacío")
        for k, lbl in (("cantidad_bom", "Cantidad BOM"), ("cantidad", "Cantidad componente")):
            try:
                v = _num(d.get(k))
                if v is None or v <= 0:
                    e.append(f"{lbl} debe ser > 0")
            except ValueError as ex:
                e.append(f"{lbl}: {ex}")
        if _txt(d.get("padre")) == _txt(d.get("componente")) and _txt(d.get("padre")):
            e.append("El componente es igual al artículo padre")
        if _txt(d.get("orden")):
            try:
                int(float(d.get("orden")))
            except (TypeError, ValueError):
                e.append("Orden no numérico")
        if _txt(d.get("padre")) and _txt(d.get("padre")) not in prods:
            w.append("Producto padre no está en el catálogo (se creará)")
        if _txt(d.get("componente")) and _txt(d.get("componente")) not in prods:
            w.append("Componente no está en el catálogo (se creará)")
        pres, _ = parse_presentation(_txt(d.get("padre_desc")))
        if not pres:
            w.append("No se identificó la presentación en la descripción del padre")
        r.errores, r.advertencias = e, w
    _dup_check(activos, lambda d: (_txt(d["padre"]), _txt(d["componente"])), "padre/componente")
    padres = {_txt(r.datos.get("padre")) for r in activos}
    prev = s.execute(select(BOMVersion).where(BOMVersion.activa.is_(True))).scalars().first()
    diff = {}
    if prev:
        old = {(l.padre, l.componente): l.cantidad for l in prev.lines}
        new = {}
        for r in activos:
            if not r.errores:
                new[(_txt(r.datos["padre"]), _txt(r.datos["componente"]))] = _num(r.datos["cantidad"])
        diff = {"version_anterior": prev.version,
                "componentes_agregados": len([k for k in new if k not in old]),
                "componentes_eliminados": len([k for k in old if k not in new]),
                "cantidades_modificadas": len([k for k in new if k in old and abs(old[k] - new[k]) > 1e-12])}
    b.resumen = {"productos_padre": len(padres), "comparacion": diff}


def _v_ov(b):
    s = db()
    prods = set(s.execute(select(Product.code)).scalars())
    activos = [r for r in b.rows if not r.excluida]
    for r in activos:
        d = r.datos
        e, w = [], []
        if not _txt(d.get("numero")):
            e.append("Número de documento vacío")
        if not _txt(d.get("ruc")):
            e.append("RUC vacío")
        if not _txt(d.get("producto")):
            e.append("Código de producto vacío")
        try:
            if _date(d.get("fecha_compromiso")) is None:
                e.append("Fecha de vencimiento (comprometida) vacía")
        except ValueError as ex:
            e.append(str(ex))
        try:
            q = _num(d.get("solicitado"))
            if q is None or q <= 0:
                e.append("Cantidad solicitada debe ser > 0")
        except ValueError as ex:
            e.append(f"Solicitado: {ex}")
        try:
            _num(d.get("precio"))
            _num(d.get("entregado"))
        except ValueError as ex:
            e.append(str(ex))
        if (_txt(d.get("estado")) or "").lower() == "cerrado":
            w.append("OV cerrada en SAP: no se importará")
        if _txt(d.get("producto")) and _txt(d.get("producto")) not in prods:
            w.append("Producto no está en el catálogo (se creará con la descripción)")
        existing = order_by_number(_txt(d.get("numero")))  # V10: también por el número que SAP le asignó
        if existing is not None:
            w.append(f"La OV ya existe (estado {existing.estado}): se aplicarán cambios como modificación")
        r.errores, r.advertencias = e, w
    rep = Counter((_txt(r.datos.get("numero")), _txt(r.datos.get("producto"))) for r in activos)
    for r in activos:
        if rep[(_txt(r.datos.get("numero")), _txt(r.datos.get("producto")))] > 1:
            r.advertencias = r.advertencias + ["Producto repetido en la misma OV: las cantidades se consolidarán en una línea"]
    b.resumen = {"ovs": len({_txt(r.datos.get('numero')) for r in activos})}


def _v_liq(b):
    s = db()
    prods = set(s.execute(select(Product.code)).scalars())
    existentes = set(s.execute(select(Liquidation.numero_documento, Liquidation.lote)).all())
    por_doc = Counter(_txt(r.datos.get("numero")) for r in b.rows if not r.excluida)
    activos = [r for r in b.rows if not r.excluida]
    # Q9 (13-oct-2026): si un documento trae varios lotes, la cantidad del documento se reparte entre ellos.
    grupos = defaultdict(list)
    for r in activos:
        if _txt(r.datos.get("numero")):
            grupos[_txt(r.datos.get("numero"))].append(r)
    for num, rs in grupos.items():
        if len(rs) < 2 or any("completada_doc" in r.datos or r.datos.get("entrada_sap") for r in rs):
            continue
        try:
            qs = [_num(r.datos.get("completada")) for r in rs]
        except ValueError:
            continue
        if any(q is None for q in qs) or max(qs) - min(qs) > 1e-9:
            continue  # el archivo ya trae cantidades distintas por lote
        total = qs[0]
        base = int(total // len(rs)) if float(total).is_integer() else round(total / len(rs), 3)
        partes = [base] * len(rs)
        partes[-1] = round(total - base * (len(rs) - 1), 3)
        for r, q in zip(rs, partes):
            d = dict(r.datos)
            d["completada_doc"] = total
            d["completada"] = q
            r.datos = d
    for r in activos:
        d = r.datos
        e, w = [], []
        num = _txt(d.get("numero"))
        if not num:
            e.append("Número de documento vacío")
        elif (num, _txt(d.get("lote"))) in existentes:
            w.append("Liquidación ya registrada en el módulo: no se duplica; se compara con SAP (conciliación)")
        if num and por_doc[num] > 1 and d.get("entrada_sap"):
            pass  # de SAP: cada lote con su cantidad real
        elif num and por_doc[num] > 1:
            tot = d.get("completada_doc")
            if tot is not None:
                suma = sum(_num(x.datos.get("completada")) or 0 for x in grupos[num])
                w.append(f"Documento con {por_doc[num]} lotes: la cantidad del documento ({tot:g}) se repartió entre los lotes "
                         f"en partes iguales (Q9). Si el reparto real es otro, corrija la cantidad de cada fila.")
                if abs(suma - float(tot)) > 1e-6:
                    e.append(f"La suma de los lotes ({suma:g}) no coincide con la cantidad del documento ({tot:g})")
            else:
                w.append("Documento con varios lotes y cantidades distintas por lote: se toman como vienen")
        if _txt(d.get("producto")) not in prods:
            e.append("Producto no existe en el catálogo")
        if not _txt(d.get("lote")):
            e.append("Lote vacío")
        elif not re.match(r"^[A-Za-z0-9/\-]+$", _txt(d.get("lote"))):
            w.append(f"Lote con caracteres inusuales: '{_txt(d.get('lote'))}' (verifique)")
        try:
            q = _num(d.get("completada"))
            if q is None or q < 0:
                e.append("Cantidad completada inválida")
            pl = _num(d.get("planificada"))
            if pl is not None and q is not None and abs(pl - q) > 1e-9:
                w.append(f"Completada ({q:g}) distinta de planificada ({pl:g})")
        except ValueError as ex:
            e.append(str(ex))
        for k in ("fecha", "fecha_fab", "fecha_venc"):
            try:
                _date(d.get(k))
            except ValueError as ex:
                e.append(f"{k}: {ex}")
        r.errores, r.advertencias = e, w
    _dup_check(activos, lambda d: (_txt(d["numero"]), _txt(d["lote"])), "documento/lote")
    b.resumen = {}


def _v_prod(b):
    activos = [r for r in b.rows if not r.excluida]
    for r in activos:
        d = r.datos
        e, w = [], []
        if not _txt(d.get("codigo")):
            e.append("Código vacío")
        if not _txt(d.get("descripcion")):
            e.append("Descripción vacía")
        try:
            _num(d.get("ppb"))
        except ValueError as ex:
            e.append(f"PPB: {ex}")
        if _txt(d.get("tipo")) and _txt(d.get("tipo")) not in ("PT", "GR", "MP"):
            w.append(f"TIPO '{_txt(d.get('tipo'))}' no reconocido")
        r.errores, r.advertencias = e, w
    _dup_check(activos, lambda d: (_txt(d["codigo"]),), "código")
    b.resumen = {}


def _v_salidas(b):
    s = db()
    ya = _sales_keys(s)
    activos = [r for r in b.rows if not r.excluida]
    for r in activos:
        d = r.datos
        e, w = [], []
        if not _txt(d.get("producto")):
            w.append("Línea sin código de producto (servicio/nota): se omitirá")
        try:
            if _num(d.get("cantidad")) is None:
                e.append("Cantidad vacía")
        except ValueError as ex:
            e.append(str(ex))
        try:
            if _date(d.get("fecha")) is None:
                e.append("Fecha vacía")
        except ValueError as ex:
            e.append(str(ex))
        if _txt(d.get("documento")) and _sales_key(d) in ya:
            w.append("Fila ya cargada en una carga anterior (documento/producto/fecha/cantidad): se omitirá")
        r.errores, r.advertencias = e, w
    b.resumen = {}


# ------------------------------- edición ----------------------------------
def edit_row(b, row, user, nuevos):
    if b.estado in ("CONFIRMADO", "DESCARTADO"):
        raise BusinessError("La carga ya fue cerrada.")
    if b.user_id != user.id and not has_perm(user, SPECS[b.tipo]["confirm_perm"]):
        raise BusinessError("Solo quien carga (o quien autoriza) puede corregir.")
    antes = dict(row.datos)
    datos = dict(row.datos)
    for k, v in nuevos.items():
        if k in SPECS[b.tipo]["cols"]:
            datos[k] = v.strip() if isinstance(v, str) else v
    row.datos = datos
    row.editada = True
    validate_batch(b)
    audit(user, "CARGA_FILA_CORREGIDA", "UploadBatch", b.id, {"fila": row.fila, "antes": antes, "despues": datos})


def exclude_row(b, row, user, motivo, excluir=True):
    if b.estado in ("CONFIRMADO", "DESCARTADO"):
        raise BusinessError("La carga ya fue cerrada.")
    if excluir and not motivo.strip():
        raise BusinessError("Indique el motivo de exclusión.")
    row.excluida = excluir
    row.motivo_exclusion = motivo if excluir else ""
    validate_batch(b)
    audit(user, "CARGA_FILA_EXCLUIDA" if excluir else "CARGA_FILA_INCLUIDA", "UploadBatch", b.id,
          {"fila": row.fila, "motivo": motivo})


def include_row(b, row, user, motivo):
    """V30: incluye la fila tal como viene, sin editarla, con motivo: una fila excluida vuelve a la carga y una fila con
    observaciones se acepta (sus errores pasan a advertencias). Las filas sin un dato obligatorio se deben corregir."""
    from ..models import now
    if b.estado in ("CONFIRMADO", "DESCARTADO"):
        raise BusinessError("La carga ya fue cerrada.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo para incluir la fila.")
    row.excluida = False
    row.motivo_exclusion = ""
    row.inclusion = {"motivo": motivo.strip()[:250], "user": user.nombre, "ts": now().isoformat(timespec="minutes")}
    validate_batch(b)
    audit(user, "CARGA_FILA_INCLUIDA", "UploadBatch", b.id, {"fila": row.fila, "motivo": motivo.strip(),
                                                              "observaciones": list(row.advertencias)})
    if row.errores:
        raise BusinessError("; ".join(row.errores))


def exclude_errors(b, user, motivo):
    """V15: excluye de una vez todas las filas con error (p. ej. RUC inválidos o cuentas internas de SAP), con motivo."""
    if b.estado in ("CONFIRMADO", "DESCARTADO"):
        raise BusinessError("La carga ya fue cerrada.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo de exclusión.")
    validate_batch(b)
    filas = [r for r in b.rows if not r.excluida and r.errores]
    for r in filas:
        r.excluida, r.motivo_exclusion = True, motivo.strip()
    validate_batch(b)
    audit(user, "CARGA_FILAS_CON_ERROR_EXCLUIDAS", "UploadBatch", b.id, {"filas": [r.fila for r in filas], "motivo": motivo})
    return len(filas)


def discard(b, user):
    if b.estado == "CONFIRMADO":
        raise BusinessError("La carga ya fue confirmada.")
    b.estado = "DESCARTADO"
    audit(user, "CARGA_DESCARTADA", "UploadBatch", b.id)


# ------------------------------- confirmación -----------------------------
MOTIVO_SAP = "Dato traído de SAP tal cual; queda registrado para auditoría (se corrige en SAP)"


def incluir_tal_cual_sap(b):
    """V120: las filas de SAP con un dato observado no se dejan fuera ni se cambian: se incluyen tal como vienen (sus
    observaciones quedan como advertencias de la carga, para auditoría). Solo una fila sin sus datos clave no se puede
    cargar; esa queda registrada como excluida con su motivo."""
    validate_batch(b)
    for r in b.rows:
        if r.errores and not r.excluida and not r.inclusion:
            r.inclusion = {"user": "SAP", "motivo": MOTIVO_SAP}
    validate_batch(b)
    malas_ov = {str(r.datos.get("numero") or "") for r in b.rows if r.errores and not r.excluida} if b.tipo == "OV" else set()
    for r in b.rows:
        if r.excluida:
            continue
        if b.tipo == "OV" and str(r.datos.get("numero") or "") in malas_ov:
            # una OV con una línea sin sus datos clave no se carga a medias: se deja fuera completa (registrada)
            r.excluida = True
            r.motivo_exclusion = ("OV con error al traer de SAP (falta un dato clave): " + "; ".join(sorted(
                {e for x in b.rows if str(x.datos.get("numero") or "") == str(r.datos.get("numero") or "")
                 for e in (x.errores or [])})))[:250]
        elif r.errores:
            r.excluida = True
            r.motivo_exclusion = ("No se pudo cargar desde SAP (falta un dato clave): " + "; ".join(r.errores))[:250]
    validate_batch(b)


def confirm(b, user, opciones=None, desde_sap=False):
    """desde_sap (V120): la carga la trajo la integración con SAP (no un archivo subido por una persona): se aplica sin
    la doble revisión de un área, porque SAP es la fuente; queda registrado que se aplicó automáticamente."""
    spec = SPECS[b.tipo]
    if not desde_sap and not has_perm(user, spec["confirm_perm"]):
        from ..models import Role
        nombres = [r.nombre for r in db().execute(select(Role).where(Role.code.in_(autorizadores(b.tipo)))).scalars()]
        raise BusinessError("Su perfil puede subir esta carga pero no autorizarla (control de doble revisión). La autoriza: "
                            + (", ".join(sorted(nombres)) or "nadie configurado") + ". Ya se les avisó con una alerta.")
    if b.estado == "CONFIRMADO":
        raise BusinessError("La carga ya fue confirmada.")
    if b.estado == "DESCARTADO":
        raise BusinessError("La carga fue descartada.")
    if desde_sap:
        incluir_tal_cual_sap(b)
    validate_batch(b)
    if b.estado == "VALIDADO_CON_ERRORES":
        raise BusinessError("Corrija o excluya las filas con error antes de autorizar la carga.")
    opciones = opciones or {}
    b.opciones = opciones
    # la carga masiva queda trazada por sus filas (UploadRow) y por CARGA_CONFIRMADA; no se audita registro por registro
    db().info["carga_masiva"] = b.id
    fn = {"STOCK": _c_stock, "BOM": _c_bom, "OV": _c_ov, "LIQUIDACION": _c_liq, "PRODUCTOS": _c_prod,
          "PRECIOS": _c_precios, "PRECIOS_GRANEL": _c_precios, "CLIENTES_CONDICIONES": _c_condiciones,
          "COSTOS": _c_costos, "MERCADO": _c_mercado, "CLIENTES": _c_clientes,
          "SALIDAS": _c_salidas, "DESPACHOS": _c_despachos}[b.tipo]
    try:
        if desde_sap and any((r.inclusion or {}).get("motivo") == MOTIVO_SAP for r in b.rows if not r.excluida):
            # V120: si alguna fila incluida tal cual no se puede guardar, se reintenta sin esas filas (quedan
            # registradas con su motivo) para que el resto de lo que trae SAP se aplique igual
            sp = db().begin_nested()
            try:
                result = fn(b, user, opciones)
                db().flush()
                sp.commit()
            except Exception as ex:  # noqa: BLE001 - un dato observado de SAP no debe frenar toda la carga
                sp.rollback()
                for r in b.rows:
                    if not r.excluida and (r.inclusion or {}).get("motivo") == MOTIVO_SAP:
                        r.excluida = True
                        r.motivo_exclusion = (f"No se pudo guardar el dato de SAP ({str(ex)[:120]}): "
                                              + "; ".join(r.advertencias or []))[:250]
                result = fn(b, user, opciones)
                db().flush()
        else:
            result = fn(b, user, opciones)
            db().flush()
    finally:
        db().info.pop("carga_masiva", None)
    b.estado = "CONFIRMADO"
    b.confirmado_ts = now()
    b.confirmado_por = user.id
    res = dict(b.resumen or {})
    res["resultado"] = result
    b.resumen = res
    audit(user, "CARGA_CONFIRMADA", "UploadBatch", b.id, {"tipo": b.tipo, "resultado": result})
    if b.tipo == "STOCK":
        corr = res.get("editadas", 0) + res.get("excluidas", 0)
        if corr or res.get("lotes_modificados") or res.get("reservas_afectadas") or res.get("lotes_ausentes_quedaran_en_0") \
                or (res.get("resultado") or {}).get("advertencias"):
            alerts.emit("STOCK_CARGA_DIFERENCIAS", f"Carga de stock #{b.id} confirmada con diferencias/correcciones",
                        f"Archivo {b.archivo}. Filas corregidas {res.get('editadas', 0)}, excluidas {res.get('excluidas', 0)}, "
                        f"con advertencia {res.get('con_advertencia', 0)}; lotes modificados {res.get('lotes_modificados', 0)}, "
                        f"ausentes {res.get('lotes_ausentes_quedaran_en_0', 0)}, reservas afectadas {res.get('reservas_afectadas', 0)}.",
                        "UploadBatch", b.id, creado_por=user)
    return result


def _ensure_product(code, desc, tipo=None, um=None, peso=None):
    s = db()
    p = s.get(Product, code)
    if p is None:
        pres, kg = parse_presentation(desc)
        p = Product(code=code, descripcion=desc or code, tipo=tipo or "", presentacion=pres,
                    peso_kg=peso if peso is not None else kg, producto_base=product_base(desc), um=um or "UNIDAD",
                    origen="CARGA")
        s.add(p)
        s.flush()
    return p


def _ensure_wh(code):
    s = db()
    w = s.get(Warehouse, code)
    if w is None:
        from ..catalogs import VIRTUALES
        from .core import wh_in
        virtual = wh_in(code, VIRTUALES)
        w = Warehouse(code=code, nombre=code, uso="VIRTUAL" if virtual else "OTRO", prioridad=95 if virtual else 99,
                      reservable=False, habilitado=False,
                      observacion="Almacén virtual (Q5), creado desde carga SAP; no habilitado." if virtual
                      else "Creado desde carga SAP; no habilitado: habilítelo en Configuración para cargar su stock.")
        s.add(w)
        s.flush()
    return w


def _date_o_nada(v):
    """V120: la fecha tal como viene de SAP, aunque esté fuera del rango habitual (p. ej. un año mal digitado): se carga
    igual y queda registrada como observación en la carga. Solo si no es una fecha, queda vacía."""
    try:
        return _date(v)
    except ValueError:
        s = str(v).strip()
        if len(s) == 8 and s.isdigit():
            s = f"{s[:4]}-{s[4:6]}-{s[6:]}"
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y"):
            try:
                return datetime.strptime(s[:10] if fmt == "%Y-%m-%d" else s, fmt).date()
            except ValueError:
                continue
        return None


def _c_stock(b, user, opciones):
    from .stock import _release, evaluate_order, reevaluate_pending, reserved_qty, ORDEN_ESTADOS_CERRADOS
    s = db()
    primera = s.execute(select(UploadBatch).where(UploadBatch.tipo == "STOCK", UploadBatch.estado == "CONFIRMADO")).first() is None
    estado_nuevo = "DISPONIBLE" if primera else (param("estado_lote_nuevo_carga", "DISPONIBLE") or "DISPONIBLE")
    verif = bool(param("carga_autorizada_verifica", True))
    sap = defaultdict(float)
    meta = {}
    variantes = {}  # V240: (artículo, lote, almacén) → {(FP, FV): cantidad}
    # V120: un lote cuya fila de SAP se excluyó (dato que no se pudo leer) conserva lo que tenía en el módulo: no se pone
    # en 0 ni se cuenta como diferencia; queda registrado en la carga
    excluidos = {(_txt(r.datos.get("articulo")), _txt(r.datos.get("lote")) or "SIN LOTE", _txt(r.datos.get("almacen")))
                 for r in b.rows if r.excluida}
    for r in b.rows:
        if r.excluida:
            continue
        d = r.datos
        k = (_txt(d["articulo"]), _txt(d.get("lote")) or "SIN LOTE", _txt(d["almacen"]))
        try:
            q = _num(d["cantidad"]) or 0
        except ValueError:  # V120: cantidad ilegible: ese lote conserva lo que tenía y la fila queda registrada
            excluidos.add(k)
            r.advertencias = list(r.advertencias or []) + ["Cantidad ilegible: el lote conserva la cantidad que tenía en el módulo"]
            continue
        sap[k] += q
        meta[k] = d
        var = variantes.setdefault(k, {})  # V240
        vk = (_date_o_nada(d.get("fecha_fab")), _date_o_nada(d.get("fecha_venc")))
        var[vk] = var.get(vk, 0.0) + q
    file_whs = {k[2] for k in sap}
    for code in file_whs:
        _ensure_wh(code)
    # ronda 23-oct-2026: solo se cargan los almacenes habilitados en Configuración
    habilitados = {w.code for w in s.execute(select(Warehouse).where(Warehouse.code.in_(file_whs))).scalars() if w.habilitado}
    omitidos = sorted(file_whs - habilitados)
    sap = defaultdict(float, {k: v for k, v in sap.items() if k[2] in habilitados})
    meta = {k: v for k, v in meta.items() if k[2] in habilitados}
    file_whs = habilitados
    for k, d in meta.items():
        _ensure_product(k[0], _txt(d.get("descripcion")))
    segs = defaultdict(list)
    for lot in s.execute(select(StockLot).where(StockLot.warehouse_code.in_(file_whs))).scalars():
        if (lot.product_code, lot.lote, lot.warehouse_code) in excluidos:
            continue  # V120
        if lot.estado == "POR_LIQUIDAR":  # V177: lo anotado del sticker no es de SAP: se une al lote cuando SAP lo traiga
            continue
        segs[(lot.product_code, lot.lote, lot.warehouse_code)].append(lot)
    diferencias = 0
    if not primera:  # marcha blanca: lo que el módulo tiene por lote frente a SAP (la carga inicial no se compara)
        from .conciliation import Collector
        conc = Collector(b, user)
        for k in sorted(set(sap) | set(segs)):
            modulo = sum(l.cantidad for l in segs.get(k, []))
            if abs(sap.get(k, 0.0) - modulo) > 1e-9:
                conc.add("STOCK", f"{k[0]} · {k[1]}", "Cantidad", sap.get(k, 0.0), modulo,
                         "No figura en SAP" if k not in sap else ("No figura en el módulo" if not segs.get(k) else ""),
                         product_code=k[0], lote=k[1], almacen=k[2])
        diferencias = conc.close()
    afectadas = set()
    nuevos = actualizados = puestos_cero = 0
    advertencias = []
    # V156: un lote con una fila excluida que ya existe en el módulo conserva lo que tenía (V120): no se crea otro lote
    # con la cantidad de la fila que quedó (antes se duplicaba como «Pendiente de revisión»)
    ya_existen = {k for k in excluidos if k in sap and s.execute(select(StockLot.id).where(
        StockLot.product_code == k[0], StockLot.lote == k[1], StockLot.warehouse_code == k[2])).first()}
    for k in set(sap) | set(segs):
        if k in ya_existen:
            continue
        total = sap.get(k, 0.0)
        lots = segs.get(k, [])
        otros = sum(l.cantidad for l in lots if l.estado != "DISPONIBLE")
        disp = next((l for l in lots if l.estado == "DISPONIBLE"), None)
        objetivo = total - otros
        if objetivo < -1e-9:
            # V119: «el stock no está actualizado»: SAP tiene menos de lo que el módulo guarda en otros estados (en
            # fumigación, pendiente de revisión, observado…). Antes esas partes quedaban como estaban y el módulo
            # mostraba más que SAP; ahora se ajustan a lo que dice SAP (conservan su estado) y queda registrado.
            queda = max(total, 0.0)
            for l in sorted((x for x in lots if x.estado != "DISPONIBLE"), key=lambda x: x.id):
                nueva = min(l.cantidad, queda)
                if abs(nueva - l.cantidad) > 1e-9:
                    advertencias.append(f"{k}: {l.estado} {l.cantidad:g} → {nueva:g} (SAP {total:g})")
                    audit(user, "STOCK_SEGMENTO_AJUSTADO_SAP", "StockLot", l.id,
                          {"lote": k[1], "almacen": k[2], "estado": l.estado, "antes": l.cantidad, "despues": nueva,
                           "sap": total, "carga": b.id})
                    l.cantidad = nueva
                queda -= nueva
            objetivo = 0
        d = meta.get(k, {})
        if disp is None and not lots and total > 0:
            lot = StockLot(product_code=k[0], lote=k[1], warehouse_code=k[2], cantidad=total, estado=estado_nuevo,
                           fecha_venc=_date_o_nada(d.get("fecha_venc")), fecha_fab=_date_o_nada(d.get("fecha_fab")),
                           fecha_admision=_date_o_nada(d.get("fecha_admision")), verificado=verif,
                           fecha_verificacion=now() if verif else None, origen="CARGA_SAP", upload_id=b.id)
            s.add(lot)
            _poner_variantes(lot, variantes.get(k))
            nuevos += 1
            continue
        if disp is None:
            if objetivo > 1e-9:
                disp = StockLot(product_code=k[0], lote=k[1], warehouse_code=k[2], cantidad=0, estado="DISPONIBLE",
                                fecha_venc=_date_o_nada(d.get("fecha_venc")) or (lots[0].fecha_venc if lots else None),
                                fecha_fab=_date_o_nada(d.get("fecha_fab")), verificado=verif, origen="CARGA_SAP", upload_id=b.id)
                s.add(disp)
            else:
                continue
        if abs(disp.cantidad - objetivo) > 1e-9:
            actualizados += 1
            if objetivo <= 1e-9:
                puestos_cero += 1
        disp.cantidad = objetivo
        disp.cantidad_verificada = None  # la carga autorizada reemplaza la verificación previa
        disp.verificado = verif or disp.verificado
        if verif:
            disp.fecha_verificacion = now()
        if d:
            disp.fecha_venc = _date_o_nada(d.get("fecha_venc")) or disp.fecha_venc
            disp.fecha_fab = _date_o_nada(d.get("fecha_fab")) or disp.fecha_fab
            disp.fecha_admision = _date_o_nada(d.get("fecha_admision")) or disp.fecha_admision
        _poner_variantes(disp, variantes.get(k))  # V253: sin filas en el archivo, ya no quedan variantes viejas
        disp.upload_id = b.id
        s.flush()
        exceso = reserved_qty(disp) - disp.cantidad
        if exceso > 1e-9:
            for res in sorted([r for r in disp.reservations if r.estado == "ACTIVA"], key=lambda r: r.id, reverse=True):
                if exceso <= 1e-9:
                    break
                afectadas.add(res.line.order)
                if res.cantidad <= exceso + 1e-9:
                    exceso -= res.cantidad
                    _release(res, f"Carga de stock #{b.id} redujo el lote")
                else:
                    res.cantidad -= exceso
                    exceso = 0
    s.flush()
    from .lote_por_liquidar import al_cargar_stock  # V177: el lote anotado del sticker que SAP ya trae
    liquidados = al_cargar_stock(b, user, file_whs)
    for o in afectadas:
        alerts.emit("RESERVA_AFECTADA", f"Reserva reducida en OV {o.numero} por carga de stock #{b.id}",
                    "El stock cargado es menor a lo reservado; se reevalúa la OV.", "SalesOrder", o.id, creado_por=user)
        if o.estado not in ORDEN_ESTADOS_CERRADOS:
            evaluate_order(o, user, "REEVALUACION")
    reev = reevaluate_pending(user) if param("reevaluar_tras_carga", True) else 0
    if omitidos:
        advertencias.insert(0, "Almacenes no habilitados en Configuración (no se cargaron): " + ", ".join(omitidos))
    return {"lotes_nuevos": nuevos, "lotes_actualizados": actualizados, "puestos_en_cero": puestos_cero,
            "ov_afectadas": len(afectadas), "ov_reevaluadas": reev, "advertencias": advertencias[:50],
            "base_inicial": primera, "diferencias_sap": diferencias, "lotes_del_sticker_liquidados": liquidados}


def _hora_sap(o, d):
    """V243: fecha y hora en que Comercial creó la OV en SAP (DocDate + DocTime: «15:29:00», «15:29» o «1529»)."""
    h = _txt(d.get("hora_creacion")).replace(".", ":")
    f = o.fecha_emision
    if not h or f is None or o.sap_creado_ts is not None:
        return
    import re as _re
    m = _re.match(r"^(\d{1,2}):?(\d{2})(?::?(\d{2}))?", h)
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return
    o.sap_creado_ts = datetime.combine(f, datetime.min.time()).replace(hour=int(m.group(1)), minute=int(m.group(2)))


def _poner_variantes(lot, var):
    """V240: «hay productos registrados con el mismo lote pero con fecha de producción y vencimiento diferente… si trae
    SAP debe mostrarse para que puedan picar con normalidad»: la cantidad ya va sumada en el lote; con más de una FP/FV
    quedan sus variantes. El lote toma la FV más lejana: una variante por vencer no bloquea a las demás (al picar, la
    variante vencida se rechaza sola)."""
    if not var or len(var) < 2:
        lot.variantes = []
        return
    filas = sorted(var.items(), key=lambda x: (x[0][1] or date.max, x[0][0] or date.max))
    lot.variantes = [{"fp": fp.isoformat() if fp else "", "fv": fv.isoformat() if fv else "", "cantidad": round(q, 6)}
                     for (fp, fv), q in filas]
    con_fv = [x for x in filas if x[0][1]]  # la FV más lejana entre las que traen FV
    (fp0, fv0), _ = (con_fv or filas)[-1]
    lot.fecha_fab, lot.fecha_venc = fp0 or lot.fecha_fab, fv0 or lot.fecha_venc


def _c_bom(b, user, opciones):
    s = db()
    incl = opciones.get("incluye_merma", "NO_VERIFICADO")
    if incl not in ("SI", "NO", "NO_VERIFICADO"):
        raise BusinessError("Indique si el Excel ya incluye merma (SI / NO / NO_VERIFICADO).")
    prev = s.execute(select(BOMVersion).where(BOMVersion.activa.is_(True))).scalars().first()
    last = s.execute(select(BOMVersion).order_by(BOMVersion.version.desc())).scalars().first()
    v = BOMVersion(version=(last.version + 1) if last else 1, archivo=b.archivo, upload_id=b.id, user_id=user.id,
                   incluye_merma=incl, cambios=(b.resumen or {}).get("comparacion", {}))
    for r in b.rows:
        if r.excluida:
            continue
        d = r.datos
        pc = _txt(d["padre"])
        p = _ensure_product(pc, _txt(d["padre_desc"]))
        pres, kg = parse_presentation(_txt(d["padre_desc"]))
        if not p.presentacion and pres:
            p.presentacion = pres
        if p.peso_kg is None and kg:
            p.peso_kg = kg
        _ensure_product(_txt(d["componente"]), _txt(d["componente_desc"]))
        orden = d.get("orden")
        v.lines.append(BOMLine(padre=pc, padre_desc=_txt(d["padre_desc"]), tipo_bom=_txt(d.get("tipo_bom")) or "P",
                               cantidad_bom=_num(d["cantidad_bom"]) or 1, almacen_pt=_txt(d.get("almacen_pt")),
                               orden=int(float(orden)) if _txt(orden) else None, componente=_txt(d["componente"]),
                               componente_desc=_txt(d["componente_desc"]), cantidad=_num(d["cantidad"]),
                               almacen_comp=_txt(d["almacen_comp"]), um=_txt(d.get("um")), metodo_emision=_txt(d.get("metodo"))))
    if prev:
        prev.activa = False
    s.add(v)
    s.flush()
    return {"version": v.version, "lineas": len(v.lines), "incluye_merma": incl,
            "version_anterior": prev.version if prev else None}


def _c_ov(b, user, opciones):
    from .conciliation import Collector
    from .orders import _apply_changes, create_order
    from .stock import ORDEN_ESTADOS_CERRADOS
    s = db()
    alertar = (param("conciliacion_ov_modo", "ALERTAR") or "ALERTAR") == "ALERTAR"
    conc = Collector(b, user)
    grupos = defaultdict(list)
    cerradas_sap = set()
    for r in b.rows:
        if r.excluida:
            continue
        if (_txt(r.datos.get("estado")) or "").lower() == "cerrado":
            cerradas_sap.add(_txt(r.datos["numero"]))
            continue
        grupos[_txt(r.datos["numero"])].append(r.datos)
    creadas = modificadas = sin_cambio = solicitudes = 0
    errores = []
    for numero, items in grupos.items():
        d0 = items[0]
        # V16: el cliente se busca primero por su código de SAP (CardCode) y luego por el RUC/documento
        cod = _txt(d0.get("codigo_cliente"))
        c = s.execute(select(Customer).where(Customer.codigo_sap == cod)).scalars().first() if cod else None
        c = c or s.execute(select(Customer).where(Customer.ruc == _txt(d0["ruc"])[:20])).scalars().first()
        if c is None:
            c = Customer(ruc=_txt(d0["ruc"])[:20], nombre=_txt(d0["cliente"])[:200], grupo=_txt(d0.get("grupo"))[:60],
                         direccion=_txt(d0.get("direccion"))[:250], distrito=_txt(d0.get("distrito"))[:80],
                         provincia=_txt(d0.get("provincia"))[:80], codigo_sap=cod[:30],
                         condicion_estado="APROBADA")  # cliente de SAP: condición aprobada
            s.add(c)
            s.flush()
        cons = {}
        for d in items:
            um = "KILOGRAMO" if _txt(d.get("um")).upper().startswith("KILO") else "UNIDAD"
            tipo = _txt(d.get("tipo"))
            _ensure_product(_txt(d["producto"])[:30], _txt(d.get("descripcion"))[:200], tipo if tipo in ("PT", "GR", "MP") else None,
                            um, _num(d.get("peso")))
            ln = cons.setdefault(_txt(d["producto"]), {"product_code": _txt(d["producto"]), "cantidad": 0.0,
                                                        "precio_unitario": _num(d.get("precio")) or 0,
                                                        "descuento": 0.0, "tax_code": _txt(d.get("tax_code")).upper()})
            ln["cantidad"] += (_num(d["solicitado"]) or 0) - (_num(d.get("entregado")) or 0)
            ln["descuento"] += _num(d.get("descuento")) or 0
        o = order_by_number(numero)
        clase = "SERVICIO" if _txt(d0.get("clase")).upper() == "SERVICIO" else "VENTA"
        if o is not None:
            if (o.clase or "VENTA") != clase:
                o.clase = clase
            com = _txt(d0.get("comentarios"))  # V137: el comentario de la OV en SAP (campamento, picado por partes…)
            if com and com != (o.comentarios or "") and not com.startswith(f"OV {o.numero} del módulo"):
                o.comentarios = com
            # V29: lo acreditado por notas de crédito ya no se despacha; SAP sigue mostrándolo pendiente en la OV
            # (la nota se hace sobre la factura). Se descuenta solo lo que SAP aún no refleja, para no restarlo dos veces.
            from .notas_credito_ov import aplicadas_por_ov
            ncs = aplicadas_por_ov(o.numero)
            if o.sap_docnum and o.sap_docnum != o.numero:
                for k, v in aplicadas_por_ov(o.sap_docnum).items():
                    ncs[k] = ncs.get(k, 0) + v
            act = {l.product_code: l.cantidad for l in o.lines if l.activa}
            for code, q in ncs.items():
                if code in cons and q > 1e-9:
                    cons[code]["cantidad"] -= min(q, max(cons[code]["cantidad"] - act.get(code, 0.0), 0.0))
        lines = [l for l in cons.values() if l["cantidad"] > 1e-9]
        if not lines:
            continue
        vend = s.execute(select(User).where(User.nombre == _txt(d0.get("vendedor")))).scalars().first()
        try:
            if o is None:
                o = create_order(user, numero, c.id, _date(d0["fecha_compromiso"]), lines, comentarios=_txt(d0.get("comentarios")),
                                 vendedor_id=vend.id if vend else None, fecha_emision=_date(d0.get("fecha_emision")),
                                 origen="CARGA_SAP", tipo_venta=_txt(d0.get("tipo_venta"))[:40],
                                 vendedor_nombre=_txt(d0.get("vendedor"))[:120])
                if not vend:
                    o.vendedor_nombre = _txt(d0.get("vendedor"))[:120]
                o.forma_pago = _txt(d0.get("forma_pago"))[:60]
                o.moneda = ((_txt(d0.get("moneda")) or "SOLES").upper())[:10]
                o.clase = clase
                _hora_sap(o, d0)
                creadas += 1
            else:
                _hora_sap(o, d0)
                actual = {l.product_code: l.cantidad for l in o.lines if l.activa}
                nuevo = {l["product_code"]: l["cantidad"] for l in lines}
                precios = {l.product_code: round(l.precio_unitario or 0, 6) for l in o.lines if l.activa}
                if actual == nuevo and o.fecha_compromiso == _date(d0["fecha_compromiso"]) and \
                        precios == {l["product_code"]: round(l["precio_unitario"] or 0, 6) for l in lines}:
                    sin_cambio += 1
                    continue
                cambios = {"fecha_compromiso": _date(d0["fecha_compromiso"]), "lines": lines}
                if alertar and actual != nuevo:
                    # V205: las cantidades y productos que Comercial cambia en SAP se aplican a la OV; con el picking
                    # iniciado, además, aviso rojo en el picking y alerta urgente (y siempre al reporte de cambios)
                    from .ov_cambios_sap import aplicar as _aplicar_sap
                    if _aplicar_sap(o, user, lines, _date(d0["fecha_compromiso"]), f"Carga de SAP {b.archivo}"):
                        modificadas += 1
                        continue
                if alertar:
                    if o.fecha_compromiso != _date(d0["fecha_compromiso"]):
                        conc.add("OV", numero, "Fecha comprometida", f"{_date(d0['fecha_compromiso']):%d/%m/%Y}",
                                 f"{o.fecha_compromiso:%d/%m/%Y}")
                    pm = {l["product_code"]: l for l in lines}
                    for code in sorted(set(actual) | set(nuevo)):
                        if abs(actual.get(code, 0) - nuevo.get(code, 0)) > 1e-9:
                            conc.add("OV", numero, "Cantidad pendiente", nuevo.get(code, 0), actual.get(code, 0),
                                     "Producto solo en SAP" if code not in actual else ("Producto solo en el módulo"
                                                                                       if code not in nuevo else ""),
                                     product_code=code)
                        elif code in pm and abs(precios.get(code, 0) - round(pm[code]["precio_unitario"] or 0, 6)) > 1e-9:
                            conc.add("OV", numero, "Precio unitario", pm[code]["precio_unitario"], precios.get(code),
                                     product_code=code)
                    if o.estado in ORDEN_ESTADOS_CERRADOS:
                        conc.add("OV", numero, "Estado", "Abierta con saldo pendiente", o.estado)
                    sin_cambio += 1
                    continue
                if has_perm(user, "ov.modificar"):
                    _apply_changes(o, user, cambios)
                    modificadas += 1
                else:
                    # IF §5: el Asistente de Ventas modifica solo con autorización (TO-BE: carga el consolidado de cambios)
                    from .orders import request_change
                    request_change(o, user, cambios, f"Actualización desde consolidado SAP ({b.archivo})")
                    solicitudes += 1
        except BusinessError as ex:
            errores.append(f"OV {numero}: {ex}")
    # V7: OV abierta en el módulo que SAP ya cerró (atendida). Si aún no entró a preparación se cierra como «Atendida
    # en SAP»: se liberan sus reservas y NO se descuenta stock aquí (la salida ya está en SAP y la próxima carga de stock
    # la refleja; descontar aquí la duplicaría). Si ya está en preparación o en ruta manda el módulo: queda como diferencia.
    cerradas_auto = 0
    # V30: la OV con factura de reserva aún por entregar sigue abierta en el módulo aunque SAP cierre la OV
    from .facturas_reserva import ov_con_reserva_pendiente
    con_reserva = ov_con_reserva_pendiente()
    if param("cerrar_ov_cerrada_en_sap", True):
        from .stock import release_order
        for o in s.execute(select(SalesOrder).where(or_(SalesOrder.numero.in_(cerradas_sap or {""}),
                                                        SalesOrder.sap_docnum.in_(cerradas_sap or {""})),
                                                    SalesOrder.estado.in_(("BORRADOR", "REGISTRADA", "EVALUADA", "BLOQUEADA")))).scalars():
            if o.numero in grupos or (o.sap_docnum and o.sap_docnum in grupos):
                continue
            if o.numero in con_reserva or (o.sap_docnum and o.sap_docnum in con_reserva):
                continue
            release_order(o, "OV atendida y cerrada en SAP")
            antes = o.estado
            o.estado = "CERRADA"
            o.motivo_detencion = f"Atendida en SAP (carga {b.archivo})"
            audit(user, "OV_CERRADA_EN_SAP", "SalesOrder", o.numero, {"estado_anterior": antes, "carga": b.archivo})
            cerradas_auto += 1
    if alertar:  # OV abiertas del módulo que SAP da por cerradas o que no figuran en la carga
        for o in s.execute(select(SalesOrder).where(SalesOrder.estado.notin_(ORDEN_ESTADOS_CERRADOS))).scalars():
            if o.numero in grupos or (o.regularizacion or {}) or o.origen == "RESERVA_SAP":  # V87: entrega de factura de reserva
                continue
            if o.numero in con_reserva or (o.sap_docnum and o.sap_docnum in con_reserva):
                continue  # V30: cerrada en SAP por la factura de reserva, con mercadería aún por entregar
            if o.numero in cerradas_sap:
                conc.add("OV", o.numero, "Estado", "Cerrada en SAP", o.estado,
                         "La OV ya está en preparación o en ruta en el módulo: revisar antes de cerrarla")
            else:
                conc.add("OV", o.numero, "Existencia", "No figura en la carga de SAP", o.estado,
                         "OV abierta en el módulo que no está en la exportación de SAP")
    return {"ov_creadas": creadas, "ov_modificadas": modificadas, "solicitudes_de_modificacion": solicitudes,
            "sin_cambio": sin_cambio, "ov_cerradas_en_sap": cerradas_auto, "ov_cerradas_omitidas": len(cerradas_sap), "errores": errores, "diferencias_sap": conc.close()}


def _v_condiciones(b):
    from .customer_conditions import norm_name, parse
    s = db()
    clientes = {norm_name(c.nombre) for c in s.execute(select(Customer)).scalars()}
    rucs = {c.ruc: c for c in s.execute(select(Customer)).scalars()}
    vistos = Counter()
    for r in b.rows:
        if norm_name(r.datos.get("cliente")) == "CLIENTE" and not r.excluida:  # encabezado repetido dentro de la hoja
            r.excluida = True
            r.motivo_exclusion = "Fila de encabezado repetida"
    activos = [r for r in b.rows if not r.excluida]
    for r in activos:
        vistos[norm_name(r.datos.get("cliente"))] += 1
    for r in activos:
        d = r.datos
        e, w = [], []
        nn = norm_name(d.get("cliente"))
        if not nn:
            e.append("Cliente vacío")
        elif vistos[nn] > 1:
            e.append("Cliente repetido en el archivo")
        ruc = _txt(d.get("ruc"))
        if ruc and not re.fullmatch(r"\d{11}", ruc):
            e.append(f"RUC inválido: '{ruc}' (11 dígitos)")
        elif ruc and ruc in rucs:
            if norm_name(rucs[ruc].nombre) != nn:
                w.append(f"El RUC corresponde a '{rucs[ruc].nombre}': se vincula por RUC")
        elif ruc:
            w.append("RUC sin cliente registrado: se vinculará cuando el cliente llegue en una OV")
        elif nn and nn not in clientes:
            w.append("Sin cliente registrado con ese nombre: la condición queda pendiente y se vinculará cuando el cliente "
                     "llegue en una OV (el archivo no trae RUC)")
        p = parse(d.get("lote"), d.get("vida"), d.get("penalidad"))
        if p["max_lotes_por_sku"] is None:
            e.append(f"Regla de lotes no reconocida: '{_txt(d.get('lote'))}'")
        if d.get("vida") and p["vida_util_meses"] is None:
            w.append(f"Vida útil no reconocida: '{_txt(d.get('vida'))}'")
        if d.get("penalidad") and not p["penalidad_tipos"]:
            w.append("Penalidad sin tipo reconocido (se guarda el texto)")
        r.errores, r.advertencias = e, w
    b.resumen = {"filas": len(activos), "vinculables": sum(1 for r in activos if norm_name(r.datos.get("cliente")) in clientes)}


def _c_condiciones(b, user, opciones):
    from ..models import CustomerCondition
    from .customer_conditions import link_all, norm_name, parse
    s = db()
    nuevos = act = 0
    for r in b.rows:
        if r.excluida:
            continue
        d = r.datos
        nn = norm_name(d.get("cliente"))
        ruc = _txt(d.get("ruc"))
        c = (s.execute(select(CustomerCondition).where(CustomerCondition.ruc == ruc)).scalars().first() if ruc else None) or \
            s.execute(select(CustomerCondition).where(CustomerCondition.nombre_norm == nn)).scalars().first()
        if c is None:
            c = CustomerCondition(nombre=_txt(d.get("cliente")), nombre_norm=nn)
            s.add(c)
            nuevos += 1
        else:
            act += 1
        p = parse(d.get("lote"), d.get("vida"), d.get("penalidad"))
        if ruc:
            if c.ruc != ruc:
                c.customer_id = None  # se vuelve a vincular por RUC
            c.ruc = ruc
        c.ejecutivo, c.canal_comercial, c.solicitud = _txt(d.get("ejecutivo")), _txt(d.get("canal")), _txt(d.get("solicitud"))
        c.lotes_texto, c.vida_util_texto, c.penalidades = _txt(d.get("lote")), _txt(d.get("vida")), _txt(d.get("penalidad"))
        c.max_lotes_por_sku, c.vida_util_meses = p["max_lotes_por_sku"], p["vida_util_meses"]
        c.penalidad_tipos, c.fill_rate_min_pct, c.origen = p["penalidad_tipos"], p["fill_rate_min_pct"], b.archivo
    s.flush()
    vinculados = link_all()
    return {"nuevos": nuevos, "actualizados": act, "vinculados": vinculados}


def _v_clientes(b):
    nombres = defaultdict(set)
    for r in b.rows:
        if not r.excluida:
            nombres[_txt(r.datos.get("ruc"))].add(_txt(r.datos.get("nombre")).upper())
    for r in b.rows:
        if r.excluida:
            continue
        d, e, w = r.datos, [], []
        ruc = _txt(d.get("ruc"))
        from .customers import PAISES_PERU, check_document
        if _txt(d.get("pais")).upper() not in PAISES_PERU:  # V16: cliente del extranjero
            try:
                check_document(ruc, "EXTRANJERO", _txt(d.get("pais")))
            except BusinessError as ex:
                e.append(str(ex))
        elif not ruc.isdigit() or len(ruc) not in (8, 11):
            e.append(f"RUC/DNI inválido: '{ruc}'")
        if len(nombres[ruc]) > 1:
            e.append("El mismo RUC aparece con nombres distintos")
        if _txt(d.get("correo")) and "@" not in _txt(d.get("correo")):
            w.append("Correo inválido: no se guardará")
        if _txt(d.get("dir_entrega")) and not (_txt(d.get("distrito_entrega")) or _txt(d.get("distrito"))):
            w.append("Dirección de entrega sin distrito: complétela en la ficha para calcular rutas")
        r.errores, r.advertencias = e, w
    b.resumen = {"filas": len([r for r in b.rows if not r.excluida])}


def _c_clientes(b, user, opciones):
    from ..models import CustomerSite
    s = db()
    nuevos = act = lugares = 0
    for r in b.rows:
        if r.excluida:
            continue
        d = r.datos
        ruc = _txt(d.get("ruc"))
        from .customers import PAISES_PERU
        extranjero = _txt(d.get("pais")).upper() not in PAISES_PERU
        if extranjero:
            ruc = ruc.upper()
        c = s.execute(select(Customer).where(Customer.ruc == ruc)).scalars().first()
        if c is None:
            c = Customer(ruc=ruc, nombre=_txt(d.get("nombre"))[:200], condicion_estado="APROBADA")  # cliente de SAP: condición aprobada
            s.add(c)
            nuevos += 1
        else:
            act += 1
        c.tipo_documento = "EXTRANJERO" if extranjero else ("DNI" if len(ruc) == 8 else "RUC")
        c.pais = _txt(d.get("pais")).upper()[:60] if extranjero else "PERÚ"
        for k, col in (("nombre", "nombre"), ("codigo_sap", "codigo"), ("grupo", "grupo"), ("direccion", "direccion"),
                       ("distrito", "distrito"), ("provincia", "provincia"), ("telefono", "telefono"), ("contacto", "contacto")):
            v = _txt(d.get(col))
            if v:
                setattr(c, k, v)
        if "@" in _txt(d.get("correo")):
            c.correo = _txt(d.get("correo"))
        s.flush()
        dire = _txt(d.get("dir_entrega"))
        if dire:
            nombre = _txt(d.get("lugar")) or dire[:60]
            existe = s.execute(select(CustomerSite).where(CustomerSite.customer_id == c.id,
                                                          CustomerSite.direccion == dire)).scalars().first()
            if existe is None:
                s.add(CustomerSite(customer_id=c.id, nombre=nombre, direccion=dire,
                                   distrito=_txt(d.get("distrito_entrega")) or _txt(d.get("distrito")),
                                   provincia=_txt(d.get("provincia_entrega")) or _txt(d.get("provincia"))))
                lugares += 1
    s.flush()
    from .customer_conditions import link_all
    return {"clientes_nuevos": nuevos, "clientes_actualizados": act, "lugares_de_entrega_nuevos": lugares,
            "condiciones_vinculadas": link_all()}


def _v_costos(b):
    prods = {p.code: p for p in db().execute(select(Product)).scalars()}
    vistos = Counter(_txt(r.datos.get("sku")).upper() for r in b.rows if not r.excluida)
    for r in b.rows:
        if r.excluida:
            continue
        d, e, w = r.datos, [], []
        sku = _txt(d.get("sku")).upper()
        try:
            c = _num(d.get("costo"))
            if c is None or c <= 0:
                e.append("Costo vacío o no positivo")
        except ValueError as ex:
            e.append(str(ex))
        u = (_txt(d.get("unidad")) or "").upper()
        if u and not (u.startswith("K") or u in ("UND", "UNIDAD", "NIU")):
            w.append(f"Unidad '{u}' no reconocida: se toma por unidad de venta")
        if vistos[sku] > 1:
            e.append("SKU repetido en el archivo")
        if sku and sku not in prods:
            w.append("SKU no está en el catálogo: el costo se guarda y se usará cuando exista el artículo")
        r.errores, r.advertencias = e, w
    b.resumen = {"filas": len([r for r in b.rows if not r.excluida])}


def _c_costos(b, user, opciones):
    from .costs import check_market_alerts, replace_costs
    items = []
    for r in b.rows:
        if r.excluida:
            continue
        d = r.datos
        u = (_txt(d.get("unidad")) or "").upper()
        items.append({"product_code": _txt(d.get("sku")).upper(), "descripcion": _txt(d.get("descripcion")),
                      "costo": _num(d.get("costo")), "unidad": "KG" if u.startswith("K") else "UND"})
    res = replace_costs(items, user, b.archivo)
    res["alertas_costo_vs_mercado"] = check_market_alerts(user)
    return res


def _v_mercado(b):
    for r in b.rows:
        if r.excluida:
            continue
        d, e, w = r.datos, [], []
        try:
            p = _num(d.get("precio_kg"))
            if p is None or p <= 0:
                e.append("Precio vacío o no positivo")
        except ValueError as ex:
            e.append(str(ex))
        try:
            if _date(d.get("fecha")) is None:
                e.append("Fecha vacía")
        except (ValueError, BusinessError) as ex:
            e.append(str(ex))
        t = (_txt(d.get("tipo_precio")) or "MAYORISTA").upper()
        if t not in ("MAYORISTA", "MINORISTA", "IMPORTACION", "IMPORTACIÓN"):
            e.append("Tipo de precio debe ser MAYORISTA, MINORISTA o IMPORTACION")
        if not _txt(d.get("fuente")):
            w.append("Sin fuente: indique de dónde proviene el dato")
        r.errores, r.advertencias = e, w
    b.resumen = {"filas": len([r for r in b.rows if not r.excluida])}


def _c_mercado(b, user, opciones):
    from .costs import add_market_prices, check_market_alerts
    rows = [{"producto": _txt(r.datos.get("producto")), "variedad": _txt(r.datos.get("variedad")),
             "precio_kg": _num(r.datos.get("precio_kg")),
             "tipo_precio": (_txt(r.datos.get("tipo_precio")) or "MAYORISTA").upper().replace("Ó", "O"),
             "mercado": _txt(r.datos.get("mercado")), "fecha": _date(r.datos.get("fecha")), "fuente": _txt(r.datos.get("fuente")),
             "url": _txt(r.datos.get("url"))} for r in b.rows if not r.excluida]
    res = add_market_prices(rows, user, b.archivo)
    res["alertas_costo_vs_mercado"] = check_market_alerts(user)
    return res


def _price_key(d):
    return _txt(d.get("sku")).upper()


def _price_values(b, d):
    if b.tipo == "PRECIOS":
        return tuple(sorted((k, round(v, 6) if isinstance(v, (int, float)) else v) for k, v in (d.get("precios") or {}).items()))
    return tuple(round(_num(d.get(k)) or 0, 6) for k in ("precio_kg", "precio_saco", "kg_saco"))


def _v_precios(b):
    s = db()
    prods = set(s.execute(select(Product.code)).scalars())
    activos = [r for r in b.rows if not r.excluida]
    vistos = {}
    for r in activos:
        d = r.datos
        e, w = [], []
        sku = _price_key(d)
        if not sku:
            e.append("SKU vacío")
        elif sku not in prods:
            w.append("SKU no está en el catálogo de artículos: el precio se guarda y se usará cuando se cargue el artículo")
        try:
            if b.tipo == "PRECIOS":
                precios = d.get("precios") or {}
                if not precios:
                    e.append("No se encontraron columnas de canal")
                for c, v in precios.items():
                    if v is None or _num(v) is None or _num(v) <= 0:
                        e.append(f"Precio inválido o vacío en el canal {c}")
                if d.get("bajo_costo"):
                    w.append("Precio menor al costo en: " + ", ".join(d["bajo_costo"]))
            else:
                for k, lbl in (("precio_saco", "precio por saco"), ("kg_saco", "kg por saco"), ("precio_kg", "precio por kg")):
                    if _num(d.get(k)) is None or _num(d.get(k)) <= 0:
                        e.append(f"{lbl} inválido o vacío")
                if d.get("bajo_costo"):
                    w.append("Precio por kg menor al costo de la empresa")
        except ValueError as ex:
            e.append(str(ex))
        if sku in vistos:
            if vistos[sku] == _price_values(b, d):
                w.append("SKU repetido con los mismos precios: se tomará una sola vez")
            else:
                e.append("SKU repetido con precios distintos: deje una sola fila")
        else:
            vistos[sku] = _price_values(b, d)
        r.errores, r.advertencias = e, w
    if b.tipo == "PRECIOS_GRANEL":
        gen = {i.product_code for i in s.execute(select(PriceItem).where(PriceItem.lista == "GENERAL",
                                                                          PriceItem.vigente.is_(True))).scalars()}
        for r in activos:
            if _price_key(r.datos) in gen:
                r.advertencias = r.advertencias + ["El SKU también está en la lista general: para los canales de la lista "
                                                   "granel (parámetro 'lista_granel_canales') manda esta lista"]
    b.resumen = {"filas": len(activos)}


def _c_precios(b, user, opciones):
    from .prices import replace_list
    items, vistos = [], set()
    for r in b.rows:
        if r.excluida:
            continue
        d = r.datos
        sku = _price_key(d)
        if sku in vistos:
            continue
        vistos.add(sku)
        if b.tipo == "PRECIOS":
            for c, v in (d.get("precios") or {}).items():
                items.append({"product_code": sku, "descripcion": _txt(d.get("descripcion")), "canal": c, "precio": _num(v)})
        else:
            items.append({"product_code": sku, "descripcion": _txt(d.get("descripcion")), "canal": "",
                          "precio_kg": _num(d.get("precio_kg")), "precio_saco": _num(d.get("precio_saco")),
                          "kg_saco": _num(d.get("kg_saco"))})
    from .prices import set_validity
    lista = "GENERAL" if b.tipo == "PRECIOS" else "GRANEL"
    res = replace_list(lista, items, user, b.archivo)
    if has_perm(user, "costos.cargar"):
        from .costs import replace_costs
        costos, vistos_c = [], set()
        for r in b.rows:
            sku = _price_key(r.datos)
            if r.excluida or sku in vistos_c or r.datos.get("costo") in (None, ""):
                continue
            vistos_c.add(sku)
            costos.append({"product_code": sku, "descripcion": _txt(r.datos.get("descripcion")), "costo": _num(r.datos["costo"]),
                           "unidad": "UND" if b.tipo == "PRECIOS" else "KG"})
        res.update(replace_costs(costos, user, b.archivo))
    set_validity(user, lista, _date(opciones.get("vigencia_desde")), _date(opciones.get("vigencia_hasta")), b.archivo)
    return res


def _c_liq(b, user, opciones):
    from .conciliation import Collector
    from .production import register_liquidation
    s = db()
    conc = Collector(b, user)
    n = conciliadas = 0
    for r in b.rows:
        if r.excluida:
            continue
        d = r.datos
        ya = s.execute(select(Liquidation).where(Liquidation.numero_documento == _txt(d["numero"]),
                                                 Liquidation.lote == _txt(d["lote"]))).scalars().first()
        if ya is not None:  # marcha blanca: registrada también en el módulo; se compara con SAP
            conciliadas += 1
            ref = f"{ya.numero_documento} / lote {ya.lote}"
            if ya.product_code != _txt(d["producto"]):
                conc.add("LIQUIDACION", ref, "Producto", _txt(d["producto"]), ya.product_code, lote=ya.lote)
            if abs((ya.cantidad_completada or 0) - (_num(d["completada"]) or 0)) > 1e-9:
                conc.add("LIQUIDACION", ref, "Cantidad completada", _num(d["completada"]), ya.cantidad_completada,
                         product_code=ya.product_code, lote=ya.lote)
            fv = _date(d.get("fecha_venc"))
            if fv and ya.fecha_venc and fv != ya.fecha_venc:
                conc.add("LIQUIDACION", ref, "Fecha de vencimiento", f"{fv:%d/%m/%Y}", f"{ya.fecha_venc:%d/%m/%Y}",
                         product_code=ya.product_code, lote=ya.lote)
            continue
        register_liquidation(user, _txt(d["numero"]), _txt(d["producto"]), _num(d["completada"]), _txt(d["lote"]),
                             fecha_fab=_date(d.get("fecha_fab")), fecha_venc=_date(d.get("fecha_venc")),
                             cantidad_planificada=_num(d.get("planificada")), origen=opciones.get("origen", "SAP"),
                             almacen=_txt(d.get("almacen")), valorizado=_num(d.get("valorizado")),
                             realizado_por=_txt(d.get("realizado_por")), fecha=_date(d.get("fecha")))
        n += 1
    return {"liquidaciones": n, "ya_registradas_conciliadas": conciliadas, "diferencias_sap": conc.close()}


def _c_prod(b, user, opciones):
    s = db()
    n_new = n_upd = 0
    for r in b.rows:
        if r.excluida:
            continue
        d = r.datos
        code = _txt(d["codigo"])
        p = s.get(Product, code)
        pres, kg = parse_presentation(_txt(d["descripcion"]))
        if p is None:
            p = Product(code=code, descripcion=_txt(d["descripcion"]), origen="CARGA_DATA")
            s.add(p)
            n_new += 1
        else:
            n_upd += 1
        p.descripcion = _txt(d["descripcion"])
        # V100: la presentación del nombre del artículo (dato maestro de SAP, p. ej. «* 400 G») manda; si el nombre no la
        # indica, el peso del maestro (PPB / SalesUnitWeight)
        p.peso_kg = kg if kg else (_num(d.get("ppb")) if _num(d.get("ppb")) is not None else p.peso_kg)
        p.maquina = _txt(d.get("maq")) or p.maquina
        p.tipo = _txt(d.get("tipo")) or p.tipo
        p.calidad = _txt(d.get("calidad")) or p.calidad
        p.presentacion = p.presentacion or pres
        p.producto_base = p.producto_base or product_base(p.descripcion)
        if p.tipo in ("GR", "MP"):
            p.um = "KILOGRAMO"
    return {"nuevos": n_new, "actualizados": n_upd}


def _c_salidas(b, user, opciones):
    s = db()
    ya = _sales_keys(s)  # solo filas de cargas ANTERIORES (dentro de un archivo, líneas repetidas son legítimas)
    n = omit_dup = omit_sin = 0
    for r in b.rows:
        if r.excluida:
            continue
        d = r.datos
        if not _txt(d.get("producto")):
            omit_sin += 1
            continue
        if _txt(d.get("documento")) and _sales_key(d) in ya:
            omit_dup += 1
            continue
        s.add(SalesHistory(product_code=_txt(d["producto"]), fecha=_date(d["fecha"]), cantidad=_num(d["cantidad"]),
                           documento=_txt(d.get("documento")), origen="CARGA", upload_id=b.id))
        n += 1
    return {"registros": n, "omitidos_ya_cargados": omit_dup, "omitidos_sin_producto": omit_sin}


def _v_despachos(b):
    s = db()
    prods = set(s.execute(select(Product.code)).scalars())
    for r in [r for r in b.rows if not r.excluida]:
        d = r.datos
        e, w = [], []
        if not _txt(d.get("ov")):
            e.append("Número de OV vacío")
        elif s.execute(select(SalesOrder.id).where(SalesOrder.numero == _txt(d.get("ov")))).first() is None:
            w.append("La OV no existe en el módulo: se registrará como diferencia")
        if _txt(d.get("producto")) not in prods:
            w.append("Producto no existe en el catálogo")
        try:
            if _num(d.get("cantidad")) is None:
                e.append("Cantidad vacía")
        except ValueError as ex:
            e.append(str(ex))
        if not _txt(d.get("guia")) and not _txt(d.get("factura")):
            w.append("Fila sin guía ni factura")
        r.errores, r.advertencias = e, w


def _c_despachos(b, user, opciones):
    """Guías, facturas y cantidades despachadas según SAP frente a lo registrado en el módulo (por OV)."""
    from ..models import RouteStop
    from .conciliation import Collector
    s = db()
    conc = Collector(b, user)
    por_ov = defaultdict(lambda: {"guias": set(), "facturas": set(), "cant": defaultdict(float), "fechas": {}})
    for r in b.rows:
        if r.excluida:
            continue
        d = r.datos
        g = por_ov[_txt(d["ov"])]
        if _txt(d.get("guia")):
            g["guias"].add(_txt(d["guia"]))
            if d.get("fecha"):
                g["fechas"][_txt(d["guia"])] = _date(d.get("fecha"))
        if _txt(d.get("factura")):
            g["facturas"].add(_txt(d["factura"]))
        g["cant"][_txt(d["producto"])] += _num(d["cantidad"]) or 0
    for numero, g in por_ov.items():
        o = order_by_number(numero)
        if o is None:
            conc.add("DESPACHO", numero, "Existencia", "Despachada en SAP", "No existe en el módulo")
            continue
        from .guides import apply_sap_date  # V12: el cambio de fecha de la guía hecho en SAP llega al módulo
        for gnum, gf in g["fechas"].items():
            apply_sap_date(o, gnum, gf)
        reg = dict(o.regularizacion or {})  # V17: la guía de una regularización toma su número de SAP
        if g["guias"] and (reg.get("guia") or {}).get("numero") == "POR CONCILIAR CON SAP":
            reg["guia"] = dict(reg["guia"], numero=", ".join(sorted(g["guias"]))[:40])
            o.regularizacion = reg
        stops = list(s.execute(select(RouteStop).where(RouteStop.order_id == o.id)).scalars())
        guias_mod = {st.guia_numero for st in stops if st.guia_numero}
        fact_mod = {st.factura_numero for st in stops if st.factura_numero}
        if g["guias"] and g["guias"] != guias_mod:
            conc.add("DESPACHO", numero, "Guía", ", ".join(sorted(g["guias"])), ", ".join(sorted(guias_mod)) or "sin guía",
                     "La guía válida es la de SAP: envíe la pre-guía a SAP desde la ruta (el número lo asigna SAP) o explique la diferencia")
        if g["facturas"] and g["facturas"] != fact_mod:
            conc.add("FACTURA", numero, "Factura", ", ".join(sorted(g["facturas"])), ", ".join(sorted(fact_mod)) or "sin factura")
        desp = defaultdict(float)
        for l in o.lines:
            if l.activa:
                desp[l.product_code] += l.despachado or 0
        for code in sorted(set(g["cant"]) | {c for c, q in desp.items() if q}):
            if abs(g["cant"].get(code, 0) - desp.get(code, 0)) > 1e-9:
                conc.add("DESPACHO", numero, "Cantidad despachada", g["cant"].get(code, 0), desp.get(code, 0), product_code=code)
    return {"ov": len(por_ov), "diferencias_sap": conc.close()}


def _sales_key(d):
    return (_txt(d.get("documento")), _txt(d.get("producto")), _date(d.get("fecha")), round(_num(d.get("cantidad")) or 0, 6))


def _sales_keys(s):
    return {(doc, p, f, round(q or 0, 6)) for doc, p, f, q in s.execute(
        select(SalesHistory.documento, SalesHistory.product_code, SalesHistory.fecha, SalesHistory.cantidad)
        .where(SalesHistory.origen == "CARGA")).all()}
