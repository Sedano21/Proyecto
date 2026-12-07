"""V150 (07-dic-2026): lo que el chofer y Almacén registraron en su ruta no se pierde cuando Distribución vuelve a
subir la programación: pasa a la ruta nueva de la misma unidad o chofer. Datos ficticios."""
from .test_v112 import _plantilla


def _subir(rx, U, path):
    return rx.procesar(U("coord.distribucion"), path, aplicar=True)


def test_volver_a_subir_la_programacion_conserva_lo_del_chofer(app, s, U, new_order, tmp_path):
    from app.models import Incident, Route
    from app.services import carga_v70 as cv, rutas_excel as rx
    from app.services import ruta_chofer_v73 as rc
    from .test_v105 import _manana
    man = _manana()
    o1, o2 = new_order([("PT-901", 2)]), new_order([("PT-901", 3)])
    o1.fecha_compromiso = o2.fecha_compromiso = man
    s.commit()
    res = _subir(rx, U, _plantilla(tmp_path / "a.xlsx", man, [("A", o1.numero, "DEM-4T5", "Chofer 1")]))
    s.commit()
    previa = s.get(Route, res["creadas"][0])
    previa.driver.user_id = U("conductor1").id
    # el chofer ya registró: unidad lista, guía revisada, foto, gasto e incidencia
    cv.unidad_lista(U("conductor1"), previa, True, "Almacén 1560")
    lid = rc.checklist_guia(previa, o1.id)["items"][0]["order_line_id"]
    rc.registrar_checklist(U("conductor1"), previa, o1.id, {str(lid): {"ok": True}})
    previa.fotos = {"zona_limpia": [{"archivo": "foto_demo.jpg", "user": "Chofer 1", "ts": "2026-12-07T08:00"}]}
    previa.gastos = [{"tipo": "PEAJE", "monto": 5, "ts": "2026-12-07T08:10"}]
    s.add(Incident(tipo="DEMO", descripcion="incidencia demo", route_id=previa.id))
    s.commit()
    # Distribución vuelve a subir la programación (corrigió algo: agrega otra OV)
    res = _subir(rx, U, _plantilla(tmp_path / "b.xlsx", man, [("B", o1.numero, "DEM-4T5", "Chofer 1"), ("B", o2.numero, "", "")]))
    s.commit()
    nueva = s.get(Route, res["creadas"][0])
    assert s.get(Route, previa.id).estado == "ANULADA"
    ac = nueva.aviso_carga or {}
    assert ac.get("lista", {}).get("ubicacion") == "Almacén 1560"
    assert str(o1.id) in (ac.get("checklists") or {})  # la guía que ya había revisado sigue revisada
    assert nueva.fotos["zona_limpia"][0]["archivo"] == "foto_demo.jpg" and nueva.gastos[0]["tipo"] == "PEAJE"
    assert s.query(Incident).filter_by(route_id=nueva.id, tipo="DEMO").count() == 1
    assert any("Se conservó lo registrado" in a for a in nueva.advertencias or [])
    assert any("pasó a la ruta" in a for a in s.get(Route, previa.id).advertencias or [])


def test_sin_cambios_en_la_carga_se_conservan_los_vistos_buenos(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    from .test_v105 import _manana
    man = _manana()
    o1 = new_order([("PT-901", 2)])
    o1.fecha_compromiso = man
    s.commit()
    res = _subir(rx, U, _plantilla(tmp_path / "a.xlsx", man, [("A", o1.numero, "DEM-4T5", "Chofer 1")]))
    s.commit()
    previa = s.get(Route, res["creadas"][0])
    previa.carga_validada = True
    previa.vistos_buenos = {"CHOFER": {"user": "Chofer 1", "ts": "2026-12-07T08:30"}}
    s.commit()
    res = _subir(rx, U, _plantilla(tmp_path / "b.xlsx", man, [("A", o1.numero, "DEM-4T5", "Chofer 1")]))
    s.commit()
    nueva = s.get(Route, res["creadas"][0])
    assert nueva.id != previa.id and nueva.carga_validada and "CHOFER" in (nueva.vistos_buenos or {})
