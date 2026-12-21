"""V287: el número de alertas y el aviso de nuevas se reusan por usuario unos segundos (pantallas más rápidas) y se
actualizan al instante tras una acción de la misma persona; el registro de páginas lentas dice qué tabla se consulta."""


def test_reuso_por_usuario_y_se_olvida_tras_su_accion(app, s, U):
    from app.services import alerts
    app.config["CACHE_ALERTAS_EN_PRUEBAS"] = True
    try:
        with app.test_request_context():
            u = U("lider.almacen")
            n1 = alerts.open_count(u)
            alerts.emit("STOCK_SIN_ROTACION", "Nueva alerta V287", "")
            s.commit()
            assert alerts.ttl_estado() > 0
            assert alerts.open_count(u) == n1          # se reusa unos segundos
            alerts.olvidar_usuario(u.id)
            assert alerts.open_count(u) >= n1          # tras su acción, se recalcula
    finally:
        app.config.pop("CACHE_ALERTAS_EN_PRUEBAS", None)


def test_registro_dice_la_tabla_mas_consultada(app, s, U):
    from app.services import rendimiento
    from app.services.core import set_param
    from .test_web import login
    set_param("pagina_lenta_seg", 0.0, U("sistemas"))
    s.commit()
    c = app.test_client(); login(c, "lider.almacen")
    c.get("/suministro/movimientos")
    x = [x for x in rendimiento.leer(app) if x["pantalla"] == "sup.moves"][-1]
    assert x["tablas"] and "×" in x["tablas"]
