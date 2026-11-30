"""V86 (30-nov-2026): código de barras Code 128 (juego B) en SVG, sin librerías externas.

Se usa en la etiqueta del lote para que el picking pueda escanearla con la cámara del celular (o con una pistola lectora)
y el módulo valide que el producto y el lote son los que corresponden. El contenido es «SKU|LOTE»."""

# patrones de barras/espacios (anchos) de los 107 símbolos de Code 128
_PATRONES = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312", "132212", "221213",
    "221312", "231212", "112232", "122132", "122231", "113222", "123122", "123221", "223211", "221132",
    "221231", "213212", "223112", "312131", "311222", "321122", "321221", "312212", "322112", "322211",
    "212123", "212321", "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121", "313121", "211331",
    "231131", "213113", "213311", "213131", "311123", "311321", "331121", "312113", "312311", "332111",
    "314111", "221411", "431111", "111224", "111422", "121124", "121421", "141122", "141221", "112214",
    "112412", "122114", "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112", "421211", "212141",
    "214121", "412121", "111143", "111341", "131141", "114113", "114311", "411113", "411311", "113141",
    "114131", "311141", "411131", "211412", "211214", "211232", "2331112",
]
_START_B, _STOP = 104, 106


def valores(texto):
    """Símbolos Code 128-B del texto (ASCII 32–126) con el inicio, el dígito de control y el fin."""
    t = str(texto or "")
    if not t or any(not (32 <= ord(ch) <= 126) for ch in t):
        raise ValueError("El código de barras solo admite letras, números y signos simples (sin tildes).")
    vals = [_START_B] + [ord(ch) - 32 for ch in t]
    control = (vals[0] + sum(i * v for i, v in enumerate(vals[1:], start=1))) % 103
    return vals + [control, _STOP]


def svg(texto, alto=60, modulo=2, mostrar_texto=True):
    """SVG del código de barras (zona de silencio de 10 módulos a cada lado)."""
    x = 10 * modulo
    barras = []
    for v in valores(texto):
        for i, ancho in enumerate(_PATRONES[v]):
            w = int(ancho) * modulo
            if i % 2 == 0:
                barras.append(f'<rect x="{x}" y="0" width="{w}" height="{alto}"/>')
            x += w
    total = x + 10 * modulo
    alto_total = alto + (16 if mostrar_texto else 0)
    from markupsafe import escape
    txt = (f'<text x="{total / 2}" y="{alto + 13}" font-size="12" text-anchor="middle" font-family="monospace">'
           f'{escape(texto)}</text>') if mostrar_texto else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {alto_total}" width="{total}" height="{alto_total}" '
            f'role="img" aria-label="Código de barras {escape(texto)}"><rect width="100%" height="100%" fill="#fff"/>'
            f'<g fill="#000">{"".join(barras)}</g>{txt}</svg>')


def contenido_lote(lot):
    """Lo que lleva el código de barras de un lote: «SKU|LOTE»."""
    return f"{lot.product_code}|{lot.lote}"


def leer(texto):
    """(sku, lote) de lo escaneado: «SKU|LOTE» (también separado por espacio, punto y coma o tabulación)."""
    t = str(texto or "").strip()
    for sep in ("|", ";", "\t", " "):
        if sep in t:
            a, b = t.split(sep, 1)
            return a.strip().upper(), b.strip()
    return t.upper(), ""
