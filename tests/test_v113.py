"""V113 (03-dic-2026): respuestas de Producción.
- OEE (opción C): al iniciar el parte se registra la velocidad de la máquina (varía) y el OEE la usa.
- «RAUMAK 1 y 2»: se elige para ambas, pero se registra un parte por línea; no botan merma, solo remanente.
- Lo liquidado en SAP cierra el parte pendiente de liquidación y las alertas de la solicitud ya cumplidas.
Solo datos ficticios."""
import pytest
from sqlalchemy import select

from app.services import parte
from app.services.core import BusinessError, set_param

from .test_v64 import _cliente


def _env(linea="R1", **extra):
    return dict({"linea": linea, "product_code": "PT-901", "presentacion_kg": 0.5, "und_paquete": 20,
                 "peso_entrada_kg": 100, "of": "OF-V113"}, **extra)


def test_la_velocidad_de_la_maquina_se_registra_y_la_usa_el_oee(app, s, U):
    set_param("velocidad_nominal", {})
    with pytest.raises(BusinessError, match="velocidad de la máquina"):
        parte.start(U("asist.produccion"), _env())
    r = parte.start(U("asist.produccion"), _env(velocidad_maquina="88"))
    assert r.velocidad_maquina == 88 and parte.velocity(r) == 88
    set_param("velocidad_nominal", {"R1": 45})
    r2 = parte.start(U("asist.produccion"), _env(of="OF-V113B"))
    assert r2.velocidad_maquina == 45  # se propone la configurada si no la escribe
    r3 = parte.start(U("asist.produccion"), _env(of="OF-V113C", velocidad_maquina="90"))
    assert parte.velocity(r3) == 90  # la que registró Producción manda sobre la nominal


def test_raumak_1_y_2_registra_un_parte_por_linea_sin_merma(app, s, U):
    from app.services.core import set_param as _sp361
    _sp361("parte_envasado_datos_liquidacion", False)  # V361: esta prueba no trata de los datos para liquidar
    from app.models import Alert, MermaValidation
    set_param("velocidad_nominal", {"R1": 45, "R2": 45})
    with pytest.raises(BusinessError, match="RAUMAK 2"):
        parte.start_combinada(U("asist.produccion"), _env(parte.LINEA_COMBINADA))
    r1, r2 = parte.start_combinada(U("asist.produccion"), _env(parte.LINEA_COMBINADA, peso_entrada_kg_r2="60",
                                                                velocidad_maquina_r2="50"))
    s.commit()
    assert (r1.linea, r2.linea) == ("R1", "R2") and r1.peso_entrada_kg == 100 and r2.peso_entrada_kg == 60
    assert r2.velocidad_maquina == 50 and r1.product_code == r2.product_code == "PT-901"
    parte.finish(U("asist.produccion"), r2, {"operarios": 2, "unidades": 100, "sobrante_kg": 5})
    s.commit()
    assert not s.execute(select(MermaValidation).where(MermaValidation.report_id == r2.id)).first()  # sin merma
    a = s.execute(select(Alert).where(Alert.dedup_key == f"MERMA_REM:{r2.id}")).scalar_one()
    assert "remanente" in a.titulo and "merma" not in a.titulo
    html = _cliente(app, "asist.produccion").get("/produccion/partes").get_data(as_text=True)
    assert "RAUMAK 1 y 2" in html and "velocidad_maquina" in html


def test_lo_liquidado_en_sap_cierra_el_parte_pendiente(app, s, U):
    from app.services.core import set_param as _sp361
    _sp361("parte_envasado_datos_liquidacion", False)  # V361: esta prueba no trata de los datos para liquidar
    from app.services import production as prod
    set_param("velocidad_nominal", {"R1": 45})
    r = parte.start(U("asist.produccion"), _env(of="OF-V113L", peso_entrada_kg=10))
    parte.finish(U("asist.produccion"), r, {"operarios": 2, "unidades": 20})
    s.commit()
    assert r.estado == "PENDIENTE"
    prod.register_liquidation(U("asist.produccion"), "OF-V113L", "PT-901", 20, "L-V113", origen="SAP", horas=1,
                              operarios=2, mp_kg=10)
    s.commit()
    assert r.estado == "LIQUIDADO" and "OF-V113L" in r.motivo_estado  # ya no pide liquidar


def test_suben_la_programacion_distribucion_y_jefe_de_operaciones(app, s, U, new_order, tmp_path):
    """«Desde Sistemas se carga, pero no desde Coordinador, Asistente de Distribución ni Jefe de Operaciones»."""
    from datetime import datetime
    from openpyxl import Workbook
    from app.models import Route
    from app.services import distribution as dist
    from app.services import rutas_excel as rx
    from .test_v105 import _manana
    man = _manana()
    o1 = new_order([("PT-901", 2)])
    o1.fecha_compromiso = man
    s.commit()
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(["Fecha despacho", "Ruta", "OV", "Placa", "Chofer"])
    ws.append([datetime(man.year, man.month, man.day), "A", o1.numero, "DEM-4T5", "Chofer 1"])
    p = tmp_path / "prog.xlsx"
    wb.save(p)
    res = rx.procesar(U("sistemas"), str(p), aplicar=True)
    s.commit()
    dist.confirm_route(s.get(Route, res["creadas"][0]), U("coord.distribucion"))
    s.commit()
    for u in ("coord.distribucion", "asist.distribucion", "jefe.operaciones"):
        res = rx.procesar(U(u), str(p), aplicar=True)  # cada uno vuelve a subir la misma programación
        s.commit()
        assert not res["errores"] and res["con_error"] == 0 and res["ok"] == 1, (u, res)
        assert [st.order_id for st in s.get(Route, res["creadas"][0]).stops] == [o1.id]
        assert _cliente(app, u).get("/distribucion/programacion-excel").status_code == 200, u
