"""V86 (30-nov-2026): simulador de práctica por rol.

Pedido del usuario: «un simulador de prueba solo para cada rol: un flujo de prueba para que vayan practicando, pero solo
habilitado para su rol».

Cómo funciona:
- Cada ejercicio corresponde a un perfil (rol). La persona solo ve y solo puede ejecutar los ejercicios de su perfil.
- El ejercicio prepara datos ficticios (cliente, producto, OV, guía o trabajo «DE PRÁCTICA»). Luego ejecuta la misma
  lógica del sistema con lo que la persona escribió y le muestra el resultado: lo que habría pasado, o el aviso que le
  daría el sistema si algo falta o está mal.
- Todo ocurre dentro de un punto de restauración de la base de datos, que se deshace al terminar. No queda nada
  guardado, no se envían alertas, notificaciones ni correos, y no se conecta a SAP.
- Solo queda en la auditoría que la persona practicó (qué ejercicio y si le salió bien), para que su jefe sepa quién
  ya practicó.
"""
from datetime import date, datetime, timedelta

from ..db import db
from .core import BusinessError, audit


class _Deshacer(Exception):
    """Se lanza al final del ensayo para deshacer todo lo hecho dentro del punto de restauración."""


# ------------------------------------------------------------------ datos ficticios
def _producto():
    from ..models import Product
    p = db().get(Product, "PRACT-001")
    if p is None:
        p = Product(code="PRACT-001", descripcion="PRODUCTO DE PRÁCTICA 25 KG", um="UNIDAD", peso_kg=25, tipo="PT")
        db().add(p)
        db().flush()
    return p


def _cliente():
    from sqlalchemy import select
    from ..models import Customer
    c = db().execute(select(Customer).where(Customer.ruc == "00000000000")).scalars().first()
    if c is None:
        c = Customer(ruc="00000000000", nombre="CLIENTE DE PRÁCTICA S.A.C.")
        db().add(c)
        db().flush()
    return c


def _ov(cantidad=20, muestra=False):
    from ..models import SalesOrder, SalesOrderLine
    p, c = _producto(), _cliente()
    o = SalesOrder(numero=f"PRACT-{datetime.now():%H%M%S%f}", customer_id=c.id, fecha_compromiso=date.today(),
                   estado="DESPACHADA", oc_numero="OC-PRACTICA-1", tipo_venta="MUESTRA" if muestra else "VENTA")
    db().add(o)
    db().flush()
    l = SalesOrderLine(order_id=o.id, product_code=p.code, cantidad=cantidad)
    db().add(l)
    db().flush()
    l.despachado = cantidad
    db().refresh(o)
    return o


def _num(v, nombre):
    try:
        return float(str(v or "").replace(",", "."))
    except ValueError:
        raise BusinessError(f"{nombre}: escriba un número.") from None


# ------------------------------------------------------------------ ejercicios
def _ej_devolucion(user, form):
    from . import devoluciones as dev
    o = _ov(20)
    r = dev.create_for(o, user, "PARCIAL", lineas=[{"line_id": o.lines[0].id, "devuelto": 5}])
    q = form.get("devuelve")
    dev.validar_chofer(user, r, {str(o.lines[0].id): q}, form.get("observacion", ""))
    r.estado, r.recibido = "CONFORME", [{"line_id": o.lines[0].id, "cantidad": _num(q, "Devuelve")}]
    dev.registrar_ingreso_sap(user, r, form.get("numero_sap", ""))
    return (f"Bien: el chofer confirmó {float(q):g} de 5 según la guía; Almacén recibió y usted anotó el ingreso "
            f"{r.sap_ingreso['numero']} de SAP. La OV {o.numero} quedó como entrega parcial (no como despachada completa).")


def _guia(sap_ok=False, lote="L-ERRADO"):
    from ..models import SunatGuide
    g = SunatGuide(serie="T999", numero=datetime.now().strftime("%H%M%S"), lineas=[
        {"codigo": "PRACT-001", "descripcion": "PRODUCTO DE PRÁCTICA", "lote": lote, "cantidad": 12, "fp": "", "fv": ""}],
        sap_ov="000000", archivo="", estado="REGISTRADA", inventario={}, sap={"estado": "OK"} if sap_ok else {},
        prestamo={}, destinatario="CLIENTE DE PRÁCTICA S.A.C.")
    _producto()
    db().add(g)
    db().flush()
    return g


def _ej_anular_guia(user, form):
    from . import guias_v86
    g = _guia()
    guias_v86.anular(user, g, form.get("motivo", ""))
    return f"Bien: la guía {g.serie}-{g.numero} quedó ANULADA con el motivo «{form.get('motivo')}»."


def _ej_corregir_lote(user, form):
    from werkzeug.datastructures import MultiDict
    from . import guias_sunat as gs
    g = _guia(sap_ok=True)
    gs.editar(user, g, MultiDict([("codigo", "PRACT-001"), ("lote", form.get("lote", "")), ("cantidad", form.get("cantidad", "")),
                                  ("motivo", form.get("motivo", ""))]))
    return (f"Bien: el lote quedó {g.lineas[0]['lote']} en el módulo y la guía queda marcada «corregir también en SAP». "
            "Si hubiera cambiado la cantidad, el sistema le habría pedido anular la guía y cargarla de nuevo.")


def _ej_recibir_devolucion(user, form):
    from . import devoluciones as dev
    o = _ov(20)
    r = dev.create_for(o, user, "PARCIAL", lineas=[{"line_id": o.lines[0].id, "devuelto": 5}])
    lid = str(o.lines[0].id)
    datos = {lid: {"cantidad": form.get("llego"), "presentacion_ok": "1", "danado": "1" if form.get("danado") else "0",
                   "detalle": form.get("detalle", "")}}
    difs = dev.receive(user, r, datos, ["foto_practica.jpg"] if form.get("foto") else [], form.get("observacion", ""))
    return ("Recibida con observaciones: " + "; ".join(difs) + ". Se habría avisado a Logística y Calidad.") if difs else \
        "Bien: devolución recibida conforme a la guía (5 unidades)."


def _ej_reporte_tecnico(user, form):
    from ..models import Worker, WorkOrder
    from . import mant_v86
    w = mant_v86._worker_de(user)
    if w is None:
        w = Worker(nombre=user.nombre, area="Mantenimiento", user_id=user.id)
        db().add(w)
        db().flush()
    hoy = date.today()
    wo = WorkOrder(tipo="CORRECTIVO", titulo="PRÁCTICA: cambio de fluorescente", fecha_programada=hoy, asignado_worker_id=w.id,
                   estado="TERMINADA", inicio_ts=datetime.combine(hoy, datetime.min.time()) + timedelta(hours=8),
                   fin_ts=datetime.combine(hoy, datetime.min.time()) + timedelta(hours=9), descripcion="Fluorescente",
                   fotos_antes=[], fotos_despues=[], repuestos=[], avisos=[], observacion="")
    db().add(wo)
    db().flush()
    from .mant_v86 import MaintenanceDailyReport
    from sqlalchemy import delete
    db().execute(delete(MaintenanceDailyReport).where(MaintenanceDailyReport.worker_id == w.id,
                                                      MaintenanceDailyReport.fecha == hoy))
    r = mant_v86.generar(user, w, hoy)

    class F(dict):
        def getlist(self, k):
            return self.get(k, [])
    mant_v86.guardar(user, r, F(wo=[str(wo.id)], hora_inicio=[form.get("hora_inicio", "")], hora_fin=[form.get("hora_fin", "")],
                                linea=["Oficinas"], equipo=["Fluorescente"], tipo=["CORRECTIVO"],
                                descripcion=[form.get("descripcion", "")], detalle_general=form.get("detalle_general", "")))
    mant_v86.validar(user, r)
    return f"Bien: reporte validado con {mant_v86.duracion_total(r)} min de labor; le habría llegado a su jefe."


def _ej_limpieza(user, form):
    from ..models import Worker
    from . import limpieza as lp
    w = Worker(nombre="PERSONAL DE PRÁCTICA", area="Mantenimiento")
    db().add(w)
    db().flush()
    tipo = form.get("tipo_zona") or "AREA_COMUN"
    z = lp.save_zone(user, {"nombre": f"{form.get('zona') or 'Zona de práctica'} (práctica {datetime.now():%H%M%S})",
                            "tipo_zona": tipo})
    lp.assign(user, date.today(), w.id, [z.id], form.get("veces") or 1)
    return f"Bien: «{z.nombre}» es un área común y quedó asignada {form.get('veces') or 1} vez/veces al personal de limpieza."


def _ej_fumigacion_seguridad(user, form):
    from ..models import FumigationVisit
    from . import fumigacion_visitas as fv
    v = FumigationVisit(fecha=date.today(), hora_prevista="09:00", tipo="PRODUCTO", lugar="Almacén de práctica",
                        empresa="FUMIGADORA DE PRÁCTICA", estado="PROGRAMADA", ingreso={}, salida={})
    db().add(v)
    db().flush()
    fv.registrar_ingreso(user, v, None, form.get("personas", ""), form.get("placa", ""), form.get("observacion", ""))
    return f"Bien: ingreso registrado ({v.ingreso.get('personas') or '—'} · placa {v.ingreso.get('placa') or '—'})."


def _ej_muestra(user, form):
    from . import devoluciones as dev
    o = _ov(10, muestra=True)
    r = dev.devolucion_muestra(user, o, [{"line_id": o.lines[0].id, "devuelto": form.get("vuelve")}], form.get("observacion", ""))
    return f"Bien: de 10 que salieron vuelven {r.esperado[0]['cantidad']:g}; Almacén lo recibirá. La OV no cambia de estado."


EJERCICIOS = [
    {"id": "devolucion_chofer", "titulo": "Devolución: validación del chofer e ingreso en SAP",
     "roles": ["ASIST_DISTRIBUCION", "COORD_DISTRIBUCION"],
     "objetivo": "Una ruta vuelve con 5 unidades del producto de práctica. Confirme lo que devuelve el chofer y anote el "
                 "número del ingreso que haría en SAP.",
     "campos": [("devuelve", "¿Cuánto devuelve el chofer?", "5"), ("observacion", "Observación", ""),
                ("numero_sap", "N° del ingreso en SAP", "")],
     "fn": _ej_devolucion},
    {"id": "anular_guia", "titulo": "Anular una guía SUNAT subida por error", "roles": ["ASIST_DISTRIBUCION", "COORD_DISTRIBUCION",
                                                                                     "AUX_DESPACHO"],
     "objetivo": "Se subió una guía que no correspondía. Anúlela indicando el motivo.",
     "campos": [("motivo", "Motivo", "")], "fn": _ej_anular_guia},
    {"id": "corregir_lote", "titulo": "Corregir el lote de una guía ya registrada en SAP",
     "roles": ["ASIST_DISTRIBUCION", "COORD_DISTRIBUCION"],
     "objetivo": "La guía salió con el lote L-ERRADO y 12 unidades. Corrija el lote (pruebe también cambiar la cantidad "
                 "para ver qué responde el sistema).",
     "campos": [("lote", "Lote correcto", ""), ("cantidad", "Cantidad", "12"), ("motivo", "Motivo", "")],
     "fn": _ej_corregir_lote},
    {"id": "muestra", "titulo": "Ingreso de una muestra (vuelve una parte)", "roles": ["ASIST_DISTRIBUCION",
                                                                                   "COORD_DISTRIBUCION", "VENDEDOR"],
     "objetivo": "Salieron 10 unidades de muestra. Registre cuántas vuelven.",
     "campos": [("vuelve", "¿Cuántas vuelven?", ""), ("observacion", "Observación", "")], "fn": _ej_muestra},
    {"id": "recibir_devolucion", "titulo": "Recibir una devolución en Almacén",
     "roles": ["AUX_ALMACEN", "LIDER_ALMACEN", "SUPERV_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP"],
     "objetivo": "Llega una devolución de 5 unidades según la guía. Registre lo que llegó; si hay diferencia o daño, el "
                 "sistema pide foto y detalle.",
     "campos": [("llego", "¿Cuánto llegó?", "5"), ("danado", "¿Llegó dañado? (escriba sí)", ""),
                ("detalle", "Detalle del daño", ""), ("foto", "¿Adjuntó foto? (escriba sí)", ""),
                ("observacion", "Observación", "")],
     "fn": _ej_recibir_devolucion},
    {"id": "reporte_tecnico", "titulo": "Validar mi reporte diario de mantenimiento", "roles": ["TECNICO_MANTENIMIENTO"],
     "objetivo": "Su jefe le asignó cambiar un fluorescente. Complete las horas y la descripción y valide el reporte.",
     "campos": [("hora_inicio", "Hora de inicio (HH:MM)", "08:00"), ("hora_fin", "Hora de culminación (HH:MM)", ""),
                ("descripcion", "Descripción de la labor", ""), ("detalle_general", "Detalle general", "")],
     "fn": _ej_reporte_tecnico},
    {"id": "limpieza", "titulo": "Asignar limpieza (solo áreas comunes)", "roles": ["JEFE_MANTENIMIENTO"],
     "objetivo": "Cree un área y asígnela al personal de limpieza. Pruebe con «PLANTA» para ver que no se permite.",
     "campos": [("zona", "Nombre del área", "Oficina de práctica"), ("tipo_zona", "Tipo (AREA_COMUN o PLANTA)", "AREA_COMUN"),
                ("veces", "Veces al día", "2")],
     "fn": _ej_limpieza},
    {"id": "fumigacion", "titulo": "Registrar el ingreso del equipo de fumigación", "roles": ["SEGURIDAD"],
     "objetivo": "Llega la empresa fumigadora programada por Calidad. Registre su ingreso.",
     "campos": [("personas", "Personas que ingresan", ""), ("placa", "Placa", ""), ("observacion", "Observación", "")],
     "fn": _ej_fumigacion_seguridad},
]
_POR_ID = {e["id"]: e for e in EJERCICIOS}
# prácticas que ya existían en otras pantallas
OTRAS = {"CONDUCTOR": [("Mi ruta de práctica (paso a paso, sin guardar nada)", "dist.my_route_practice")],
         "AUX_DESPACHO": [("Mi ruta de práctica (paso a paso, sin guardar nada)", "dist.my_route_practice")]}


def de_rol(user):
    """Ejercicios del perfil del usuario (solo los de su rol)."""
    return [e for e in EJERCICIOS if user.role_code in e["roles"]]


def ensayar(user, ejercicio_id, form):
    """Ejecuta el ejercicio y lo deshace. Devuelve (ok, mensaje)."""
    e = _POR_ID.get(ejercicio_id)
    if e is None:
        raise BusinessError("Ejercicio no encontrado.")
    if user.role_code not in e["roles"]:
        raise BusinessError("Este ejercicio es de otro perfil: solo puede practicar los de su rol.")
    s = db()
    ok, msg = False, ""
    try:
        with s.begin_nested():
            msg = e["fn"](user, form)
            ok = True
            raise _Deshacer()
    except _Deshacer:
        pass
    except BusinessError as ex:
        ok, msg = False, str(ex)
    s.rollback()  # nada del ensayo queda en la base
    audit(user, "PRACTICA_REALIZADA", "Practica", ejercicio_id, {"resultado": "correcto" if ok else "aviso del sistema"})
    return ok, msg
