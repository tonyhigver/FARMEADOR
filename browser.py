# browser.py
# Funciones para interactuar con chat.openai.com usando Selenium (una sola pestaña)
# Espera inteligente: máximo 50s antes de escribir, pero termina antes si el chat está listo.

import time
import subprocess
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    StaleElementReferenceException,
    WebDriverException,
    TimeoutException,
    NoSuchElementException,
    ElementClickInterceptedException,
)

# Importa la función cleanup_if_needed desde chat_cleanup.py
from chat_cleanup import cleanup_if_needed

# -----------------------
# CONFIG
# -----------------------
DEFAULT_MAX_IDLE_WAIT = 50.0  # segundos máximo a esperar hasta que el chat quede "idle" antes de escribir
POLL_INTERVAL = 0.5


# -----------------------
# UTIL: selector robusto SVG 3 círculos
# -----------------------
def find_all_chat_option_buttons(driver):
    """
    Devuelve todos los botones de opciones (los de "tres puntos") en la barra lateral de chats,
    detectándolos por la presencia de un SVG con 3 círculos.
    """
    try:
        return driver.find_elements(
            By.XPATH,
            "//nav[@aria-label='Chat history']//button[.//svg[count(.//circle)=3]]"
        )
    except Exception:
        return []


# -----------------------
# NEW CHAT (misma pestaña)
# -----------------------
def new_chat(driver, wait_seconds=2):
    """
    Antes de intentar crear un nuevo chat, verifica si hay más de 11 líneas detectadas en el listado (usando chat_cleanup).
    Si es así, ejecuta la limpieza automática.
    Luego intenta clickear 'Nuevo chat'.
    """
    # 1) Limpieza automática si hay más de 11 líneas detectadas (ajusta max_lines en cleanup_if_needed)
    cleaned = cleanup_if_needed(driver, max_lines=11)

    if cleaned:
        print("[INFO] Limpieza realizada antes de abrir nuevo chat.")

    # 2) Intentar click en 'Nuevo chat' (button o a). Si no aparece, recarga con ?fresh=1.
    try:
        btn = None
        try:
            btn = driver.find_element(By.CSS_SELECTOR, "button[data-testid='new-chat-button']")
        except NoSuchElementException:
            try:
                btn = driver.find_element(By.CSS_SELECTOR, "a[data-testid='new-chat-button']")
            except NoSuchElementException:
                btn = None

        if btn:
            try:
                btn.click()
            except Exception:
                # fallback JS click
                driver.execute_script("arguments[0].click();", btn)
            time.sleep(wait_seconds)
            return True

        raise Exception("Botón 'Nuevo chat' no encontrado.")

    except Exception as e:
        print(f"[!] Error en new_chat(): {e}. Recargando con ?fresh=1...")
        try:
            driver.get("https://chat.openai.com/?fresh=1")
            time.sleep(wait_seconds + 1)
            return True
        except Exception as e2:
            print(f"[!] Fallback fresh=1 falló: {e2}")
            return False


# -----------------------
# ELIMINAR TODAS LAS CONVERSACIONES
# -----------------------
def delete_all_chats(driver, wait_seconds=0.6):
    """
    Elimina TODAS las conversaciones usando los botones de opciones detectados por SVG.
    Itera de atrás hacia adelante y usa fallbacks por texto si es necesario.
    """
    wait = WebDriverWait(driver, 50)

    print("[*] Buscando botones de opciones de conversaciones (selector SVG)...")
    try:
        btns = find_all_chat_option_buttons(driver)
        total = len(btns)
        print(f"[*] Detectadas {total} conversaciones.")

        if total == 0:
            print("[+] No hay conversaciones que borrar.")
            return True

        # iterar inverso (evita problemas al mutar el DOM)
        for idx in range(total - 1, -1, -1):
            print(f"[*] Eliminando {idx+1}/{total} ...")

            # re-evaluar los botones porque el DOM cambia al borrar
            opt_btns = find_all_chat_option_buttons(driver)
            if idx >= len(opt_btns):
                continue

            btn = opt_btns[idx]

            # intentos de click robustos
            try:
                btn.click()
            except Exception:
                try:
                    driver.execute_script("arguments[0].click();", btn)
                except Exception as e:
                    print(f"[!] No pude clickear opciones para item #{idx+1}: {e}")
                    continue

            time.sleep(0.35)

            # buscar "Eliminar conversación" (testid o texto)
            try:
                delete_btn = wait.until(
                    EC.element_to_be_clickable(
                        (By.XPATH, "//button[@data-testid='delete-chat' or contains(., 'Eliminar') or contains(., 'Delete')]")
                    )
                )
                delete_btn.click()
            except Exception:
                print("[!] No apareció el botón delete-chat; intentar cerrar menú y continuar.")
                try:
                    driver.execute_script("document.body.click();")
                except:
                    pass
                continue

            time.sleep(0.25)

            # Confirmar borrado
            try:
                confirm = wait.until(
                    EC.element_to_be_clickable(
                        (By.XPATH, "//button[@data-testid='confirm-delete-chat' or contains(., 'Eliminar') or contains(., 'Confirm')]")
                    )
                )
                confirm.click()
            except Exception:
                # fallback textual
                buttons = driver.find_elements(By.TAG_NAME, "button")
                clicked = False
                for b in buttons:
                    try:
                        text = b.text or ""
                        if text.strip().lower() in ("eliminar", "delete", "confirmar", "confirm"):
                            try:
                                b.click()
                                clicked = True
                                break
                            except:
                                pass
                    except:
                        continue
                if not clicked:
                    print("[!] No se pudo confirmar por fallback textual.")

            time.sleep(wait_seconds)

        print("[+] Todas las conversaciones eliminadas correctamente.")
        return True

    except Exception as e:
        print(f"[!] Error eliminando conversaciones: {e}")
        try:
            ts = time.strftime("%Y%m%d_%H%M%S")
            driver.save_screenshot(f"screenshot_error_delete_all_{ts}.png")
        except:
            pass
        return False


# -----------------------
# wait_for_chat_ready: prompt visible
# -----------------------
def wait_for_chat_ready(driver, timeout=60):
    """
    Espera a que el área de prompt esté presente en el DOM.
    """
    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "div#prompt-textarea.ProseMirror[contenteditable='true']")
            )
        )
        return True
    except Exception:
        return False


# -----------------------
# wait_for_no_overlay: espera overlays/modals bloqueantes
# -----------------------
def wait_for_no_overlay(driver, timeout=10):
    """
    Espera que desaparezca cualquier overlay/modal que bloquee la UI.
    """
    try:
        WebDriverWait(driver, timeout).until(
            EC.invisibility_of_element_located((By.CSS_SELECTOR, "div[data-modal-layer='overlay']"))
        )
        WebDriverWait(driver, timeout).until_not(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div[role='dialog']"))
        )
        return True
    except Exception:
        return False


# -----------------------
# wait_until_chat_idle: espera máxima (DEFAULT_MAX_IDLE_WAIT) hasta que el chat no esté generando
# -----------------------
def wait_until_chat_idle(driver, max_wait=DEFAULT_MAX_IDLE_WAIT, poll=POLL_INTERVAL):
    """
    Espera hasta que el chat esté 'idle' o hasta max_wait segundos.
    Heurísticas:
     - Si existe un botón 'Stop generating' (aria-label o texto), asumimos que está generando.
     - Si aparece un elemento con indicadores de 'streaming' o spinner, también esperamos.
     - Si no detectamos indicadores, consideramos el chat idle y retornamos True.
    """
    start = time.time()

    def is_generating():
        # varios selectores heurísticos que indican generación en curso
        try:
            # botón "Stop generating" (UI típica)
            stop_btns = driver.find_elements(By.CSS_SELECTOR, "button[aria-label='Stop generating'], button[aria-label='Stop'], button[data-testid='stop-button']")
            if stop_btns:
                return True
        except Exception:
            pass

        try:
            # a veces hay un indicador con data-streaming o aria-busy
            streaming = driver.find_elements(By.CSS_SELECTOR, "[data-streaming='true'], [data-generating='true'], [aria-busy='true']")
            if streaming:
                return True
        except Exception:
            pass

        try:
            # spinner o indicator area (fallbacks comunes)
            spinner = driver.find_elements(By.XPATH, "//div[contains(@class,'loading') or contains(@class,'spinner') or contains(@class,'streaming')]")
            if spinner:
                # comprobar que alguno sea visible/textura de generación
                for s in spinner:
                    try:
                        if s.is_displayed():
                            return True
                    except Exception:
                        continue
        except Exception:
            pass

        return False

    # Si el prompt no está listo, esperar hasta que el prompt exista
    if not wait_for_chat_ready(driver, timeout=5):
        # give small grace period, but continue to check generating state below
        pass

    while time.time() - start < max_wait:
        try:
            if not is_generating():
                # adicional: asegurarnos de que el prompt es editable
                try:
                    el = driver.find_element(By.CSS_SELECTOR, "div#prompt-textarea.ProseMirror[contenteditable='true']")
                    if el and el.is_displayed():
                        return True
                except Exception:
                    # si no encontramos el prompt, continuar esperando
                    pass
            # si está generando, esperar
        except WebDriverException:
            # si hay un problema intermitente con la sesión, intentar un breve sleep y seguir
            pass

        time.sleep(poll)

    # timeout alcanzado; retornamos False (seguirá intentando escribir igual si el llamador decide)
    return False


# -----------------------
# human_typing_fn: escritura carácter a carácter con fallback JS
# -----------------------
def human_typing_fn(element, text, delay=0.03):
    """
    Intenta enviar teclas carácter por carácter. Si falla, usa fallback JS para insertar texto gradualmente.
    """
    try:
        for ch in text:
            element.send_keys(ch)
            time.sleep(delay)
    except Exception:
        try:
            driver = element._parent
            script = "arguments[0].innerText += arguments[1];"
            for ch in text:
                driver.execute_script(script, element, ch)
                time.sleep(delay)
        except Exception:
            try:
                element._parent.execute_script("arguments[0].innerText = arguments[1];", element, text)
            except Exception:
                pass


# -----------------------
# focus_and_type_prompt: espera inteligente antes de escribir
# -----------------------
def focus_and_type_prompt(driver, text, human_typing_fn, wait_after=0.2, max_idle_wait=DEFAULT_MAX_IDLE_WAIT):
    """
    Antes de escribir:
     - espera que desaparezcan overlays
     - espera hasta max_idle_wait segundos a que el chat esté idle (generación previa finalice)
    Luego escribe y envía.
    """
    # 1) esperar overlays
    wait_for_no_overlay(driver, timeout=8)

    # 2) esperar hasta que el chat esté idle (máx max_idle_wait)
    idle = wait_until_chat_idle(driver, max_wait=max_idle_wait, poll=POLL_INTERVAL)
    if not idle:
        # no idle dentro del tiempo, imprimimos warning pero seguimos intentando (fallbacks por JS)
        print(f"[!] Advertencia: el chat no quedó idle en {max_idle_wait}s; procediendo de todos modos.")

    # 3) obtener prompt y asegurarnos de visibilidad
    try:
        el = driver.find_element(By.CSS_SELECTOR, "div#prompt-textarea.ProseMirror[contenteditable='true']")
    except Exception as e:
        print(f"[!] No se encontró el prompt de escritura: {e}")
        return

    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
    except Exception:
        pass

    # 4) click robusto
    try:
        el.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", el)
        except Exception:
            pass

    time.sleep(0.12)

    # 5) escribir usando la función de escritura "humana"
    human_typing_fn(el, text)
    time.sleep(wait_after)

    # 6) enviar (ENTER) con fallback
    try:
        el.send_keys(Keys.ENTER)
    except Exception:
        try:
            driver.execute_script(
                "arguments[0].dispatchEvent(new KeyboardEvent('keydown', {key:'Enter',keyCode:13,which:13,bubbles:true}));",
                el
            )
        except Exception:
            pass


# -----------------------
# get_last_assistant_message
# -----------------------
def get_last_assistant_message(driver, timeout=60, poll_interval=1.0, max_retries=3):
    """
    Espera la respuesta del asistente. Maneja StaleElementReference y guarda screenshot en WebDriverException.
    """
    end = time.time() + timeout
    last_text = None

    while time.time() < end:
        try:
            msgs = driver.find_elements(By.CSS_SELECTOR, "div[data-message-author-role='assistant']")
            if msgs:
                for _ in range(max_retries):
                    try:
                        new_text = msgs[-1].text.strip()
                        break
                    except StaleElementReferenceException:
                        time.sleep(0.2)
                        msgs = driver.find_elements(By.CSS_SELECTOR, "div[data-message-author-role='assistant']")
                else:
                    continue

                if new_text:
                    last_text = new_text
                    time.sleep(1)
                    msgs2 = driver.find_elements(By.CSS_SELECTOR, "div[data-message-author-role='assistant']")
                    if msgs2:
                        try:
                            if msgs2[-1].text.strip() == last_text:
                                return last_text
                        except Exception:
                            pass

        except WebDriverException as e:
            try:
                ts = time.strftime("%Y%m%d_%H%M%S")
                driver.save_screenshot(f"screenshot_error_get_last_{ts}.png")
                print(f"[!] WebDriverException en get_last_assistant_message: {e} (screenshot guardado)")
            except:
                pass
            break

        time.sleep(poll_interval)

    return last_text


# -----------------------
# UTILIDADES
# -----------------------
def current_chat_url(driver):
    try:
        return driver.current_url
    except Exception:
        return "UNKNOWN"


def screenshot_debug(driver, path):
    try:
        driver.save_screenshot(path)
    except Exception:
        pass
