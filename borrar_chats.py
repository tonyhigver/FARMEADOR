import pytesseract
import pyautogui
import cv2
import numpy as np
import sys
from time import sleep
from PIL import ImageGrab
from pywinauto import Desktop

# ================================
# RUTAS DE TEMPLATES (ajusta a tu sistema)
# ================================
TEMPLATE_ELIMINAR = r"C:\Proyectos\prueba_eliminar_chats\eliminar_todo.png"
TEMPLATE_CONFIRMAR = r"C:\Proyectos\prueba_eliminar_chats\confirmar.png"

# ================================
# CONFIG OCR
# ================================
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# ================================
# UTIL: captura de pantalla (siempre nueva)
# ================================
def capture_screen():
    screenshot = ImageGrab.grab()
    return cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

# ================================
# OCR: buscar texto
# ================================
def find_text(words, crop_area=None):
    print(f"[LOG] OCR: buscando {words} en {'zona '+str(crop_area) if crop_area else 'pantalla completa'}")
    img = capture_screen()
    if crop_area:
        img = img[crop_area[1]:crop_area[3], crop_area[0]:crop_area[2]]

    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)

    for i, t in enumerate(data.get("text", [])):
        if not t.strip():
            continue
        for w in words:
            if w.lower() in t.lower():
                x = data["left"][i]
                y = data["top"][i]
                w_ = data["width"][i]
                h_ = data["height"][i]
                cx = x + w_ // 2
                cy = y + h_ // 2
                if crop_area:
                    cx += crop_area[0]
                    cy += crop_area[1]
                print(f"[LOG] OCR: encontrado '{t}' (~{w}) en {(cx, cy)}")
                return (cx, cy)
    return None

def click_text(words, retries=8, delay=1.0, crop_area=None):
    for attempt in range(1, retries + 1):
        pos = find_text(words, crop_area=crop_area)
        if pos:
            x, y = pos
            print(f"[LOG] Click en texto {words} en {(x,y)} (intento {attempt})")
            pyautogui.moveTo(x, y, duration=0.25)
            pyautogui.click()
            sleep(delay)
            return True
        print(f"[LOG] OCR no encontró {words} (intento {attempt}/{retries}).")
        sleep(delay)
    return False

# ================================
# TEMPLATE MATCHING MULTI-ESCALA
# ================================
def find_image_multiscale(template_path, min_scale=0.7, max_scale=1.4, steps=12, threshold=0.68, crop_area=None):
    print(f"[LOG] Template: buscando '{template_path}' en {'zona '+str(crop_area) if crop_area else 'pantalla completa'} (escalas {min_scale}-{max_scale})")

    screen = capture_screen()
    if crop_area:
        screen_crop = screen[crop_area[1]:crop_area[3], crop_area[0]:crop_area[2]]
    else:
        screen_crop = screen

    gray_screen = cv2.cvtColor(screen_crop, cv2.COLOR_BGR2GRAY)
    template = cv2.imread(template_path, cv2.IMREAD_GRAYSCALE)

    if template is None:
        print(f"[ERROR] No se pudo cargar template: {template_path}")
        return None

    th, tw = template.shape
    best_val = 0
    best_rect = None

    for scale in np.linspace(min_scale, max_scale, steps):
        new_w = int(tw * scale)
        new_h = int(th * scale)
        if new_w < 8 or new_h < 8:
            continue
        if new_w > gray_screen.shape[1] or new_h > gray_screen.shape[0]:
            continue

        resized = cv2.resize(template, (new_w, new_h), interpolation=cv2.INTER_AREA)
        try:
            res = cv2.matchTemplate(gray_screen, resized, cv2.TM_CCOEFF_NORMED)
        except:
            continue

        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val > best_val:
            best_val = max_val
            best_rect = (max_loc[0], max_loc[1], new_w, new_h, scale)

    print(f"[LOG] Mejor valor encontrado: {best_val:.3f}")

    if best_val < threshold or best_rect is None:
        return None

    x, y, w, h, scale = best_rect
    cx = x + w // 2
    cy = y + h // 2

    if crop_area:
        cx += crop_area[0]
        cy += crop_area[1]

    print(f"[LOG] Template match OK en {(cx,cy)} (scale={scale:.2f}, val={best_val:.3f})")
    return (cx, cy)

def click_image(template_path, retries=8, delay=1.0, crop_area=None):
    for attempt in range(1, retries + 1):
        pos = find_image_multiscale(template_path, crop_area=crop_area)
        if pos:
            x, y = pos
            print(f"[LOG] Click en imagen {template_path} en {(x,y)} (intento {attempt})")
            pyautogui.moveTo(x, y, duration=0.2)
            pyautogui.click()
            sleep(delay)
            return True
        print(f"[LOG] No encontró imagen {template_path} (intento {attempt}/{retries})")
        sleep(delay)
    return False

# ================================
# ZOOM
# ================================
def zoom_out(steps=2, pause=0.25):
    print(f"[LOG] Aplicando zoom-out {steps} veces para estabilizar vista")
    for _ in range(steps):
        pyautogui.hotkey('ctrl', '-')
        sleep(pause)

def zoom_in(steps=2, pause=0.25):
    print(f"[LOG] Aplicando zoom-in {steps} veces para restaurar vista")
    for _ in range(steps):
        pyautogui.hotkey('ctrl', '+')
        sleep(pause)

# ================================
# ACTIVAR CHROME Y F11
# ================================
def focus_chrome_and_f11():
    print("[LOG] Intentando activar ventana Chrome con ChatGPT y presionar F11")
    windows = Desktop(backend="uia").windows()
    chrome_win = None

    for w in windows:
        if 'Chrome' in w.window_text() and 'ChatGPT' in w.window_text():
            chrome_win = w
            break

    if not chrome_win:
        print("[ERROR] No se encontró ventana Chrome con ChatGPT")
        return False

    try:
        chrome_win.set_focus()
        sleep(0.5)
        pyautogui.press('f11')
        sleep(0.5)
        return True
    except Exception as e:
        print(f"[ERROR] No se pudo enviar F11: {e}")
        return False

# ================================
# PROGRAMA PRINCIPAL AUTOMÁTICO
# ================================
def main():

    # Entra a pantalla completa automáticamente
    focus_chrome_and_f11()
    zoom_in(steps=2)

    # --- FLUJO DE ELIMINACIÓN ---
    print('[LOG] Buscar plan (Gratis/Free) en zona inferior izquierda')
    zona_inferior_izquierda = (0, 450, 550, 1080)

    if not click_text(['Gratis', 'Free'], retries=10, delay=1.0, crop_area=zona_inferior_izquierda):
        print('[WARN] No encontrado — intentando pantalla completa')
        if not click_text(['Gratis', 'Free'], retries=6, delay=1.0):
            print('[ERROR] No se pudo localizar el plan. Abortando.')
            sys.exit(1)

    sleep(1.2)
    print('[LOG] Buscar Configuración')
    if not click_text(['Config', 'Configuración', 'Settings', 'Ajustes'], retries=12, delay=1.0):
        print('[ERROR] No se encontró Configuración')
        sys.exit(1)

    sleep(1.2)
    print('[LOG] Buscar Controles / Datos / Data')
    if not click_text(['Controles', 'Datos', 'Data'], retries=12, delay=1.0):
        print('[ERROR] No se encontró Controles de datos')
        sys.exit(1)

    sleep(1.0)
    zoom_out(steps=2)

    sleep(0.8)
    print('[LOG] Buscar ELIMINAR_TODO')
    crop_area_templates = (900, 200, 1920, 1100)

    if not click_image(TEMPLATE_ELIMINAR, retries=10, delay=1.0, crop_area=crop_area_templates):
        print('[ERROR] No se encontró ELIMINAR_TODO')
        sys.exit(1)

    sleep(0.8)
    print('[LOG] Buscar CONFIRMAR')
    if not click_image(TEMPLATE_CONFIRMAR, retries=10, delay=1.0, crop_area=crop_area_templates):
        print('[ERROR] No se encontró CONFIRMAR')
        sys.exit(1)

    print('✔✔ Proceso completado: chats eliminados')

    # --- SALIR DE F11 AL FINAL ---
    focus_chrome_and_f11()

if __name__ == '__main__':
    main()
