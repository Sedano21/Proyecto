"""V17 (02-nov-2026): expedientes agrupados por cliente y despacho, nivel de servicio del mes con su detalle y
desempeño de los equipos operativos."""
from datetime import date

from flask import Blueprint, abort, g, render_template, request
from sqlalchemy import select

from ..db import db
from ..models import Customer, User
from ..services import seguimiento as seg
from .common import f_date, perm_required

bp = Blueprint("seg", __name__, url_prefix="/seguimiento")


@bp.route("/expedientes")
@perm_required("expedientes.ver")
def groups():
    vend = request.args.get("vendedor") or (str(g.user.id) if g.user.role_code == "EJECUTIVO_VENTAS" else "")
    from ..services.ov_sap import al_dia_vista
    al_dia_vista()  # V54
    grupos = seg.groups(f_date("desde"), f_date("hasta"), request.args.get("cliente") or None, vend or None)
    clientes = list(db().execute(select(Customer).order_by(Customer.nombre)).scalars())
    vendedores = list(db().execute(select(User).where(User.role_code == "EJECUTIVO_VENTAS").order_by(User.nombre)).scalars())
    return render_template("seg_expedientes.html", grupos=grupos, clientes=clientes, vendedores=vendedores,
                           f=request.args, vend=vend)


@bp.route("/expedientes/cliente/<int:cid>")
@perm_required("expedientes.ver")
def customer_docs(cid):
    """V30: guías, facturas y notas de crédito del cliente."""
    from ..services import v30
    c = db().get(Customer, cid) or abort(404)
    if g.user.role_code == "EJECUTIVO_VENTAS" and c.vendedor_id not in (None, g.user.id):
        abort(403)
    d = v30.documentos_cliente(c, f_date("desde"), f_date("hasta"))
    ver = request.args.get("ver", "guias")
    ver = ver if ver in ("guias", "facturas", "notas") else "guias"
    from .common import paginate
    lista = paginate(d[{"guias": "guias", "facturas": "facturas", "notas": "notas_credito"}[ver]])  # V32
    return render_template("v30_docs_cliente.html", c=c, d=d, ver=ver, lista=lista, f=request.args)


@bp.route("/expedientes/<int:cid>/<fecha>")
@perm_required("expedientes.ver")
def group(cid, fecha):
    try:
        f = date.fromisoformat(fecha)
    except ValueError:
        abort(404)
    c = db().get(Customer, cid) or abort(404)
    from ..services.ov_sap import al_dia_vista
    al_dia_vista(seg.group_detail(cid, f))  # V54
    ovs = seg.group_detail(cid, f)
    from ..services.finance import order_documents
    modo = request.args.get("certificados", "producto")
    from ..models import RouteStop
    from ..services.ov_sap import facturas_de, guias_de  # V70: guías y facturas de SAP de cada OV, para ver e imprimir
    firmadas = {}
    for st in db().execute(select(RouteStop).where(RouteStop.order_id.in_([o.id for o in ovs] or [0]))).scalars():
        if st.guia_firmada_path or st.foto_path:
            firmadas.setdefault(st.order_id, []).append(st)
    from ..services.ov_sap import resumen_documentos
    gds, fds = guias_de(ovs), facturas_de(ovs)
    return render_template("seg_expediente.html", c=c, fecha=f, ovs=ovs, docs={o.id: order_documents(o) for o in ovs},
                           guias=gds, facturas=fds, firmadas=firmadas,
                           resumen=resumen_documentos([g for gs in gds.values() for g in gs], [x for xs in fds.values() for x in xs]),
                           avance={o.id: seg.progress(o) for o in ovs}, area={o.id: seg.order_area(o) for o in ovs},
                           retraso={o.id: seg.delay(o) for o in ovs}, certs=seg.group_certificates(ovs, modo != "consolidado"),
                           modo=modo, imprimir=request.args.get("imprimir") == "1")


@bp.route("/servicio")
@perm_required("indicadores.servicio", "informes.comercial")
def service():
    canal = (request.args.get("canal") or "").strip()  # V30: por canal o en general
    desde, hasta = f_date("desde"), f_date("hasta")  # V44: también una semana o un grupo de días
    if desde and hasta and hasta < desde:
        desde, hasta = hasta, desde
    d = seg.service_month(f_date("mes") or None, request.args.get("cliente") or None, request.args.get("vendedor") or None,
                          desde=desde if desde and hasta else None, hasta=hasta if desde and hasta else None, canal=canal)
    ver = request.args.get("ver", "")
    filas = d["filas"]
    filtros = {"otif_no": lambda x: not x["otif"], "otif_si": lambda x: x["otif"],
               "tarde": lambda x: x["salio"] and not x["a_tiempo"], "incompletas": lambda x: x["salio"] and not x["completo"],
               "pendientes": lambda x: not x["salio"]}
    if ver in filtros:
        filas = [x for x in filas if filtros[ver](x)]
    clientes = list(db().execute(select(Customer).order_by(Customer.nombre)).scalars())
    anterior = None
    if d.get("fuente") == "SAP":  # V43: el mismo periodo del año anterior, con el historial de SAP
        def _menos_un_anio(x):
            try:
                return x.replace(year=x.year - 1)
            except ValueError:
                return x.replace(year=x.year - 1, day=28)
        anterior = seg.service_month_sap(_menos_un_anio(d["desde"]), _menos_un_anio(d["hasta"]),
                                         request.args.get("cliente") or None, canal)
        if not anterior["universo"]:
            anterior = dict(anterior, vacio=True)
        # V75: si se compara el OTIF con el año anterior, también la venta
        anterior = dict(anterior, venta=seg.venta_periodo_sap(_menos_un_anio(d["desde"]), _menos_un_anio(d["hasta"]),
                                                              request.args.get("cliente") or None, canal),
                        venta_hoy=seg.venta_periodo_sap(d["desde"], d["hasta"], request.args.get("cliente") or None, canal))
    return render_template("seg_servicio.html", d=d, filas=filas, ver=ver, f=request.args, clientes=clientes, canal=canal,
                           anterior=anterior)


@bp.route("/desempeno")
@perm_required("desempeno.equipo")
def performance():
    hoy = date.today()
    desde, hasta = f_date("desde") or hoy, f_date("hasta") or hoy
    if hasta < desde:
        desde, hasta = hasta, desde
    from ..services.attendance import visible_areas
    areas = visible_areas(g.user)
    tiempos = seg.response_times(f_date("t_desde"), f_date("t_hasta"))
    equipo = seg.team_performance(desde, hasta, None if areas is None or g.user.role_code in ("JEFE_OPERACIONES",) else
                                  (areas | {"Almacén", "Distribución"} if g.user.role.area == "Logística" else areas))
    return render_template("seg_desempeno.html", tiempos=tiempos, equipo=equipo, f=request.args)


@bp.route("/desempeno-personas")
@perm_required("desempeno.personas", "desempeno.equipo")
def people_performance():
    """V27: rendimiento e indicadores de desempeño por persona (Gestión Humana y jefaturas)."""
    from ..services import desempeno_personas as dp
    d = dp.por_persona(f_date("desde"), f_date("hasta"), request.args.get("area", ""))
    return render_template("desempeno_personas.html", d=d, f=request.args)
