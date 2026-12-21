"""V289 (21-dic-2026): «Armar programación» en el Cuadro de despacho.

«Al coordinador y asistente de distribución (y operaciones) debe salirles un botón "Armar programación", como un Excel:
lo arma, le da guardar, se guarda y carga lo que va armando; lo puede editar las veces que quiera, asigna lo mismo que
hace en su Excel y lo puede descargar en Excel; partes jalables o arrastrables, bonito, con el mismo formato de su
Excel; sencillo como para un niño de primaria.»

- Una programación por fecha de despacho: vehículos (placa, chofer, auxiliares) y, en cada uno, sus clientes en orden
  (cliente, peso, dirección, viaje, OV si la tiene). Abajo, «📦 Clientes por programar» (las OV de esa fecha).
- Se guarda en el historial (AuditLog «PROGRAMACION_ARMADA», sin cambiar la base): se abre siempre la última.
- «⬇ Descargar Excel»: el mismo formato de su Excel (día, fecha, PLACA · OV · CLIENTE · PESO · DIRECCIÓN · N° VIAJE ·
  CHÓFER · AUXILIAR(ES), la placa combinada por vehículo).
- «✅ Crear las rutas»: ese mismo Excel pasa por la revisión de «Programación en Excel» (rutas_excel), con sus reglas
  (vehículo y chofer libres, OV programables…); primero se revisa y luego se aplica."""
import io
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import AuditLog
from .core import BusinessError, audit, has_perm

ACCION = "PROGRAMACION_ARMADA"
DIAS = ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"]
ORD = {1: "1ER", 2: "2DO", 3: "3ER", 4: "4TO", 5: "5TO", 6: "6TO", 7: "7MO", 8: "8VO", 9: "9NO", 10: "10MO"}


def puede(user):
    return has_perm(user, "distribucion.programar") or has_perm(user, "distribucion.ruta_editar")


def _limpio(data):
    """Solo lo que se guarda: [{placa, chofer, auxiliares, filas: [{cliente, peso, direccion, viaje, ov}]}]."""
    out = []
    for v in (data or {}).get("vehiculos") or []:
        filas = []
        for f in v.get("filas") or []:
            cli = str(f.get("cliente") or "").strip()[:120]
            if not cli:
                continue
            try:
                peso = round(float(str(f.get("peso") or 0).replace(",", ".")), 2)
            except ValueError:
                peso = 0.0
            try:
                viaje = max(1, min(int(f.get("viaje") or 1), 10))
            except (TypeError, ValueError):
                viaje = 1
            filas.append({"cliente": cli, "peso": peso, "direccion": str(f.get("direccion") or "").strip()[:160],
                          "viaje": viaje, "ov": str(f.get("ov") or "").strip()[:30]})
        placa = str(v.get("placa") or "").strip()[:40]
        if not placa and not filas:
            continue
        out.append({"placa": placa or "POR DEFINIR", "chofer": str(v.get("chofer") or "").strip()[:80],
                    "auxiliares": str(v.get("auxiliares") or "").strip()[:160], "filas": filas})
    return {"vehiculos": out}


def guardar(user, fecha, data):
    if not puede(user):
        raise BusinessError("Arma la programación Distribución (coordinación y asistencia).")
    d = _limpio(data)
    audit(user, ACCION, "Programacion", fecha.isoformat(), d)
    return d


def cargar(fecha):
    a = db().execute(select(AuditLog).where(AuditLog.accion == ACCION, AuditLog.entidad_id == fecha.isoformat())
                     .order_by(AuditLog.id.desc())).scalars().first()
    if a is None:
        return None
    from ..models import User
    u = db().get(User, a.user_id) if a.user_id else None
    return dict(a.detalle or {}, guardado={"ts": a.ts, "usuario": u.nombre if u else ""})


def por_programar(fecha, data=None):
    """Las OV por programar de la fecha que aún no están en la programación armada."""
    from .orders import order_weight_kg
    from .rutas_excel import ov_por_programar
    ya = {f.get("ov") for v in (data or {}).get("vehiculos") or [] for f in v.get("filas") or [] if f.get("ov")}
    out = []
    for o in ov_por_programar(fecha):
        num = o.sap_docnum or o.numero
        if num in ya or o.numero in ya:
            continue
        out.append({"ov": num, "cliente": o.customer.nombre if o.customer else "", "peso": round(order_weight_kg(o)[0] or 0, 2),
                    "direccion": " ".join(x for x in (o.distrito, o.direccion) if x)[:160] or (o.direccion or "")})
    return out


def catalogos():
    from .rutas_excel import _auxiliares, _choferes, _vehiculos
    return {"vehiculos": [{"placa": v.placa, "nombre": f"{(v.marca or '').upper()} {v.placa}".strip(),
                           "capacidad": v.capacidad_kg} for v in _vehiculos()],
            "choferes": [c.nombre for c in _choferes()], "auxiliares": [u.nombre for u in _auxiliares()]}


def texto_viaje(viaje, punto):
    return f"{ORD.get(viaje, str(viaje))} VIAJE - {ORD.get(punto, str(punto))} PTO"


def excel(fecha, data):
    """El Excel con el mismo formato que usa Distribución."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    wb = Workbook()
    ws = wb.active
    ws.title = f"{fecha:%d-%m-%Y}"
    verde = PatternFill("solid", fgColor="7DD69A")
    gris = PatternFill("solid", fgColor="E3E3E3")
    fino = Side(style="thin", color="000000")
    grueso = Side(style="medium", color="000000")
    borde = Border(left=fino, right=fino, top=fino, bottom=fino)
    centro = Alignment(horizontal="center", vertical="center", wrap_text=True)
    negrita = Font(bold=True)
    cab = ["PLACA", "OV", "CLIENTE", "PESO", "DIRECCIÓN", "N° VIAJE", "CHÓFER", "AUXILIAR(ES)"]
    anchos = [18, 12, 34, 10, 30, 22, 20, 24]
    for i, w in enumerate(anchos, 1):
        ws.column_dimensions[chr(64 + i)].width = w
    for fila, texto in ((1, DIAS[fecha.weekday()]), (2, fecha.strftime("%d/%m/%Y"))):
        ws.merge_cells(start_row=fila, start_column=2, end_row=fila, end_column=len(cab))
        c = ws.cell(fila, 2, texto)
        c.alignment, c.font = centro, negrita
        for j in range(1, len(cab) + 1):
            ws.cell(fila, j).fill = verde
            ws.cell(fila, j).border = borde
    for j, h in enumerate(cab, 1):
        c = ws.cell(3, j, h)
        c.fill, c.font, c.alignment, c.border = verde, negrita, centro, borde
    ws.row_dimensions[3].height = 28
    r = 4
    cats = {v["placa"]: v["nombre"] for v in catalogos()["vehiculos"]}
    for v in (data or {}).get("vehiculos") or []:
        filas = v.get("filas") or []
        if not filas:
            continue
        ini = r
        puntos = {}
        for f in filas:
            puntos[f["viaje"]] = puntos.get(f["viaje"], 0) + 1
            vals = ["", f.get("ov", ""), f["cliente"], f["peso"] or "", f.get("direccion", ""),
                    texto_viaje(f["viaje"], puntos[f["viaje"]]), v.get("chofer") or "POR DEFINIR", v.get("auxiliares") or ""]
            for j, x in enumerate(vals, 1):
                c = ws.cell(r, j, x)
                c.alignment, c.border = centro, borde
            r += 1
        ws.merge_cells(start_row=ini, start_column=1, end_row=r - 1, end_column=1)
        c = ws.cell(ini, 1, (cats.get(v["placa"]) or v["placa"]).replace(" ", "\n", 1))
        c.alignment, c.font, c.fill = centro, negrita, gris
        for j in range(1, len(cab) + 1):  # línea gruesa entre vehículos
            ws.cell(r - 1, j).border = Border(left=fino, right=fino, top=fino, bottom=grueso)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
