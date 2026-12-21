"""V282 (21-dic-2026): la guía de SAP (entrega o traslado) impresa con el FORMATO de la guía de la empresa.

«Al generarse el PDF o imprimir, debe quedar tal cual lo hace SAP; no indicar que entre a SAP: todo debe poder
visualizarse e imprimir desde el módulo.» Se usa la misma plantilla de la guía impresa de Corporación Productiva
(`_guia.html`, la de la pre-guía y la guía del sistema) llenada con los datos leídos de SAP (solo lectura): destinatario
y RUC, fechas, partida y llegada, productos con lote, FP y FV, peso, transportista, placa y licencia del conductor y el
motivo de traslado (de los campos de la guía de remisión de SAP)."""
import unicodedata
from datetime import date
from types import SimpleNamespace as NS

from .core import param


def _n(t):
    return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()


def campo(internos, *palabras, excluir=()):
    """Valor del primer campo de la guía de SAP cuya descripción tiene todas las palabras (sin tildes)."""
    for c in (getattr(internos, "campos", None) or []):
        d = _n(c.get("descripcion")) + " " + _n(c.get("campo"))
        if all(_n(p) in d for p in palabras) and not any(_n(e) in d for e in excluir):
            return c.get("valor") or ""
    return ""


def _fecha(v):
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def direccion_almacen(code, partidas=None):
    """Dirección de un almacén: la configurada («direccion_partida_por_almacen») o, para los propios (ALM-…), la de la
    empresa; si no, el almacén con su nombre."""
    if not code:
        return ""
    partidas = partidas if partidas is not None else (param("direccion_partida_por_almacen", {}) or {})
    if partidas.get(code):
        return partidas[code]
    if code.upper().startswith("ALM-"):
        return " ".join(param("empresa_direccion", []) or []) or f"Almacén {code}"
    from ..db import db
    from ..models import Warehouse
    w = db().get(Warehouse, code)
    return f"Almacén {code}" + (f" ({w.nombre})" if w is not None and w.nombre else "")


def armar(gd):
    """(g, r, ruc) para la macro guia_doc de _guia.html."""
    internos = gd.get("internos")
    ruc_empresa = param("empresa_ruc", "") or ""
    traslado = gd.get("tipo") == "TRASLADO"
    partidas = param("direccion_partida_por_almacen", {}) or {}
    if traslado:
        cliente = param("empresa_razon_social_completa", "") or gd.get("cliente") or ""
        ruc_dest = ruc_empresa
        import re
        m = re.search(r"Traslado\s+(\S+)\s+→\s+(\S+)", gd.get("cliente") or gd.get("direccion") or "")
        if m and not gd.get("almacen"):  # sin lectura de SAP en este momento: lo guardado al leer el traslado
            gd = dict(gd, almacen=m.group(1), almacen_destino=m.group(2))
        dest = gd.get("almacen_destino") or ""
        llegada = direccion_almacen(dest, partidas)
    else:
        cliente = gd.get("cliente") or ""
        cc = (gd.get("cardcode") or "").strip()
        ruc_dest = cc[1:] if cc[:1].upper() == "C" and cc[1:].isdigit() else cc
        llegada = gd.get("direccion") or ""
    items = []
    for x in gd.get("lineas") or []:
        lotes = [{"lote": l["lote"], "fp": _fecha(l.get("fp")), "fv": _fecha(l.get("fv")), "cantidad": l.get("cantidad")}
                 for l in x.get("lotes_det") or []]
        items.append({"codigo": x["code"], "descripcion": x.get("descripcion") or "", "presentacion": "",
                      "lotes": lotes, "cantidad": x.get("cantidad") or 0, "kg": x.get("kg")})
    motivo = campo(internos, "motivo", "traslado", excluir=("otros",)) or (
        "Traslado entre establecimientos de la misma empresa" if traslado else "Venta")
    obs = " · ".join(v for v in ((gd.get("comentarios") or "").strip(), f"OV {gd['ov']}" if gd.get("ov") else "",
                                 f"Factura {gd['factura']}" if gd.get("factura") else "") if v)
    o = NS(customer=NS(nombre=cliente, ruc=ruc_dest), direccion=llegada, distrito="", provincia="", numero="",
           lugar_entrega="")
    # V282: como en el PDF de SAP: partida y llegada con su ubigeo (de los campos de la guía de SAP si los tiene),
    # N° de orden de compra, modalidad, peso total y el código de validación
    part_sap = campo(internos, "partida", excluir=("ubigeo",))
    lleg_sap = campo(internos, "llegada", excluir=("ubigeo",))
    if lleg_sap:
        llegada = lleg_sap
        o.direccion = lleg_sap
    pesos = [x.get("kg") for x in gd.get("lineas") or [] if x.get("kg") is not None]
    g = {"stop": NS(guia_numero=gd.get("documento") or ""), "order": o, "almacen": gd.get("almacen") or "",
         "partida": part_sap or (direccion_almacen(gd.get("almacen")) if traslado else ""),
         "ubigeo_partida": campo(internos, "ubigeo", "partida"), "ubigeo_llegada": campo(internos, "ubigeo", "llegada"),
         "oc": campo(internos, "orden", "compra") or gd.get("oc") or "",
         "modalidad": campo(internos, "modalidad"), "peso_total": _num(campo(internos, "peso")) or (sum(pesos) if pesos else None),
         "hash": campo(internos, "hash") or campo(internos, "resumen"),
         "llegada": llegada, "items": items, "motivo": motivo, "observaciones": obs}
    transp = campo(internos, "nombre", "transportista") or campo(internos, "transportista", excluir=("ruc", "direccion", "codigo"))
    ruc_t = campo(internos, "ruc", "transportista")
    placa = campo(internos, "placa")
    lic = campo(internos, "licencia")
    externo = bool(transp) and _n(transp) != _n(param("empresa_razon_social_completa", ""))
    vehicle = NS(propio=not externo, descripcion=f"{transp}{' · RUC ' + ruc_t if ruc_t else ''}", placa=placa)
    fecha = _fecha(gd.get("tax_date")) or _fecha(gd.get("doc_date")) or gd.get("fecha")
    r = NS(fecha=fecha, vehicle=vehicle, driver=NS(licencia=lic) if lic else None)
    return g, r, ruc_empresa


def _num(v):
    try:
        return float(str(v).replace(",", "")) if str(v or "").strip() else None
    except ValueError:
        return None


def peso_de(it):
    return it.get("kg")
