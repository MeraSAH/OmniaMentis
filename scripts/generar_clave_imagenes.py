"""
* UBICACIÓN: OmniaMentis/scripts/generar_clave_imagenes.py
* PROPÓSITO: Genera la clave que cifra las imágenes de verificación y las fotos de progreso.
* USO: python scripts/generar_clave_imagenes.py   → copia la línea que imprime en tu archivo .env
*
* IMPORTANTE: si pierdes esta clave, las imágenes cifradas NO se pueden recuperar. Guárdala en un lugar
* aparte (gestor de contraseñas). No la subas a GitHub ni la guardes junto a los respaldos de data/.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from core.storage.blob_store import generate_key  # noqa: E402

if __name__ == "__main__":
    print("Añade esta línea a tu archivo .env (una sola vez):\n")
    print(f"OMNIA_IMAGE_KEY={generate_key()}")
    print("\nGuarda una copia de la clave en un lugar seguro y aparte: sin ella no hay forma de recuperar las imágenes.")
