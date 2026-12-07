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
