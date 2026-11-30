"""V88 (01-dic-2026): líneas de producción editables desde el módulo («poder agregar nueva línea»).

Las siete líneas de los formatos de Producción vienen del catálogo; el Jefe de Producción (permiso
«produccion.configurar») agrega líneas nuevas, cambia su nombre, capacidad, tipo de proceso, los tipos de producto que
pueden generar y cómo se escriben en el Excel de programación, o las desactiva. Una línea no se borra (queda en el
historial de planes y partes).

Regla de Producción: «raumak 1 y 2; raumak 3 y env manual SOLO generan PT y MQ». Se guarda por línea
(tipos_producto) y se valida al programar o modificar el plan."""
import re

from sqlalchemy import select

from ..db import db
from .core import BusinessError, audit

TIPOS_PROCESO = ("ENVASADO", "SELECCION")
TIPOS_PRODUCTO = ("PT", "MQ", "MP", "GR")


def _todas():
    from ..models import ProductionLine
    try:
        return list(db().execute(select(ProductionLine).order_by(ProductionLine.orden, ProductionLine.code)).scalars())
    except Exception:  # noqa: BLE001 — sin base (o sin la tabla): las del catálogo
        return []


def lineas(solo_activas=True):
    """[(code, nombre, fuente)] como el catálogo PRODUCTION_LINES, con las líneas agregadas desde el módulo."""
    from ..catalogs import PRODUCTION_LINES
    filas = _todas()
    if not filas:
        return list(PRODUCTION_LINES)
    return [(l.code, l.nombre, l.fuente or "") for l in filas if l.activa or not solo_activas]


def codigos(solo_activas=True):
    return [c for c, _, _ in lineas(solo_activas)]


def de_envasado():
    """Códigos de las líneas de envasado (las del catálogo y las nuevas marcadas ENVASADO)."""
    from ..catalogs import LINEAS_TIPOS
    out = {c for c, (t, _) in LINEAS_TIPOS.items() if t == "ENVASADO"}
    for l in _todas():
        if l.tipo == "ENVASADO":
            out.add(l.code)
        elif l.tipo == "SELECCION":
            out.discard(l.code)
    return out


def tipos_permitidos(line_code):
    from ..catalogs import LINEAS_TIPOS
    from ..models import ProductionLine
    if not line_code:
        return []
    try:
        l = db().get(ProductionLine, line_code)
    except Exception:  # noqa: BLE001
        l = None
    if l is not None:
        return list(l.tipos_producto or [])
    return list(LINEAS_TIPOS.get(line_code, ("", []))[1])


def tipo_de_producto(product_code):
    """Tipo del artículo (PT, MQ, MP, GR…): el del maestro o, si no lo tiene, el prefijo del código (PT-…, MQ-…)."""
    from ..models import Product
    p = db().get(Product, product_code) if product_code else None
    t = (getattr(p, "tipo", "") or "").upper().strip()
    if not t:
        m = re.match(r"^([A-Z]{2})-", (product_code or "").upper())
        t = m.group(1) if m else ""
    return t


def problema(line_code, product_code):
    """Texto del problema si la línea no puede generar ese producto; "" si está permitido."""
    tipos = tipos_permitidos(line_code)
    if not tipos or not product_code:
        return ""
    t = tipo_de_producto(product_code)
    if t and t not in tipos:
        return (f"La línea {line_code} solo genera {' y '.join(tipos)}: {product_code} es {t}. "
                "Elija otra línea o corrija el producto.")
    return ""


def validar(line_code, product_code):
    msg = problema(line_code, product_code)
    if msg:
        raise BusinessError(msg)


def _code(txt):
    c = re.sub(r"[^A-Z0-9_]", "_", (txt or "").strip().upper())
    return re.sub(r"_+", "_", c).strip("_")[:20]


def guardar(user, code, nombre, capacidad=None, tipo="", tipos_producto=None, nombres_excel=None, activa=True,
            nueva=False):
    """Crea (nueva=True) o actualiza una línea. Devuelve la línea."""
    from ..models import ProductionLine
    from .core import has_perm
    if not has_perm(user, "produccion.configurar"):
        raise BusinessError("Las líneas de producción las configura el Jefe de Producción.")
    code = _code(code)
    if not code:
        raise BusinessError("Indique el código de la línea (p. ej. R4).")
    nombre = (nombre or "").strip()
    if not nombre:
        raise BusinessError("Indique el nombre de la línea.")
    tipo = (tipo or "").upper().strip()
    if tipo and tipo not in TIPOS_PROCESO:
        raise BusinessError("Tipo de proceso inválido (ENVASADO o SELECCION).")
    tipos = [t for t in (x.strip().upper() for x in (tipos_producto or [])) if t]
    malos = [t for t in tipos if t not in TIPOS_PRODUCTO]
    if malos:
        raise BusinessError(f"Tipo de producto inválido: {', '.join(malos)} (PT, MQ, MP o GR).")
    if capacidad is not None and capacidad < 0:
        raise BusinessError("La capacidad no puede ser negativa.")
    alias = [a.strip() for a in (nombres_excel or []) if a and a.strip()]
    l = db().get(ProductionLine, code)
    if nueva and l is not None:
        raise BusinessError(f"Ya existe la línea {code}.")
    if not nueva and l is None:
        raise BusinessError(f"No existe la línea {code}.")
    antes = None
    if l is None:
        orden = max((x.orden or 0 for x in _todas()), default=0) + 1
        l = ProductionLine(code=code, nombre=nombre, fuente=f"Agregada en el módulo por {user.nombre}", orden=orden)
        db().add(l)
    else:
        antes = {"nombre": l.nombre, "capacidad": l.capacidad_kg_dia, "tipo": l.tipo, "tipos": l.tipos_producto,
                 "activa": l.activa, "excel": l.nombres_excel}
    l.nombre, l.capacidad_kg_dia, l.tipo = nombre[:80], capacidad, tipo
    l.tipos_producto, l.nombres_excel, l.activa = tipos, alias, bool(activa)
    db().flush()
    audit(user, "LINEA_PRODUCCION_" + ("NUEVA" if antes is None else "EDITAR"), "ProductionLine", code,
          {"antes": antes, "despues": {"nombre": l.nombre, "capacidad": capacidad, "tipo": tipo, "tipos": tipos,
                                       "activa": l.activa, "excel": alias}})
    return l


def por_nombre_excel():
    """{nombre normalizado del Excel: código} de las líneas que tienen sus nombres del Excel registrados."""
    from .plan_excel import _norm
    out = {}
    for l in _todas():
        for a in l.nombres_excel or []:
            out[_norm(a)] = l.code
    return out
