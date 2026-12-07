"""V143 (07-dic-2026): «Mi ruta» como la única pantalla del chofer.

Observaciones del usuario (foto del celular del chofer en «Carga de unidades»):
- «está todo machucado las letras»: la lista de personas que cargan se veía apretada (corregido en style.css).
- «allí donde selecciona debería ser automático designado quién es el que está en la carga por parte de almacén, es
  decir debería estar con check el almacén y montacarguista; en caso que no salga porque en almacén no lo actualizaron,
  entonces que el chofer lo marque».
- «no sale botón para pasar al siguiente paso, que es salida, pero debería habilitarse el botón cuando ya colocó lo que
  es necesario».
- «en mis rutas paso a paso solo sale el detalle y en carga de unidades no sale el detalle de la carga: los choferes
  deben manejar una sola vista… necesitan ver la guía (como botones)… y editar el producto en caso que se cargue otra
  cosa o esté yendo menos… un cliente puede no salir completo o salir incompleto… el chofer solo maneja el concepto de
  guías, OV no saben».
"""
from sqlalchemy import select

from ..db import db
from ..models import PickingTask, User
from ..models import now
from .core import BusinessError, has_perm


def _ids_de(valor):
    out = []
    for x in valor or []:
        x = x.get("id") if isinstance(x, dict) else x
        if str(x).isdigit() and int(x) not in out:
            out.append(int(x))
    return out


def cargadores_sugeridos(route):
    """Quiénes de Almacén están en la carga de la ruta: los asignados al picking de sus pedidos (auxiliares, líder y
    montacarguista). Si Almacén ya respondió, los que respondió."""
    rs = (route.aviso_carga or {}).get("respuesta") or {}
    if rs.get("asignados"):
        return _ids_de(rs["asignados"])
    oids = [st.order_id for st in route.stops]
    ids = []
    if oids:
        for t in db().execute(select(PickingTask).where(PickingTask.order_id.in_(oids))).scalars():
            for i in _ids_de(t.asignados):
                if i not in ids:
                    ids.append(i)
    return ids


def personal_para_marcar(route):
    """Personal de Almacén que el chofer puede marcar: el del almacén donde carga más los sugeridos (aunque sean de otro
    almacén), sin repetir; primero los sugeridos."""
    from .carga_v70 import almacenes_de, personal_de
    sug = cargadores_sugeridos(route)
    gente = {u.id: u for k in almacenes_de(route) for u in personal_de(k)}
    for i in sug:
        if i not in gente:
            u = db().get(User, i)
            if u is not None and u.activo:
                gente[i] = u
    return sorted(gente.values(), key=lambda u: (u.id not in sug, u.role_code != "MONTACARGUISTA", (u.nombre or "").upper()))


def marcar_quienes_cargan(user, route, ids, nota=""):
    """Quiénes cargan: lo registra Almacén o, si Almacén no lo actualizó, el chofer (queda marcado «por el chofer»)."""
    from .carga_v70 import _es_chofer, responder
    if not (route.aviso_carga or {}).get("lista"):
        raise BusinessError("Primero avise que la unidad está lista para cargar.")
    r = responder(user, route, ids, nota)
    if _es_chofer(route, user):
        ac = dict(route.aviso_carga or {})
        ac["respuesta"] = dict(ac.get("respuesta") or {}, por_chofer=True)
        route.aviso_carga = ac
    return r


def validacion_chofer(route, user):
    """Cuando el chofer revisó todas las guías en «Mi ruta», queda como su validación de la carga (la que el
    auxiliar o el almacén necesitan antes de confirmar «camión cargado»)."""
    chk = (route.aviso_carga or {}).get("checklists") or {}
    oids = [str(st.order_id) for st in route.stops]
    if not oids or any(o not in chk for o in oids):
        return None
    lineas, difs = [], []
    for st in route.stops:
        c = chk[str(st.order_id)]
        from .ruta_chofer_v73 import guia_de
        guia = guia_de(st)
        for ln in c.get("lineas") or []:
            lineas.append({"guia": guia, "producto": ln.get("producto"), "preguia": ln.get("preguia"),
                           "cantidad": ln.get("cargado"), "lote_ok": True, "presentacion_ok": True, "producto_ok": True})
            if not ln.get("ok"):
                difs.append(f"Guía {guia} {ln.get('producto')}: guía {ln.get('preguia'):g}, sube {ln.get('cargado'):g}")
        for x in c.get("extras") or []:
            difs.append(f"Guía {guia}: sube además {x.get('cantidad'):g} de {x.get('producto')}")
        if c.get("no_sale"):
            difs.append(f"Guía {guia}: el cliente no sale")
    route.carga_chofer = {"user": user.nombre, "user_id": user.id, "ts": now().isoformat(timespec="minutes"),
                          "lineas": lineas, "diferencias": difs, "conforme": not difs, "origen": "Mi ruta (guía por guía)",
                          "observacion": ""}
    return route.carga_chofer


def requisitos_salida(route, user):
    """Lo que falta para salir, en el orden en que se hace, con quién lo hace. El botón de salida del chofer (su visto
    bueno) se habilita cuando lo suyo está hecho y Almacén confirmó la carga."""
    from .carga_v70 import novedades_abiertas, obs_calidad_abiertas
    from .despacho import VB_LABEL, missing_exit_approvals, roles_vb_de
    ac = route.aviso_carga or {}
    chk = ac.get("checklists") or {}
    n_guias = len(route.stops)
    revisadas = sum(1 for st in route.stops if str(st.order_id) in chk)
    nov, ocal = novedades_abiertas(route), obs_calidad_abiertas(route)
    vb = route.vistos_buenos or {}
    items = [
        {"texto": "Avisé que la unidad está lista", "ok": bool(ac.get("lista")), "quien": "usted"},
        {"texto": "Quiénes cargan", "ok": bool(ac.get("respuesta")), "quien": "Almacén (o usted)"},
        {"texto": f"Guías revisadas ({revisadas} de {n_guias})", "ok": n_guias > 0 and revisadas == n_guias, "quien": "usted"},
    ]
    if nov:
        items.append({"texto": f"Faltantes o sobrantes por resolver ({len(nov)})", "ok": False, "quien": "Almacén"})
    if ocal:
        items.append({"texto": f"Observación de calidad por aprobar ({len(ocal)})", "ok": False, "quien": "Calidad"})
    items.append({"texto": "Camión cargado (carga confirmada)", "ok": bool(route.carga_validada),
                  "quien": "Auxiliar de despacho o Almacén"})
    chofer_ok = "CHOFER" in vb
    items.append({"texto": "Mi visto bueno de salida", "ok": chofer_ok, "quien": "usted", "boton": True})
    for rol in missing_exit_approvals(route):
        if rol != "CHOFER":
            items.append({"texto": f"Visto bueno: {VB_LABEL.get(rol, rol)}", "ok": False, "quien": VB_LABEL.get(rol, rol)})
    items.append({"texto": "Autorización de salida", "ok": route.estado == "EN_RUTA", "quien": "Líder Operativo"})
    previos = [x for x in items[:3]] + [x for x in items if x["texto"].startswith(("Faltantes", "Observación", "Camión"))]
    puede = (not chofer_ok and "CHOFER" in roles_vb_de(route, user) and all(x["ok"] for x in previos))
    falta = [x["texto"] for x in previos if not x["ok"]]
    return {"items": items, "puede_vb": puede, "falta": falta, "vb_dado": chofer_ok}
