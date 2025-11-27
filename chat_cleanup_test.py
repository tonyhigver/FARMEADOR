import time
import os
from PIL import Image
import pytesseract
import undetected_chromedriver as uc

# Cambia esta ruta si Tesseract está en otra ubicación
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def count_chats_via_ocr(driver, region=(0, 100, 350, 800)):
    screenshot_path = "temp_full_screenshot.png"
    driver.save_screenshot(screenshot_path)
    
    img = Image.open(screenshot_path)
    img_cropped = img.crop(region)
    
    text = pytesseract.image_to_string(img_cropped)
    os.remove(screenshot_path)
    
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    print(f"\n[DEBUG OCR] Texto detectado:\n{text}")
    print(f"[DEBUG OCR] Número de líneas detectadas: {len(lines)}\n")
    
    return len(lines)

def main():
    options = uc.ChromeOptions()
    # Perfil temporal para que no guarde sesión
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-plugins")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--disable-infobars")
    options.add_argument("--start-maximized")
    options.add_argument("--user-data-dir=/tmp/temp-chrome-profile")  # Perfil temporal

    driver = uc.Chrome(options=options)

    print("Abriendo https://chat.openai.com/ ... inicia sesión manualmente.")
    driver.get("https://chat.openai.com/")

    print("Cuando hayas iniciado sesión y estés en la página principal, presiona ENTER para contar chats. Ctrl+C para salir.")

    try:
        while True:
            input("Presiona ENTER para contar chats visibles...")
            total = count_chats_via_ocr(driver)
            print(f"[INFO] Chats detectados: {total}")
    except KeyboardInterrupt:
        print("\n[INFO] Cerrando navegador y saliendo.")
        driver.quit()

if __name__ == "__main__":
    main()
