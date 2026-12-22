"""V296: páginas lentas dicen desde dónde se repiten las consultas; Guías con detalle sin una consulta por fila."""
from datetime import date


def test_registro_dice_desde_donde_se_repite(app, s, U):
    from app.services import rendimiento
    from app.services.core import set_param
    from .test_web import login
    set_param("pagina_lenta_seg", 0.0, U("sistemas"))
    s.commit()
    c = app.test_client(); login(c, "sistemas")
    c.get("/produccion/plan")  # hace cientos de consultas a la misma tabla
    x = [x for x in rendimiento.leer(app) if x["pantalla"] == "prod.plan" or "plan" in x["ruta"]][-1]
    assert x["donde"] and all(".py:" in v for v in x["donde"].values())
    h = c.get("/sistemas/paginas-lentas").get_data(as_text=True)
    assert "¿Desde dónde?" in h


def test_guias_detalle_descripciones_en_una_consulta(app, s, U):
    from sqlalchemy import event
    from app.models import Product, SapMovement
    from app.services import guias_v86
    codes = [p.code for p in s.query(Product).limit(5)]
    for i in range(120):
        s.add(SapMovement(clave=f"T296-{i}", tipo="GUIA", documento=f"T001-{i}", docentry=5000 + i, fecha=date.today(),
                          product_code=codes[i % len(codes)], cantidad=1, cliente="Cliente ficticio"))
    s.commit()
    s.expire_all()
    n = [0]
    f = lambda *a, **k: n.__setitem__(0, n[0] + 1)  # noqa: E731
    event.listen(s.get_bind(), "before_cursor_execute", f)
    filas = guias_v86.detalle(date.today(), date.today())
    event.remove(s.get_bind(), "before_cursor_execute", f)
    sap = [x for x in filas if x["origen"] == "SAP · ENTREGA"]
    assert len(sap) == 120 and all(x["descripcion"] for x in sap)
    assert n[0] < 20
    assert guias_v86.filtrar(filas, "T001-7", "") and not guias_v86.filtrar(filas, "", "NO-EXISTE")
