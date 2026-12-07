"""V140 (07-dic-2026): canales comerciales a cargo de cada usuario de Comercial.

«Cada ejecutivo debe tener asignado su canal en el sistema por el Jefe Comercial; solo el Jefe Comercial lo puede
cambiar. El Jefe Comercial y el Coordinador Comercial también pueden estar a cargo de canales. Un ejecutivo puede tener
varios canales a la vez.»

Los canales son los mismos de las listas de precios y de la ficha del cliente (`prices.canales`)."""
from sqlalchemy import select

from ..db import db
from ..models import User
from .core import BusinessError, audit, has_perm

ROLES_CON_CANAL = ("EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS")
PERMISO = "canales.asignar"


def usuarios():
    """Usuarios activos que pueden estar a cargo de canales: ejecutivos, coordinadores y jefes comerciales."""
    orden = {r: i for i, r in enumerate(ROLES_CON_CANAL)}
    us = db().execute(select(User).where(User.role_code.in_(ROLES_CON_CANAL), User.activo.is_(True))).scalars()
    return sorted(us, key=lambda u: (orden.get(u.role_code, 9), (u.nombre or "").upper()))


def canales_de(usuario):
    return [str(c).strip().upper() for c in ((usuario.canales if usuario else None) or []) if str(c).strip()]


def asignar(user, usuario, canales):
    """Solo el Jefe Comercial (permiso «canales.asignar») asigna o cambia los canales de un usuario comercial."""
    from .prices import canales as todos
    if not has_perm(user, PERMISO):
        raise BusinessError("Solo el Jefe Comercial asigna o cambia los canales de los ejecutivos.")
    if usuario is None or usuario.role_code not in ROLES_CON_CANAL:
        raise BusinessError("Solo se asignan canales a ejecutivos, coordinadores y jefes comerciales.")
    validos = set(todos())
    limpios = sorted({str(c).strip().upper() for c in canales if str(c).strip()})
    otros = [c for c in limpios if c not in validos]
    if otros:
        raise BusinessError(f"Canal no registrado: {', '.join(otros)}. Los canales se agregan en Configuración.")
    antes = canales_de(usuario)
    usuario.canales = limpios
    audit(user, "CANALES_ASIGNADOS", "User", usuario.username, {"antes": antes, "despues": limpios})
    return limpios


def por_canal():
    """{canal: [usuarios a cargo]} para ver de un vistazo qué canal no tiene responsable."""
    from .prices import canales as todos
    out = {c: [] for c in todos()}
    for u in usuarios():
        for c in canales_de(u):
            out.setdefault(c, []).append(u)
    return out



# ------------------------------------------------------------------ V148: qué clientes ve cada ejecutivo
# Respuestas de Comercial (07-dic-2026): 1) el ejecutivo sin canales asignados sigue viendo lo de hoy, pero el Jefe
# Comercial sí o sí tiene que asignarlos (aviso diario); 2) un cliente puede tener varios canales; si SAP no los trae,
# los asignan el Jefe o el Coordinador Comercial; 3) el ejecutivo solo ve los clientes de su canal o canales;
# 5) el Coordinador Comercial ve todos (hace seguimiento) aunque también tenga un canal.
PERMISO_CLIENTES = "clientes.canales"


def canales_cliente(c):
    """Canales del cliente: los asignados más el de precios (o el de su grupo de SAP)."""
    from .prices import channel_of
    out = {str(x).strip().upper() for x in (c.canales or []) if str(x).strip()}
    cp = (channel_of(c) or "").strip().upper()
    if cp:
        out.add(cp)
    return out


def canales_que_limitan(user):
    """Los canales que limitan lo que ve el usuario, o None si ve todos los clientes (Jefe, Coordinador, otras áreas y
    el ejecutivo que aún no tiene canales asignados)."""
    if user is None or user.role_code != "EJECUTIVO_VENTAS":
        return None
    propios = set(canales_de(user))
    return propios or None


def ve_cliente(user, c):
    lim = canales_que_limitan(user)
    return lim is None or bool(canales_cliente(c) & lim)


def filtrar(user, clientes):
    lim = canales_que_limitan(user)
    return list(clientes) if lim is None else [c for c in clientes if canales_cliente(c) & lim]


def asignar_canales_cliente(user, c, canales):
    from .prices import canales as todos
    if not has_perm(user, PERMISO_CLIENTES):
        raise BusinessError("Los canales del cliente los asignan el Jefe o el Coordinador Comercial.")
    validos = set(todos())
    limpios = sorted({str(x).strip().upper() for x in canales or [] if str(x).strip()})
    otros = [x for x in limpios if x not in validos]
    if otros:
        raise BusinessError(f"Canal no registrado: {', '.join(otros)}.")
    antes = list(c.canales or [])
    c.canales = limpios
    audit(user, "CLIENTE_CANALES", "Customer", c.id, {"antes": antes, "despues": limpios})
    return limpios


def asignar_en_bloque(user, cliente_ids, canales):
    from ..models import Customer
    n = 0
    for i in cliente_ids or []:
        if str(i).isdigit():
            c = db().get(Customer, int(i))
            if c is not None:
                asignar_canales_cliente(user, c, sorted(set(c.canales or []) | {str(x).strip().upper() for x in canales or []}))
                n += 1
    if not n:
        raise BusinessError("Marque al menos un cliente.")
    if not [x for x in canales or [] if str(x).strip()]:
        raise BusinessError("Marque al menos un canal.")
    return n


def clientes_sin_canal(limite=None):
    from ..models import Customer
    q = select(Customer).where(Customer.es_prospecto.is_(False), Customer.excluido.is_(False)).order_by(Customer.nombre)
    out = [c for c in db().execute(q).scalars() if not canales_cliente(c)]
    return out[:limite] if limite else out


def ejecutivos_sin_canal():
    return [u for u in usuarios() if u.role_code == "EJECUTIVO_VENTAS" and not canales_de(u)]


def avisar_pendientes(hoy=None):
    """Aviso diario al Jefe Comercial mientras haya ejecutivos sin canal (y cuántos clientes aún no tienen canal)."""
    from datetime import date
    from . import alerts
    hoy = hoy or date.today()
    ej = ejecutivos_sin_canal()
    if not ej:
        return 0
    sin = len(clientes_sin_canal())
    alerts.emit("EJECUTIVO_SIN_CANAL", f"{len(ej)} ejecutivo(s) sin canal asignado",
                "Asigne sus canales en Comercial → Canales por ejecutivo: " + ", ".join(u.nombre for u in ej)
                + (f". Además hay {sin} cliente(s) sin canal." if sin else "."), "User", "",
                dedup_key=f"EJEC_SIN_CANAL:{hoy.isoformat()}")
    return len(ej)
