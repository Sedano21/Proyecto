"""V277: «RAUMAK 1 y 2»: elegir si es un parte por cada máquina o UN SOLO parte para las dos (línea propia R1+R2)."""
from app.services import parte
from app.models import ProductionReport

from .test_v113 import _env
from .test_web import csrf, login


def test_parte_unico_en_linea_raumak_1_y_2(s, U):
    d = parte.datos_parte_unico(_env(parte.LINEA_COMBINADA, velocidad_maquina="40", velocidad_maquina_r2="50",
                                     peso_entrada_kg_r2="60", modo_combinada="UNO"))
    assert d["linea"] == "R1+R2" and d["velocidad_maquina"] == 90 and "peso_entrada_kg_r2" not in d
    r = parte.start(U("asist.produccion"), d)
    s.flush()
    assert r.linea == "R1+R2" and r.tipo == "ENVASADO" and r.velocidad_maquina == 90 and r.peso_entrada_kg == 100
    assert parte.sin_merma("R1+R2")


def test_pantalla_un_solo_parte_o_dos(app, s, U):
    c = app.test_client(); login(c, "asist.produccion")
    h = c.get("/produccion/partes").get_data(as_text=True)
    assert "RAUMAK 1 y 2: ¿cómo registran?" in h and "Un solo parte para las dos" in h
    antes = s.query(ProductionReport).count()
    data = dict(_env(parte.LINEA_COMBINADA, velocidad_maquina="40", velocidad_maquina_r2="50", modo_combinada="UNO"),
                _csrf=csrf(c, "/produccion/partes"), accion="registrar")
    r = c.post("/produccion/parte/nuevo", data=data)
    assert r.status_code == 302
    s.expire_all()
    nuevos = s.query(ProductionReport).order_by(ProductionReport.id.desc()).limit(s.query(ProductionReport).count() - antes).all()
    assert len(nuevos) == 1 and nuevos[0].linea == "R1+R2"


def test_parte_unico_se_ve_en_lista_y_monitoreo(app, s, U):
    from app.services import monitor_pestanas as mp
    r = parte.start(U("asist.produccion"), parte.datos_parte_unico(_env(parte.LINEA_COMBINADA, velocidad_maquina="40",
                                                                        velocidad_maquina_r2="50")))
    s.commit()
    assert "R1+R2" in parte.lines_for(U("jefe.produccion"))
    t = mp.tabla(U("jefe.produccion"), "envasado")
    assert any(x[0].id == r.id for x in t["filas"])
    c = app.test_client(); login(c, "jefe.produccion")
    assert f"/produccion/parte/{r.id}" in c.get("/produccion/partes").get_data(as_text=True)
