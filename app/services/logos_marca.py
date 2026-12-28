"""V210 (16-dic-2026): logo de cada marca para el picking manual.

«En vez de poner en negrita la marca (p. ej. CANTACLARO) sería mejor poner el logo de la marca que se pide.»
Comercial (o Sistemas) sube el logo de cada marca; el picking muestra el logo junto a la presentación y, si la marca aún
no tiene logo, el nombre como antes. La marca se lee de la descripción del producto (lo que va tras el último « - »)."""
from sqlalchemy import select

from ..db import db
from ..models import Product
from .core import BusinessError, audit, param, set_param


def normalizar(marca):
    """V212: una sola marca aunque la descripción diga «CANTACLARO * PAQUETE 4 UNID» o tenga espacios de más o
    invisibles: se toma lo que va antes del « * », en mayúsculas y con los espacios normalizados."""
    import re
    import unicodedata
    m = unicodedata.normalize("NFKC", marca or "").replace("\xa0", " ").replace("\u200b", "").split("*")[0]
    return re.sub(r"\s+", " ", m).strip(" .-").upper()


def marca_de(descripcion):
    partes = [x.strip() for x in (descripcion or "").split(" - ") if x.strip()]
    return normalizar(partes[-1]) if len(partes) > 1 else ""


_RE_TAM = None


def marca_limpia(m):
    """V370: la marca sin el tamaño del final («7 SEMILLAS 180 G NUEVA» → «7 SEMILLAS»); vacía si lo que dice la descripción
    no es una marca sino un tamaño o una presentación («400 G», «1 KG», «12 UNIDADES X 180 G», «(MATERIAL PEAD)…»)."""
    import re
    global _RE_TAM
    if _RE_TAM is None:
        u = r"(?:G|GR|GRS|KG|KGS|K|ML|L|LT|LTS|CC|OZ|UND|UNID\w*|U)"
        _RE_TAM = (re.compile(r"\s+\d+(?:[.,]\d+)?\s*" + u + r"\b.*$"),
                   re.compile(r"^(?:\d+(?:[.,]\d+)?\s*(?:" + u[3:-1] + r"|\"|''|X)\b|\d+(?:[.,]\d+)?\s*(?:\"|'')|\(|X\s*\d)"))
    m = _RE_TAM[0].sub("", (m or "").strip()).strip(" -/*.")
    if not m or _RE_TAM[1].match(m) or not re.search(r"[A-ZÁÉÍÓÚÑ]{3}", m) or "ESPESOR" in m:
        return ""
    return m


def logos():
    out = {}
    for k, v in (param("logos_marca", {}) or {}).items():
        n = normalizar(str(k))
        if v and n and n not in out:
            out[n] = v
    return out


def logo_de(marca):
    return logos().get(normalizar(marca), "")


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
    marca = normalizar(marca)
    if not marca:
        raise BusinessError("Indique la marca.")
    if not archivo:
        raise BusinessError("Adjunte el logo (jpg, png o webp).")
    if archivo.lower().endswith((".pdf", ".heic")):
        raise BusinessError("El logo debe ser una imagen jpg, png o webp.")
    d = dict(param("logos_marca", {}) or {})
    antes = logo_de(marca)
    d = {k: v for k, v in d.items() if normalizar(str(k)) != marca}  # sin duplicados de la misma marca
    d[marca] = archivo
    set_param("logos_marca", d, user)
    audit(user, "LOGO_MARCA", "Param", "logos_marca", {"marca": marca, "antes": antes, "despues": archivo})
    return marca


def quitar(user, marca):
    marca = normalizar(marca)
    d = dict(param("logos_marca", {}) or {})
    antes = logo_de(marca)
    if not antes:
        raise BusinessError("Esa marca no tiene logo.")
    d = {k: v for k, v in d.items() if normalizar(str(k)) != marca}
    set_param("logos_marca", d, user)
    audit(user, "LOGO_MARCA_QUITADO", "Param", "logos_marca", {"marca": marca, "antes": antes})
    return marca
