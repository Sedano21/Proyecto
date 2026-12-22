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
from .core import param, BusinessError, audit, has_perm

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
                          "viaje": viaje, "ov": str(f.get("ov") or "").strip()[:30],
                          "traslado": str(f.get("traslado") or "").strip()[:12],
                          "entrega": str(f.get("entrega") or "").strip()[:10]})  # V301: fecha de despacho de la OV
        placa = str(v.get("placa") or "").strip()[:40]
        tipo = v.get("tipo") if v.get("tipo") in ("EXTERNO", "RECOJO") else ""
        # V299: los vehículos registrados, EXTERNO y RECOJO EN PLANTA están siempre en la hoja: solo se guarda lo que
        # tiene clientes
        if not filas:
            continue
        out.append({"placa": placa or ("EXTERNO" if tipo == "EXTERNO" else "RECOJO EN PLANTA" if tipo == "RECOJO"
                                       else "POR DEFINIR"),
                    "tipo": tipo, "empresa": str(v.get("empresa") or "").strip()[:80] if tipo == "EXTERNO" else "",
                    "chofer": str(v.get("chofer") or "").strip()[:80] if tipo != "RECOJO" else "",
                    "auxiliares": str(v.get("auxiliares") or "").strip()[:160] if tipo != "RECOJO" else "",
                    "filas": filas})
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
    ya_tr = {str(f.get("traslado")) for v in (data or {}).get("vehiculos") or [] for f in v.get("filas") or []
             if f.get("traslado")}
    ovs, tras = [], []
    from .picking_cliente import guiada
    # V291: «lo primero que tienen que salir es los clientes con OV para despacho con esa fecha» (se programa un día
    # antes): primero las OV de ese día por cliente, luego las atrasadas y al final los traslados
    for o in ov_por_programar(fecha):
        num = o.sap_docnum or o.numero
        if num in ya or o.numero in ya:
            continue
        atrasada = bool(o.fecha_compromiso and o.fecha_compromiso < fecha)
        ovs.append({"ov": num, "cliente": o.customer.nombre if o.customer else "", "peso": round(order_weight_kg(o)[0] or 0, 2),
                    "direccion": " ".join(x for x in (o.distrito, o.direccion) if x)[:160] or (o.direccion or ""),
                    "entrega": o.fecha_compromiso.strftime("%d/%m") if o.fecha_compromiso else "",
                    "atrasada": atrasada, "guiada": guiada(o)})
    # V299: «también debemos poder jalar recojo en planta»: las OV que el cliente recoge (no van en una ruta)
    from ..models import SalesOrder
    from .rutas_excel import ESTADOS_PROGRAMABLES
    for o in db().execute(select(SalesOrder).where(SalesOrder.estado.in_(ESTADOS_PROGRAMABLES),
                                                   SalesOrder.modalidad_entrega == "RECOJO")).scalars():
        if o.fecha_compromiso is not None and o.fecha_compromiso > fecha:
            continue
        num = o.sap_docnum or o.numero
        if num in ya or o.numero in ya:
            continue
        ovs.append({"ov": num, "cliente": o.customer.nombre if o.customer else "", "peso": round(order_weight_kg(o)[0] or 0, 2),
                    "direccion": "RECOJO EN PLANTA", "recojo": True,
                    "entrega": o.fecha_compromiso.strftime("%d/%m") if o.fecha_compromiso else "",
                    "atrasada": bool(o.fecha_compromiso and o.fecha_compromiso < fecha)})
    ovs.sort(key=lambda f: (f["atrasada"], f["cliente"], f["ov"]))
    # V290: «recuerda que también se programan los traslados»: los traslados entre almacenes por programar
    from .orders import kg_unidad
    from .rutas_manual import open_transfers
    for t in open_transfers():
        if str(t.id) in ya_tr:
            continue
        lot = t.lot
        p = lot.product if lot is not None else None
        kg = round((t.cantidad or 0) * (kg_unidad(p) if p else 1), 2)
        orig = lot.warehouse_code if lot is not None else ""
        tras.append({"traslado": str(t.id), "ov": "", "cliente": f"Traslado {orig} → {t.destino_code}",
                     "peso": kg, "direccion": _dir_almacen(t.destino_code),
                     "detalle": f"{lot.product_code if lot is not None else ''} · lote {lot.lote if lot is not None else ''}"})
    return ovs + tras


def _dir_almacen(code):
    from .guia_formato import direccion_almacen
    try:
        return direccion_almacen(code)[:160]
    except Exception:  # noqa: BLE001
        return code or ""


def buscar(q, limite=30):
    """V290/V301: «el buscador debe poder seleccionar de otras fechas (atrasadas o adelantadas) y también las que han
    sido guiadas»: cualquier OV abierta que se pueda programar (de cualquier fecha) y las ya guiadas de los últimos
    «programacion_buscar_guiadas_dias» días (60), por número, N° SAP o cliente (sin tildes)."""
    import unicodedata
    from datetime import timedelta
    from ..models import SalesOrder
    from .orders import order_weight_kg
    from .picking_cliente import guiada
    from .rutas_excel import ov_por_programar

    def _n(t):
        return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()
    pal = [p for p in _n(q).split() if p]
    if not pal:
        return []
    cand = list(ov_por_programar(date(9999, 12, 31)))
    ids = {o.id for o in cand}
    desde = date.today() - timedelta(days=60)
    for o in db().execute(select(SalesOrder).where(SalesOrder.estado.in_(("DESPACHADA", "ENTREGA_PARCIAL", "PREPARADA",
                                                                          "EN_PREPARACION")),
                                                   SalesOrder.fecha_compromiso >= desde)).scalars():
        if o.id not in ids and guiada(o):
            cand.append(o)
            ids.add(o.id)
    out = []
    for o in cand:
        k = _n(f"{o.numero} {o.sap_docnum or ''} {o.customer.nombre if o.customer else ''}")
        if all(p in k for p in pal):
            out.append({"ov": o.sap_docnum or o.numero, "cliente": o.customer.nombre if o.customer else "",
                        "peso": round(order_weight_kg(o)[0] or 0, 2),
                        "direccion": " ".join(x for x in (o.distrito, o.direccion) if x)[:160] or (o.direccion or ""),
                        "entrega": o.fecha_compromiso.strftime("%d/%m/%Y") if o.fecha_compromiso else "",
                        "guiada": guiada(o), "recojo": (o.modalidad_entrega or "") == "RECOJO"})
            if len(out) >= limite:
                break
    return out


def info_ov(numero):
    """V301: «un ojito para que se despliegue un pop-up y revise si no está seguro»: lo principal de la OV."""
    from ..models import SalesOrder
    from .orders import kg_unidad, order_weight_kg
    from .picking_cliente import guiada
    n = str(numero or "").strip()
    if not n:
        return None
    o = db().execute(select(SalesOrder).where((SalesOrder.numero == n) | (SalesOrder.sap_docnum == n))).scalars().first()
    if o is None:
        return None
    lineas = [{"codigo": l.product_code, "descripcion": (l.product.descripcion if l.product else "") or "",
               "cantidad": l.cantidad or 0, "um": (l.product.um if l.product else "") or "",
               "kg": round((l.cantidad or 0) * kg_unidad(l.product), 2), "despachado": l.despachado or 0}
              for l in o.lines if l.activa]
    pg = o.preguia or {}
    return {"ov": o.sap_docnum or o.numero, "numero": o.numero, "cliente": o.customer.nombre if o.customer else "",
            "ruc": (o.customer.ruc if o.customer else "") or "", "estado": o.estado,
            "entrega": o.fecha_compromiso.strftime("%d/%m/%Y") if o.fecha_compromiso else "",
            "direccion": " ".join(x for x in (o.direccion, o.distrito) if x), "modalidad": o.modalidad_entrega or "",
            "oc": o.oc_numero or "", "kg": round(order_weight_kg(o)[0] or 0, 2), "guiada": guiada(o),
            "guia": ((pg.get("sap") or {}).get("docnum") or ""), "lineas": lineas, "oid": o.id}


def _motivo_no_disponible(v):
    """V297: «¿por qué sale no disponible?»: una avería grave sin cerrar la saca de servicio; si no, la marcaron así
    en Distribución → Flota (o se cargó sin capacidad)."""
    if v.disponible:
        return ""
    from ..models import Breakdown
    b = db().execute(select(Breakdown).where(Breakdown.vehicle_id == v.id, Breakdown.severidad == "ALTA",
                                             Breakdown.estado != "CERRADA").order_by(Breakdown.id.desc())).scalars().first()
    if b is not None:
        return f"avería grave sin cerrar ({b.ts:%d/%m}): {(b.descripcion or '')[:60]}" if getattr(b, "ts", None) else \
            f"avería grave sin cerrar: {(b.descripcion or '')[:60]}"
    if not (v.capacidad_kg or 0) > 0:
        return "sin capacidad registrada en Flota"
    return "marcada «Disponible: No» en Distribución → Flota"


def catalogos():
    from .rutas_excel import _auxiliares, _choferes, _vehiculos
    from ..models import Driver
    choferes = {d.id: d.nombre for d in db().execute(select(Driver)).scalars()}
    return {"vehiculos": [{"placa": v.placa, "marca": (v.marca or "").upper(),
                           "nombre": " ".join(x for x in ((v.marca or "").upper(), v.modelo or "", v.descripcion or "") if x).strip(),
                           "capacidad": v.capacidad_kg, "chofer": choferes.get(v.conductor_habitual_id, ""),
                           "disponible": bool(v.disponible), "motivo": _motivo_no_disponible(v)} for v in _vehiculos()],
            "choferes": [c.nombre for c in _choferes()], "auxiliares": [u.nombre for u in _auxiliares()],
            # V306: apodos (para mostrarlos junto al nombre en las listas)
            "apodos": {v: k for k, v in (param("apodos_personal", {}) or {}).items() if k and v}}


def texto_viaje(viaje, punto):
    return f"{ORD.get(viaje, str(viaje))} VIAJE - {ORD.get(punto, str(punto))} PTO"


def excel(fecha, data, para_rutas=False):
    """El Excel con el mismo formato que usa Distribución. para_rutas (V299): sin el bloque RECOJO EN PLANTA (el cliente
    recoge: no va en una ruta)."""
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
    cab = ["PLACA", "OV", "TRASLADO", "CLIENTE", "PESO", "DIRECCIÓN", "N° VIAJE", "CHÓFER", "AUXILIAR(ES)"]
    anchos = [18, 12, 11, 34, 10, 30, 22, 20, 24]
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
        if not filas or (para_rutas and v.get("tipo") == "RECOJO"):
            continue
        ini = r
        puntos = {}
        for f in filas:
            puntos[f["viaje"]] = puntos.get(f["viaje"], 0) + 1
            vals = ["", f.get("ov", ""), f.get("traslado", ""), f["cliente"], f["peso"] or "", f.get("direccion", ""),
                    texto_viaje(f["viaje"], puntos[f["viaje"]]), v.get("chofer") or "POR DEFINIR", v.get("auxiliares") or ""]
            for j, x in enumerate(vals, 1):
                c = ws.cell(r, j, x)
                c.alignment, c.border = centro, borde
            r += 1
        ws.merge_cells(start_row=ini, start_column=1, end_row=r - 1, end_column=1)
        if v.get("tipo") == "EXTERNO":  # V299: «EXTERNO - ECOFER» (el importador lo reconoce como transporte externo)
            txt = "EXTERNO" + (f" - {v['empresa']}" if v.get("empresa") else "") + (
                f"\n{v['placa']}" if v.get("placa") and v["placa"] != "EXTERNO" else "")
        elif v.get("tipo") == "RECOJO":
            txt = "RECOJO EN\nPLANTA"
        else:
            txt = (cats.get(v["placa"]) or v["placa"]).replace(" ", "\n", 1)
        c = ws.cell(ini, 1, txt)
        c.alignment, c.font, c.fill = centro, negrita, gris
        for j in range(1, len(cab) + 1):  # línea gruesa entre vehículos
            ws.cell(r - 1, j).border = Border(left=fino, right=fino, top=fino, bottom=grueso)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
