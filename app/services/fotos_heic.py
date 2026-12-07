"""V145 (07-dic-2026): las fotos HEIC/HEIF (formato de iPhone) no se ven en Chrome ni en Windows: «sale así la
imagen» (vista de Mantenimiento). El servidor las convierte una vez a JPEG (junto al original, que no se toca) y entrega
el JPEG. La conversión necesita el paquete pillow-heif; si no está instalado, se entrega el archivo original y la
pantalla ofrece descargarlo."""
import os


def _abrir_heic(ruta):
    import pillow_heif  # noqa: F401 - registra el formato HEIF en Pillow
    from PIL import Image
    pillow_heif.register_heif_opener()
    return Image.open(ruta)


def jpeg_de(carpeta, nombre, abrir=None):
    """Nombre del JPEG convertido (se crea la primera vez) o None si no se puede convertir."""
    origen = os.path.join(carpeta, nombre)
    if not os.path.isfile(origen):
        return None
    destino = os.path.splitext(nombre)[0] + "_heic.jpg"
    ruta = os.path.join(carpeta, destino)
    if os.path.isfile(ruta) and os.path.getmtime(ruta) >= os.path.getmtime(origen):
        return destino
    try:
        img = (abrir or _abrir_heic)(origen)
        img.convert("RGB").save(ruta, "JPEG", quality=88)
        return destino
    except Exception:  # noqa: BLE001 - sin pillow-heif o archivo dañado: se entrega el original
        return None
