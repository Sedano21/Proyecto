"""V210 (16-dic-2026): logo de cada marca para el picking manual.

«En vez de poner en negrita la marca (p. ej. CANTACLARO) sería mejor poner el logo de la marca que se pide.»
Comercial (o Sistemas) sube el logo de cada marca; el picking muestra el logo junto a la presentación y, si la marca aún
no tiene logo, el nombre como antes. La marca se lee de la descripción del producto (lo que va tras el último « - »)."""
from sqlalchemy import select

from ..db import db
from ..models import Product
from .core import BusinessError, audit, param, set_param


def marca_de(descripcion):
    partes = [x.strip() for x in (descripcion or "").split(" - ") if x.strip()]
    return partes[-1].upper() if len(partes) > 1 else ""


def logos():
    return {str(k).upper(): v for k, v in (param("logos_marca", {}) or {}).items() if v}


def logo_de(marca):
    return logos().get((marca or "").strip().upper(), "")


def marcas():
    """Marcas de los productos terminados (PT) con cuántos productos tiene cada una y su logo."""
    cuenta = {}
    for d in db().execute(select(Product.descripcion).where(Product.code.like("PT-%"))).scalars():
        m = marca_de(d)
        if m:
            cuenta[m] = cuenta.get(m, 0) + 1
    lg = logos()
    for m in lg:
        cuenta.setdefault(m, 0)
    return [{"marca": m, "productos": n, "logo": lg.get(m, "")} for m, n in sorted(cuenta.items())]


def guardar(user, marca, archivo):
    marca = (marca or "").strip().upper()
    if not marca:
        raise BusinessError("Indique la marca.")
    if not archivo:
        raise BusinessError("Adjunte el logo (jpg, png o webp).")
    if archivo.lower().endswith((".pdf", ".heic")):
        raise BusinessError("El logo debe ser una imagen jpg, png o webp.")
    d = dict(param("logos_marca", {}) or {})
    antes = d.get(marca, "")
    d[marca] = archivo
    set_param("logos_marca", d, user)
    audit(user, "LOGO_MARCA", "Param", "logos_marca", {"marca": marca, "antes": antes, "despues": archivo})
    return marca


def quitar(user, marca):
    marca = (marca or "").strip().upper()
    d = dict(param("logos_marca", {}) or {})
    if marca not in d:
        raise BusinessError("Esa marca no tiene logo.")
    antes = d.pop(marca)
    set_param("logos_marca", d, user)
    audit(user, "LOGO_MARCA_QUITADO", "Param", "logos_marca", {"marca": marca, "antes": antes})
    return marca
