import os
from PIL import Image
import pytesseract
import time
import subprocess

# Ajusta según tu instalación local de Tesseract OCR
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def count_chats_via_ocr(driver, region=(0, 100, 350, 800)):
    """
    Hace screenshot completo, recorta la región donde están los chats en la barra lateral,
    y cuenta las líneas de texto detectadas con OCR como estimación de chats.
    """
    screenshot_path = "temp_full_screenshot.png"
    driver.save_screenshot(screenshot_path)
    
    img = Image.open(screenshot_path)
    img_cropped = img.crop(region)
    
    text = pytesseract.image_to_string(img_cropped)
    os.remove(screenshot_path)
    
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    
    # DEBUG (descomenta si quieres ver qué lee OCR)
    # print(f"[DEBUG OCR] Texto detectado:\n{text}")
    # print(f"[DEBUG OCR] Número de líneas detectadas: {len(lines)}")
    
    return len(lines)


def cleanup_if_needed(driver, max_lines=9):
    """
    Cuenta chats con OCR y si detecta más de max_lines, ejecuta borrar_chats.py,
    espera que termine, recarga ChatGPT y retorna True si hizo limpieza.
    """
    total_lines = count_chats_via_ocr(driver)
    print(f"[INFO] Líneas (chats) detectadas por OCR: {total_lines}")

    if total_lines <= max_lines:
        print("[INFO] No se requiere limpieza.")
        return False

    print(f"[⚠] Hay más de {max_lines} chats ({total_lines}) → Ejecutando borrado automático...")

    try:
        subprocess.run(["python", r"C:\Proyectos\ENTRENAR IA GRATIS\borrar_chats.py"], check=True)
    except Exception as e:
        print("[ERROR] Al ejecutar borrar_chats.py:", e)
        return False

    time.sleep(2)
    print("[OK] Limpieza completada. Recargando ChatGPT...")

    try:
        driver.get("https://chat.openai.com/")
        time.sleep(3)
    except Exception as e:
        print(f"[WARN] Error recargando página: {e}")

    return True
