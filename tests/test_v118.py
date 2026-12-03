"""V118 (03-dic-2026): «ya figura, pero solo desde el perfil de Coordinador de Distribución: los cambios deben poder
visualizarse desde todos los perfiles que tengan acceso». Los viajes de la unidad (1er y 2do viaje) se ven igual en
todas las pantallas de rutas de cada perfil que puede abrirlas. Solo datos ficticios."""
from app.models import Role, User

from .test_v105 import _manana
from .test_v114 import _archivo
from .test_v64 import _cliente

PANTALLAS = ["/distribucion/recorridos?fecha={f}", "/distribucion/?fecha={f}", "/distribucion/ruta/{r2}",
             "/operacion/despacho?fecha={f}", "/distribucion/rastreo?fecha={f}", "/distribucion/seguridad/hoy?fecha={f}",
             "/distribucion/mi-ruta", "/distribucion/mis-entregas", "/operacion/flota/cargas?fecha={f}"]


def test_todos_los_perfiles_con_acceso_ven_los_viajes(app, s, U, new_order, tmp_path):
    from app.services import rutas_excel as rx
    man = _manana()
    a, b = new_order([("PT-901", 3)]), new_order([("PT-901", 1)])
    a.fecha_compromiso = b.fecha_compromiso = man
    s.commit()
    p = _archivo(tmp_path / "prog.xlsx", man, [(a.numero, a.customer.nombre, 10, "1ER VIAJE", ""),
                                                 (b.numero, b.customer.nombre, 12, "2DO VIAJE", "")])
    res = rx.procesar(U("coord.distribucion"), p, fecha_defecto=man, aplicar=True)
    s.commit()
    r2 = max(res["creadas"])
    vistos, sin = [], []
    for u in s.query(User).filter(User.activo.is_(True)).all():
        c = _cliente(app, u.username)
        for url in PANTALLAS:
            rv = c.get(url.format(f=man.isoformat(), r2=r2))
            if rv.status_code != 200:
                continue  # su perfil no abre esa pantalla
            html = rv.get_data(as_text=True)
            if f"#{r2}" not in html and f"rid={r2}" not in html and f"/ruta/{r2}" not in html and b.numero not in html:
                continue  # esa pantalla no lista estas rutas (p. ej. rastreo: solo en ruta; mi ruta: solo las propias)
            if "2do viaje" in html.lower():
                vistos.append((u.role_code, url))
            else:
                sin.append((u.role_code, url))
    assert vistos and not sin, sorted(set(sin))
    roles = {r for r, _ in vistos}
    assert {"COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "JEFE_OPERACIONES", "SISTEMAS", "LIDER_ALMACEN", "SEGURIDAD",
            "JEFE_LOGISTICA", "GERENCIA_GENERAL"} <= roles
    assert {u for _, u in vistos} >= {PANTALLAS[0], PANTALLAS[3], PANTALLAS[-1]}  # recorridos, cuadro y carga del día


def test_carga_del_dia_por_viaje_sin_sobrecarga_falsa(app, s, U, new_order, tmp_path):
    from sqlalchemy import select
    from app.models import Vehicle
    from app.services import rutas_excel as rx
    from app.services.rutas_manual import daily_loads
    man = _manana()
    v = s.execute(select(Vehicle).where(Vehicle.placa == "DEM-4T5")).scalar_one()
    kg = round(v.capacidad_kg * 0.7)  # cada viaje cabe; la suma de los dos no
    p = _archivo(tmp_path / "prog.xlsx", man, [("", "CLIENTE A DEMO", kg, "1ER VIAJE", ""),
                                                 ("", "CLIENTE B DEMO", kg, "2DO VIAJE", "")])
    rx.procesar(U("coord.distribucion"), p, fecha_defecto=man, aplicar=True)
    s.commit()
    x = next(x for x in daily_loads(man) if x["v"] is not None and x["v"].id == v.id)
    assert x["viajes"] == 2 and not x["sobrecarga"] and x["kg"] > v.capacidad_kg
    html = _cliente(app, "jefe.operaciones").get(f"/operacion/flota/cargas?fecha={man.isoformat()}").get_data(as_text=True)
    assert "2 viajes" in html and "(2do viaje)" in html
