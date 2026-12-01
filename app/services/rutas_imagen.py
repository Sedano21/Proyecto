"""V91 (01-dic-2026): «también permite que pueda subir en imagen, por favor».

La programación de distribución (formato de la empresa: TRANSPORTE · CLIENTE · PESO · DIRECCIÓN · HR CITA · HR SALIDA
PROGRAMADA · PERSONAL, un bloque por día) se puede subir como foto o captura de pantalla. La imagen se lee con la API de
Claude (visión, respuesta en JSON con un esquema fijo) y lo leído pasa por la misma revisión que el Excel: nada se guarda
hasta que Distribución confirma, y en la revisión se ve cada ruta con sus clientes para corregir lo que se haya leído mal.

Requisitos en el servidor (variables de entorno, nunca en el código):
- ANTHROPIC_API_KEY: la clave de la API. Sin ella la opción no está disponible y se pide subir el Excel.
- RUTAS_IMAGEN_MODELO (opcional): el modelo; por defecto claude-opus-5-5.
La imagen se envía a la API de Anthropic para leerla (contiene nombres de clientes, direcciones y personal).
Lo leído se guarda junto al archivo para que confirmar no vuelva a leer (ni a cobrar) la imagen.
"""
import base64
import json
import os
from datetime import date

from .core import BusinessError

TIPOS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
MAX_BYTES = 5 * 1024 * 1024  # límite de la API por imagen

_ESQUEMA = {
    "type": "object",
    "properties": {
        "dias": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "fecha": {"type": "string", "description": "AAAA-MM-DD, o vacío si no se ve"},
                "unidades": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "transporte": {"type": "string"},
                        "filas": {"type": "array", "items": {
                            "type": "object",
                            "properties": {k: {"type": "string"} for k in
                                           ("cliente", "peso", "direccion", "hr_cita", "hr_salida", "personal")},
                            "required": ["cliente", "peso", "direccion", "hr_cita", "hr_salida", "personal"],
                            "additionalProperties": False}},
                    },
                    "required": ["transporte", "filas"], "additionalProperties": False}},
            },
            "required": ["fecha", "unidades"], "additionalProperties": False}},
    },
    "required": ["dias"], "additionalProperties": False,
}

_INSTRUCCIONES = """Esta imagen es la programación diaria de distribución de una empresa. Tiene una columna TRANSPORTE
(la unidad, por ejemplo «HYUNDAI CBB883»; una celda que abarca varias filas) y, por cada día, un bloque con el nombre del
día y la fecha arriba y las columnas CLIENTE, PESO, DIRECCIÓN, HR CITA, HR SALIDA PROGRAMADA y PERSONAL.

Transcribe exactamente lo que se ve, sin inventar ni completar datos:
- Un elemento en «dias» por cada bloque de día, con su fecha en formato AAAA-MM-DD (si la imagen no trae el año, usa
  {anio}; si no se ve la fecha, deja vacío).
- Dentro de cada día, una unidad por cada valor de TRANSPORTE que tenga al menos un cliente ese día, con sus filas en el
  orden de la imagen. Incluye filas como «UT DISPONIBLE» o «RECOJO DE MERCADERÍA» tal como están.
- En cada fila copia el texto de cada columna tal cual (peso solo con sus dígitos; horas como aparecen, por ejemplo 7:00).
  Si una celda está vacía o no se lee, deja el texto vacío.
- Si PERSONAL o HR SALIDA PROGRAMADA aparece una sola vez para varias filas de la misma unidad, repítelo en esas filas.
- Omite las filas vacías."""


def configurado():
    """True si el servidor tiene la clave de la API y el paquete «anthropic» instalado."""
    if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def es_imagen(path):
    return os.path.splitext(path)[1].lower() in TIPOS


def _llamar(path):
    """Lee la imagen con la API de Claude y devuelve el JSON con el esquema _ESQUEMA."""
    import anthropic
    with open(path, "rb") as f:
        datos = base64.standard_b64encode(f.read()).decode("utf-8")
    client = anthropic.Anthropic()  # ANTHROPIC_API_KEY del entorno del servidor
    try:
        r = client.beta.messages.create(
            model=os.environ.get("RUTAS_IMAGEN_MODELO", "").strip() or "claude-opus-5-5",
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"format": {"type": "json_schema", "schema": _ESQUEMA}},
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": TIPOS[os.path.splitext(path)[1].lower()],
                                             "data": datos}},
                {"type": "text", "text": _INSTRUCCIONES.replace("{anio}", str(date.today().year))},
            ]}],
        )
    except anthropic.AuthenticationError:
        raise BusinessError("La clave de la API para leer imágenes no es válida: revise ANTHROPIC_API_KEY en el servidor.") from None
    except anthropic.RateLimitError:
        raise BusinessError("El servicio de lectura de imágenes está ocupado: intente de nuevo en un minuto o suba el Excel.") from None
    except anthropic.APIStatusError as e:
        raise BusinessError(f"No se pudo leer la imagen (error {e.status_code} del servicio): suba el Excel.") from None
    except anthropic.APIConnectionError:
        raise BusinessError("No hay conexión con el servicio de lectura de imágenes: suba el Excel.") from None
    if r.stop_reason == "refusal":
        raise BusinessError("El servicio no pudo leer esta imagen: suba el Excel.")
    if r.stop_reason == "max_tokens":
        raise BusinessError("La imagen tiene demasiadas filas para leerla de una vez: súbala por partes (por ejemplo, un "
                            "día por imagen) o suba el Excel.")
    texto = next((b.text for b in r.content if b.type == "text"), "")
    try:
        return json.loads(texto)
    except ValueError:
        raise BusinessError("No se pudo interpretar lo leído de la imagen: intente con una foto más nítida o suba el Excel.") from None


def _fecha(t):
    try:
        return date.fromisoformat(str(t or "").strip()[:10])
    except ValueError:
        return None


def _hora(t):
    """«6:00:00» → «06:00» (lo demás tal como se leyó)."""
    partes = str(t or "").strip().split(":")
    if len(partes) >= 2 and partes[0].isdigit() and partes[1][:2].isdigit():
        return f"{int(partes[0]):02d}:{partes[1][:2]}"
    return str(t or "").strip()


def leer(path):
    """Bloques [{fecha, transporte, filas, hoja}] (los mismos del Excel en el formato de la empresa)."""
    if not configurado():
        raise BusinessError("La lectura de imágenes no está activada en el servidor (falta la clave de la API). Mientras "
                            "tanto, suba la programación en Excel.")
    if os.path.getsize(path) > MAX_BYTES:
        raise BusinessError("La imagen pesa más de 5 MB: envíe una captura o reduzca la foto.")
    cache = path + ".json"
    if os.path.exists(cache):  # confirmar usa lo leído en la revisión (no vuelve a leer la imagen)
        with open(cache, encoding="utf-8") as f:
            datos = json.load(f)
    else:
        datos = _llamar(path)
        with open(cache, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False)
    bloques, n = [], 0
    for d in datos.get("dias") or []:
        fecha = _fecha(d.get("fecha"))
        for u in d.get("unidades") or []:
            filas = []
            for x in u.get("filas") or []:
                n += 1
                cli = " ".join(str(x.get("cliente") or "").split())
                if not cli:
                    continue
                filas.append({"fila": n, "cliente": cli, "peso": "".join(ch for ch in str(x.get("peso") or "")
                                                                         if ch.isdigit() or ch in ".,"),
                              "direccion": str(x.get("direccion") or "").strip(), "cita": str(x.get("hr_cita") or "").strip(),
                              "salida": _hora(x.get("hr_salida")),
                              "personal": str(x.get("personal") or "").strip()})
            if filas:
                bloques.append({"fecha": fecha, "transporte": " ".join(str(u.get("transporte") or "").split()) or "(sin unidad)",
                                "filas": filas, "hoja": "IMAGEN"})
    if not bloques:
        raise BusinessError("No se encontraron rutas en la imagen: revise que se vean las columnas TRANSPORTE, CLIENTE, "
                            "PESO, DIRECCIÓN y PERSONAL, o suba el Excel.")
    return bloques
