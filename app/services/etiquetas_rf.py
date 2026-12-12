"""V116 (03-dic-2026): picking con el celular como RF — lectura de la etiqueta del producto con una foto.

«En el apartado de picking vamos a usar el celular como RF: formato escaneado y formato semi manual (lo jala de SAP y
solo es validarlo, y si no hay se cambia de lote). Lo escaneado igual lo deben validar, por si se escaneó mal.»

Formatos de etiqueta (fotos del usuario, solo para conocer el formato):
- PT unidad: nombre del producto, LOTE, FP, FV, código de barras EAN-13 con sus dígitos.
- PT paquete: marca, producto, «PACK n UNIDADES X n kg», LOTE, FP, FV, código de barras (EAN-13/14).
- GR o MP (saco): PRODUCTO, LOTE, FECHA DE VENCIMIENTO, PESO NETO (sin código de barras).

El lote, la FP y la FV están impresos como texto (el código de barras solo identifica el producto), así que la foto se
lee con la API de Claude (visión, respuesta JSON con esquema fijo), como la programación en imagen (V91). Lo leído se
empareja con las líneas de la OV (por el EAN en la tabla GS1 o por el nombre) y con sus lotes; NADA se registra hasta que
la persona lo valida en pantalla. Requiere ANTHROPIC_API_KEY en el servidor; si no está, se usa el modo semimanual.
La foto (etiqueta del producto) se envía a la API de Anthropic para leerla.
"""
import base64
import json
import os
import re
import unicodedata

from sqlalchemy import select

from ..db import db
from .core import BusinessError

FORMATOS = {"UNIDAD": "PT · etiqueta de la unidad", "PAQUETE": "PT · etiqueta del paquete", "GR_MP": "GR o MP · etiqueta del saco"}
TIPOS = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
MAX_BYTES = 5 * 1024 * 1024

_ESQUEMA = {
    "type": "object",
    "properties": {
        "producto": {"type": "string", "description": "nombre del producto tal como aparece"},
        "codigo_barras": {"type": "string", "description": "dígitos impresos bajo el código de barras, sin espacios"},
        "lote": {"type": "string"},
        "fecha_produccion": {"type": "string", "description": "AAAA-MM-DD o vacío"},
        "fecha_vencimiento": {"type": "string", "description": "AAAA-MM-DD o vacío"},
        "presentacion": {"type": "string", "description": "p. ej. PACK 4 UNIDADES X 5 kg, o PESO NETO 50 KG"},
        "legible": {"type": "boolean"},
    },
    "required": ["producto", "codigo_barras", "lote", "fecha_produccion", "fecha_vencimiento", "presentacion", "legible"],
    "additionalProperties": False,
}

_INSTRUCCIONES = """Esta foto es la etiqueta de un producto en un almacén de alimentos (formato: {formato}).
Transcribe exactamente lo que se ve, sin inventar ni completar:
- producto: el nombre del producto (p. ej. «ARVEJA VERDE PARTIDA» o «LENTEJA ESTON»).
- codigo_barras: solo los dígitos impresos debajo del código de barras (vacío si no hay código de barras).
- lote: lo que sigue a «LOTE:» tal cual (letras y números), sin «LOTE ORIGEN».
- fecha_produccion (FP) y fecha_vencimiento (FV o «FECHA DE VENCIMIENTO»): en AAAA-MM-DD. Las etiquetas usan DD-MM-AA
  (p. ej. 05-08-27 es 2027-08-05). Vacío si no aparece.
- presentacion: la línea de presentación o peso neto si aparece.
- legible: false si la foto está borrosa o no se ve la etiqueta."""


def configurado():
    from .rutas_imagen import configurado as _c
    return _c()


def _llamar(path, formato):
    import anthropic
    ext = os.path.splitext(path)[1].lower()
    with open(path, "rb") as f:
        datos = base64.standard_b64encode(f.read()).decode("utf-8")
    client = anthropic.Anthropic()
    try:
        r = client.beta.messages.create(
            model=os.environ.get("ETIQUETAS_MODELO", "").strip() or os.environ.get("RUTAS_IMAGEN_MODELO", "").strip()
            or "claude-opus-5-5",
            max_tokens=1500,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"format": {"type": "json_schema", "schema": _ESQUEMA}},
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": TIPOS.get(ext, "image/jpeg"), "data": datos}},
                {"type": "text", "text": _INSTRUCCIONES.replace("{formato}", FORMATOS.get(formato, formato))},
            ]}],
        )
    except anthropic.AuthenticationError:
        raise BusinessError("La clave de la API para leer etiquetas no es válida (ANTHROPIC_API_KEY): use el modo semimanual.") from None
    except (anthropic.RateLimitError, anthropic.APIStatusError, anthropic.APIConnectionError):
        raise BusinessError("No se pudo leer la etiqueta en este momento: intente de nuevo o use el modo semimanual.") from None
    if r.stop_reason in ("refusal", "max_tokens"):
        raise BusinessError("No se pudo leer la etiqueta: tome otra foto o use el modo semimanual.")
    texto = next((b.text for b in r.content if b.type == "text"), "")
    try:
        return json.loads(texto)
    except ValueError:
        raise BusinessError("No se pudo interpretar la etiqueta: tome otra foto más nítida.") from None


def _n(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()
    return " ".join(re.sub(r"[^A-Z0-9 ]", " ", t).split())


def _lote(t):
    return re.sub(r"[^A-Z0-9]", "", str(t or "").upper())


def _gtin(t):
    return re.sub(r"\D", "", str(t or ""))


def emparejar(leido, lineas):
    """Empareja lo leído con las líneas de la OV. lineas: [{id, sku, descripcion, reservados, validos, gtins}].
    Devuelve {line_id, sku, lote, fp, fv, ean, por, estado (OK / NO_RESERVADO / LOTE_INVALIDO / SIN_PRODUCTO), aviso}."""
    ean = _gtin(leido.get("codigo_barras"))
    linea, por = None, ""
    if ean:
        linea = next((l for l in lineas if any(_gtin(g) == ean or _gtin(g).lstrip("0") == ean.lstrip("0")
                                               for g in l.get("gtins") or [])), None)
        por = "código de barras" if linea else ""
    if linea is None and leido.get("producto"):
        pal = set(_n(leido["producto"]).split()) - {"DE", "LA", "EL", "X", "KG", "G"}
        mejor = max(lineas, key=lambda l: len(pal & set(_n(f"{l['sku']} {l['descripcion']}").split())), default=None)
        if mejor is not None and len(pal & set(_n(f"{mejor['sku']} {mejor['descripcion']}").split())) >= max(1, min(2, len(pal))):
            linea, por = mejor, "nombre del producto"
    out = {"ean": ean, "lote": (leido.get("lote") or "").strip(), "fp": leido.get("fecha_produccion") or "",
           "fv": leido.get("fecha_vencimiento") or "", "producto": leido.get("producto") or "",
           "presentacion": leido.get("presentacion") or "", "line_id": linea["id"] if linea else None,
           "sku": linea["sku"] if linea else "", "por": por}
    if linea is None:
        out.update(estado="SIN_PRODUCTO", aviso="El producto de la etiqueta no está en esta OV (o no se reconoció): no lo "
                                                 "pique. Si es el correcto, elíjalo abajo y valide.")
        return out
    lote = _lote(out["lote"])
    if lote and any(_lote(x) == lote for x in linea.get("reservados") or []):
        out.update(estado="OK", aviso=f"Producto {linea['sku']} ({por}) y lote {out['lote']} reservado para esta OV. "
                                      "Revise lo leído, indique la cantidad y registre.")
    elif lote and any(_lote(x) == lote for x in linea.get("validos") or []):
        out.update(estado="NO_RESERVADO", aviso=f"El lote {out['lote']} es válido pero no está reservado para esta OV: "
                                                "agréguelo o cambie de lote en el modo semimanual.")
    else:
        out.update(estado="LOTE_INVALIDO", aviso=(f"No se leyó el lote." if not lote else
                                                   f"El lote {out['lote']} no está reservado ni es válido para esta OV.")
                   + " Corríjalo si se leyó mal, o use otro lote.")
    return out


def leer(path, formato, lineas):
    if formato not in FORMATOS:
        raise BusinessError("Elija el formato de la etiqueta (unidad, paquete o GR/MP).")
    if not configurado():
        raise BusinessError("La lectura de etiquetas con foto no está configurada en el servidor (ANTHROPIC_API_KEY): "
                            "use el código de barras o el modo semimanual.")
    if os.path.splitext(path)[1].lower() not in TIPOS:
        raise BusinessError("Suba una foto (JPG, PNG o WEBP).")
    if os.path.getsize(path) > MAX_BYTES:
        raise BusinessError("La foto pesa más de 5 MB: tómela de nuevo con menos resolución.")
    leido = _llamar(path, formato)
    if not leido.get("legible", True) and not (leido.get("lote") or leido.get("codigo_barras")):
        raise BusinessError("La etiqueta no se ve bien: tome otra foto más cerca y con buena luz.")
    return emparejar(leido, lineas)


def gtins_de(product_codes):
    from ..models import ProductGTIN
    out = {}
    for g in db().execute(select(ProductGTIN).where(ProductGTIN.product_code.in_(list(product_codes) or [""]))).scalars():
        out.setdefault(g.product_code, []).append(g.gtin)
    return out


def unidades_por_codigo(product_codes):
    """V163: cuántas unidades del producto SAP suma cada escaneo de su código de barras.
    - EAN-13 (unidad): 1.
    - EAN-14 (paquete): si el producto SAP ya es el paquete («… PAQUETE 4 UNID»), 1; si no, las unidades del paquete según
      la tabla GS1 («Contenido» en UNIDADES) o, si no, las unidades por bulto del producto. Si no se sabe: None."""
    from ..models import Product, ProductGTIN
    from .parte import _und_texto
    out = {}
    for x in db().execute(select(ProductGTIN).where(ProductGTIN.product_code.in_(list(product_codes) or [""]))).scalars():
        p = db().get(Product, x.product_code)
        paquete = len(x.gtin) == 14 or (x.tipo or "").upper() == "EAN14"
        n = 1
        if paquete and not (p is not None and _und_texto(p.descripcion)):
            n = None
            if (x.unidad or "").strip().upper().startswith(("UNID", "UND", "UD")):
                try:
                    n = int(float(str(x.contenido).replace(",", "."))) or None
                except ValueError:
                    n = None
            if n is None and p is not None and p.unidades_por_bulto:
                n = int(p.unidades_por_bulto)
        out.setdefault(x.product_code, {})[x.gtin] = n
    return out
