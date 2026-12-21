"""V268: «Mi ruta» del chofer fácil de entender: entra directo, «Ahora te toca» con una frase y dibujos en los pasos."""
from .test_web import login


def test_chofer_entra_directo_a_mi_ruta(app, s, U):
    c = app.test_client(); login(c, "conductor1")
    r = c.get("/")
    assert r.status_code == 302 and r.headers["Location"].endswith("/distribucion/mi-ruta")
    # otros perfiles siguen en su inicio
    c2 = app.test_client(); login(c2, "coord.distribucion")
    assert c2.get("/").status_code == 200


def test_practica_muestra_ahora_te_toca(app, s, U):
    c = app.test_client(); login(c, "conductor1")
    h = c.get("/distribucion/mi-ruta/practica").get_data(as_text=True)
    assert "Ahora te toca" in h and "Revisar lo que sube al camión" in h and "📦" in h and "🏁" in h
    assert 'data-ahora="ENTREGA"' in h and 'data-ahora="FIN"' in h
