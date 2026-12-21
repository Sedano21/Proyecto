"""V88 (01-dic-2026): datos internos de las guías (entregas) y facturas de SAP.

Observación: «las guías y facturas deberían tener agregados también los comentarios internos de la persona que registra,
porque solo estás trayendo el de la guía como tal» (foto de referencia: panel «GUÍA DE REMISIÓN» de la entrega en SAP:
código, nombre, RUC y dirección del transportista, tipo de operación, motivo de traslado, licencia y nombre del conductor,
placa y marca del vehículo, modalidad de traslado, fecha de entrega, fecha de inicio de traslado, motivo «otros», peso neto
/ carga total, indicador de vehículo M1-L y unidad del peso bruto).

Esos datos son campos de usuario (U_…) de la cabecera del documento en SAP; su nombre técnico depende de la localización,
así que se leen todos los que tienen valor y se muestran con la **descripción que tienen en SAP** (UserFieldsMD de ODLN,
OINV y ORIN), traduciendo los valores de lista (p. ej. «02» → «Transporte privado»). Junto con el comentario del documento
(Comments) quedan guardados (SapDocExtra) para verlos en la guía, la factura y la OV aunque SAP no responda. Solo lectura."""
from datetime import datetime

from sqlalchemy import select

from ..db import db
from ..models import SapDocExtra

TABLAS = {"GUIA": ("DeliveryNotes", "ODLN"), "FACTURA": ("Invoices", "OINV"), "NOTA_CREDITO": ("CreditNotes", "ORIN"),
          "TRASLADO": ("StockTransfers", "OWTR")}  # V282: la guía de un traslado entre almacenes


def metas(sl, tabla):
    """{Name: {"descripcion", "valores": {valor: descripción}}} de los campos de usuario de la tabla (ODLN, OINV…)."""
    out = {}
    try:
        for f in sl.get_all("UserFieldsMD", {"$filter": f"TableName eq '{tabla}'"}) or []:
            if isinstance(f, dict) and f.get("Name"):
                out[str(f["Name"])] = {"descripcion": f.get("Description") or f["Name"],
                                       "valores": {str(v.get("Value")): v.get("Description") or v.get("Value")
                                                   for v in (f.get("ValidValuesMD") or []) if isinstance(v, dict)}}
    except Exception:  # noqa: BLE001 — sin permiso de metadatos: se muestran con su nombre técnico
        return {}
    return out


def extraer(d, mts=None):
    """(comentarios, [{campo, descripcion, valor}]) del documento leído de SAP: todos los campos U_ con valor."""
    mts = mts or {}
    campos = []
    for k, v in (d or {}).items():
        if not str(k).startswith("U_") or v in (None, "", 0, 0.0) or isinstance(v, (dict, list)):
            continue
        nombre = str(k)[2:]
        m = mts.get(nombre) or {}
        val = str(v)
        if m.get("valores") and val in m["valores"]:
            val = f"{m['valores'][val]} ({val})" if m["valores"][val] != val else val
        if isinstance(v, str) and len(v) >= 10 and v[4:5] == "-" and v[7:8] == "-":  # fecha de SAP (aaaa-mm-dd…)
            try:
                val = datetime.fromisoformat(v[:10]).strftime("%d/%m/%Y")
            except ValueError:
                pass
        campos.append({"campo": str(k), "descripcion": m.get("descripcion") or nombre, "valor": val[:300]})
    orden = list(mts.keys())
    campos.sort(key=lambda c: (orden.index(c["campo"][2:]) if c["campo"][2:] in orden else 9999, c["campo"]))
    return (d or {}).get("Comments") or "", campos


def guardar(tipo, docentry, d, mts=None):
    """Guarda (o actualiza) los datos internos del documento. Devuelve el registro."""
    if not docentry:
        return None
    com, campos = extraer(d, mts)
    clave = f"{tipo}:{int(docentry)}"
    x = db().execute(select(SapDocExtra).where(SapDocExtra.clave == clave)).scalars().first()
    if x is None:
        x = SapDocExtra(clave=clave, tipo=tipo, docentry=int(docentry))
        db().add(x)
    x.comentarios, x.campos, x.ts = com[:4000], campos, datetime.now()
    db().flush()
    return x


def de(tipo, docentry):
    if not docentry:
        return None
    try:
        return db().execute(select(SapDocExtra).where(SapDocExtra.clave == f"{tipo}:{int(docentry)}")).scalars().first()
    except (ValueError, TypeError):
        return None


def sync(sl, tipo, filtro):
    """Lee de SAP los comentarios y campos de usuario de los documentos del filtro y los guarda. Devuelve cuántos."""
    entidad, tabla = TABLAS[tipo]
    mts = metas(sl, tabla)
    sel = "DocEntry,Comments" + "".join(",U_" + n for n in mts)
    n = 0
    for d in sl.get_all(entidad, {"$filter": filtro, "$select": sel}) or []:
        if isinstance(d, dict) and d.get("DocEntry"):
            guardar(tipo, d["DocEntry"], d, mts)
            n += 1
    return n


def leer_uno(sl, tipo, docentry, d=None):
    """Lee un documento (o usa el ya leído) y guarda sus datos internos. Devuelve el registro."""
    entidad, tabla = TABLAS[tipo]
    if d is None:
        d = sl._req("GET", f"{entidad}({int(docentry)})")
    return guardar(tipo, docentry, d, metas(sl, tabla))


def de_ov(o):
    """{documento: SapDocExtra} de las guías de SAP de la OV (por su DocEntry) y de sus facturas."""
    from ..models import SapBilling, SapMovement
    nums = [n for n in (getattr(o, "numero", ""), getattr(o, "sap_docnum", "")) if n]
    if not nums:
        return {}
    out = {}
    movs = list(db().execute(select(SapMovement).where(SapMovement.tipo == "GUIA", SapMovement.ov_numero.in_(nums))).scalars())
    for m in movs:
        x = de("GUIA", m.docentry)
        if x is not None and (x.campos or x.comentarios):
            out[f"Guía {m.documento}"] = x
    for f in {m.factura for m in movs if m.factura}:
        b = db().execute(select(SapBilling).where(SapBilling.numero == f)).scalars().first()
        if b is not None and ":" in (b.clave or ""):
            x = de(b.tipo, b.clave.split(":")[1])
            if x is not None and (x.campos or x.comentarios):
                out[f"Factura {f}"] = x
    return out
