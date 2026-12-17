"""V223 (17-dic-2026): leer el plan semanal del Jefe de Producción en PDF (la impresión de su hoja semanal).

«Acá debe permitir también subir en PDF o imagen… ese es el plan semanal» (no tienen el Excel, solo el PDF).
El PDF trae el texto con su posición, así que se reconstruye la hoja:
- Columnas: un día por columna (LUNES 14/12 … DOMINGO), cada uno con PROYECTADO y, en algunos días, EJECUTADO.
- Bandas: cada línea termina en su fila «Cuota …» (Cuota Truer, Cuota IQ+, Cuota Raumak's, Cuota Raumak, Cuota Famipack,
  Cuota total 500G, Cuota total 5KG, Cuota 500G de procesamiento manual); las filas de esa cuota son totales.
- Cada celda: «PRODUCTO  cantidad UM  [ejecutado UM]».
Devuelve las filas con el formato de la hoja PROGRAMACION (plan_semanal.COLUMNAS) para cargarlas igual que el Excel:
las que coinciden con un artículo del maestro entran al plan diario; las demás se guardan marcadas.
Las imágenes (fotos) no se leen: quedan como respaldo de la semana."""
import re
from datetime import date

from .core import BusinessError

NUM = re.compile(r"(\d{1,3}(?:,\d{3})*\.\d{2})\s*(KG|UND)", re.I)  # «5,000.00KG» (el «50KG» del nombre no)
FECHA = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
# fila «Cuota …» → línea del sistema (como en plan_auto)
CUOTAS = [("cuota truer", "TRUER"), ("cuota iq", "CIMBRIA"), ("cuota raumak's", "R1"), ("cuota raumaks", "R1"),
          ("cuota raumak", "R3"), ("cuota famipack", "FAMIPACK"), ("cuota total 500g", "ENV_MANUAL"),
          ("cuota total 5kg", "ENV_MANUAL"), ("cuota 500g", "SEL_MANUAL")]


def _producto(t):
    """«MAIZ POP CORN X 50KG EXTRA» → «MAIZ POP CORN * 50KG EXTRA» (como en el maestro)."""
    return re.sub(r"\s+", " ", re.sub(r"\bX\s*(?=\d)", "* ", t.strip(), flags=re.I)).strip()


def _palabras(path):
    try:
        import pdfplumber
    except ImportError as e:  # pragma: no cover
        raise BusinessError("Falta la librería para leer PDF en el servidor (pdfplumber).") from e
    with pdfplumber.open(path) as pdf:
        out = []
        for p in pdf.pages[:2]:
            out += p.extract_words(keep_blank_chars=True, x_tolerance=1.5, y_tolerance=1)
        return out


def _cortar(texto):
    """«4,493.00UNDFRIJOL CANARIO X 400G» → [('num', 4493, 'UND'), ('txt', 'FRIJOL CANARIO X 400G')]."""
    piezas, pos = [], 0
    for m in NUM.finditer(texto):
        if texto[pos:m.start()].strip():
            piezas.append(("txt", texto[pos:m.start()].strip()))
        piezas.append(("num", float(m.group(1).replace(",", "")), m.group(2).upper()))
        pos = m.end()
    if texto[pos:].strip():
        piezas.append(("txt", texto[pos:].strip()))
    return piezas


def leer(path):
    ws = _palabras(path)
    if not ws:
        raise BusinessError("El PDF no tiene texto que leer (¿es una foto escaneada?): súbalo en Excel.")
    # columnas de los días: las fechas del encabezado y sus PROYECTADO / EJECUTADO
    fechas = []
    for w in ws:
        m = FECHA.match(w["text"].strip())
        if m:
            fechas.append((w["x0"], date(int(m.group(3)), int(m.group(2)), int(m.group(1)))))
    proy = sorted(w["x0"] for w in ws if w["text"].strip().upper() == "PROYECTADO")
    ejec = sorted(w["x0"] for w in ws if w["text"].strip().upper() == "EJECUTADO")
    if not fechas or not proy:
        raise BusinessError("No se reconoce el formato del plan semanal (faltan los días y «PROYECTADO»): súbalo en Excel.")
    fechas.sort()
    y_enc = max(w["top"] for w in ws if w["text"].strip().upper() in ("PROYECTADO", "EJECUTADO"))
    inicio_cols = [x - 22 for x in proy]  # el nombre del producto empieza ~22 pt antes de «PROYECTADO»
    dias = []
    for i, x in enumerate(inicio_cols):
        cerca = min(fechas, key=lambda f: abs(f[0] - (x + 22)))
        dias.append((x, cerca[1]))
    # un día sin fecha propia (p. ej. DOMINGO) toma la siguiente al último
    for i in range(1, len(dias)):
        if dias[i][1] <= dias[i - 1][1]:
            from datetime import timedelta
            dias[i] = (dias[i][0], dias[i - 1][1] + timedelta(days=1))

    def dia_de(x):
        d = None
        for x0, f in dias:
            if x >= x0 - 2:
                d = f
        return d
    # bandas: cada «Cuota …» cierra la línea; sus filas (cuota y totales) no son productos
    cuotas = []
    for w in ws:
        t = re.sub(r"\s+", " ", w["text"].strip().lower())
        if t.startswith("cuota"):
            code = next((c for k, c in CUOTAS if t.startswith(k)), None)
            if code:
                cuotas.append((w["top"], code, w["text"].strip()))
    cuotas.sort()
    if not cuotas:
        raise BusinessError("No se reconocen las líneas del plan (filas «Cuota …»): súbalo en Excel.")
    xs_izq = min(x for x, _ in dias)
    filas_y = {}
    cuerpo = sorted((w for w in ws if w["top"] > y_enc + 1 and w["x0"] >= xs_izq - 2), key=lambda w: w["top"])
    clave = None
    for w in cuerpo:  # misma fila: palabras a menos de 1,2 pt de altura (el PDF desalinea medio punto)
        if clave is None or w["top"] - clave > 1.2:
            clave = w["top"]
        filas_y.setdefault(clave, []).append(w)
    out = []
    n = 0
    for y in sorted(filas_y):
        banda = next(((c, txt) for cy, c, txt in cuotas if y <= cy + 0.5), None)
        if banda is None:
            continue  # debajo de la última cuota (porcentajes, maestranza)
        # totales de la cuota: la fila con números sin nombre de producto, justo debajo de «Cuota …»
        piezas = []
        for w in sorted(filas_y[y], key=lambda w: w["x0"]):
            previo = None
            for p in _cortar(w["text"]):
                x = w["x0"]
                if p[0] == "txt" and previo == "num":
                    # «4,493.00UNDFRIJOL…»: el producto pegado al número empieza en la columna del día siguiente
                    x = next((x0 for x0, _ in dias if x0 > w["x0"] + 2), w["x0"])
                piezas.append((x, p))
                previo = p[0]
        if not any(p[0] == "txt" for _, p in piezas):
            continue
        actual = None
        for x, p in piezas:
            if p[0] == "txt":
                if actual and actual.get("cantidad") is not None:
                    out.append(actual)
                actual = {"producto": _producto(p[1]), "fecha": dia_de(x), "linea": banda[0], "banda": banda[1],
                          "cantidad": None, "um": "", "ejecutado_q": None}
            elif actual is not None:
                es_ejec = any(abs(x - e) <= 8 for e in ejec) and actual["cantidad"] is not None
                if es_ejec:
                    actual["ejecutado_q"] = p[1]
                elif actual["cantidad"] is None:
                    actual["cantidad"], actual["um"] = p[1], p[2]
                else:
                    actual["ejecutado_q"] = p[1]
        if actual and actual.get("cantidad") is not None:
            out.append(actual)
    filas = []
    for x in out:
        n += 1
        if not x["fecha"]:
            continue
        kg = x["um"] == "KG"
        obs = f"Plan en PDF · {x['banda']}" + (f" · ejecutado {x['ejecutado_q']:g} {x['um']}" if x["ejecutado_q"] else "")
        filas.append({"fila": n, "avisos": [], "fecha": x["fecha"], "semana": x["fecha"].isocalendar()[1], "op": "",
                      "linea": x["linea"], "programado": True, "ejecutado": "FINALIZADO" if x["ejecutado_q"] else "",
                      "cliente": "", "planificado_kg": x["cantidad"] if kg else None, "presentacion": None,
                      "um": "KG" if kg else "UND", "codigo": "", "producto": x["producto"], "presentacion_granel": None,
                      "cantidad": None if kg else x["cantidad"], "datos_granel": "", "observacion": obs})
    if not filas:
        raise BusinessError("No se encontraron productos en el PDF del plan: súbalo en Excel.")
    return filas, "PDF"
