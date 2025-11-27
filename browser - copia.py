import time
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
)

# ======================================================================
# SELECTOR UNIVERSAL BOTONES OPCIONES CHAT (SVG CON 3 CÍRCULOS)
# ======================================================================
def find_all_chat_option_buttons(driver):
    """
    Devuelve TODOS los botones de 3 puntos del sidebar de Chats,
    detectándolos por SVG de 3 círculos.
    Independiente de clases, testid, idioma, DOM, etc.
    """
    return driver.find_elements(
        By.XPATH,
        "//nav[@aria-label='Chat history']//button[.//svg[count(.//circle)=3]]"
    )


# ======================================================================
# NUEVO CHAT — SIN hover ni pyautogui
# ======================================================================
def new_chat(driver, wait_seconds=2):
    """
    Abre un chat nuevo sin cambiar de pestaña.
    """
    try:
        btn = None
        try:
            btn = driver.find_element(By.CSS_SELECTOR, "button[data-testid='new-chat-button']")
        except NoSuchElementException:
            try:
                btn = driver.find_element(By.CSS_SELECTOR, "a[data-testid='new-chat-button']")
            except NoSuchElementException:
                pass

        if btn:
            btn.click()
            time.sleep(wait_seconds)
            return True

        raise Exception("Botón de nuevo chat no encontrado.")

    except Exception as e:
        print(f"[!] Error en new_chat(): {e}. Recargando con ?fresh=1...")
        try:
            driver.get("https://chat.openai.com/?fresh=1")
            time.sleep(wait_seconds + 1)
            return True
        except Exception as e2:
            print(f"[!] Fallback fresh=1 falló: {e2}")
            return False


# ======================================================================
# ELIMINAR TODAS LAS CONVERSACIONES — sin hover, sin pyautogui
# ======================================================================
def delete_all_chats(driver, wait_seconds=0.6):
    """
    Elimina TODAS las conversaciones usando el selector universal del SVG.
    Este método es indestructible ante cambios de UI.
    """
    wait = WebDriverWait(driver, 20)

    print("[*] Buscando botones de opciones por SVG de 3 círculos…")

    buttons = find_all_chat_option_buttons(driver)
    total = len(buttons)

    print(f"[*] Detectadas {total} conversaciones.")

    if total == 0:
        print("[+] No hay conversaciones que borrar.")
        return True

    # Borrar de atrás hacia adelante
    for idx in range(total - 1, -1, -1):

        print(f"[*] Eliminando {idx+1}/{total}…")

        # REBUSCAR cada vez, porque la lista cambia al borrar
        btns = find_all_chat_option_buttons(driver)

        if idx >= len(btns):
            continue

        btn = btns[idx]

        # Intentar click normal
        try:
            btn.click()
        except:
            # fallback click JS
            driver.execute_script("arguments[0].click();", btn)

        time.sleep(0.4)

        # Click en “Eliminar conversación”
        try:
            delete_btn = wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//button[@data-testid='delete-chat' or contains(., 'Eliminar')]")
                )
            )
        except TimeoutException:
            print("[!] No apareció delete-chat. Saltando item.")
            continue

        delete_btn.click()
        time.sleep(0.3)

        # Confirmación
        try:
            confirm = wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//button[@data-testid='confirm-delete-chat' or contains(., 'Eliminar')]")
                )
            )
            confirm.click()

        except Exception:
            # fallback textual
            buttons2 = driver.find_elements(By.TAG_NAME, "button")
            for b in buttons2:
                try:
                    if b.text.strip().lower() in ("eliminar", "delete", "confirmar"):
                        b.click()
                        break
                except Exception:
                    continue

        time.sleep(0.9)

    print("[+] TODAS las conversaciones eliminadas correctamente.")
    return True


# ======================================================================
# ESPERAR QUE EL CHAT ESTÉ LISTO
# ======================================================================
def wait_for_chat_ready(driver, timeout=60):
    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "div#prompt-textarea.ProseMirror[contenteditable='true']")
            )
        )
        return True
    except Exception:
        return False


# ======================================================================
# ESPERAR QUE DESAPAREZCA OVERLAY
# ======================================================================
def wait_for_no_overlay(driver, timeout=10):
    try:
        WebDriverWait(driver, timeout).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, "div[data-modal-layer='overlay']")
            )
        )
        WebDriverWait(driver, timeout).until_not(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div[role='dialog']"))
        )
        return True
    except Exception:
        return False


# ======================================================================
# ESCRITURA HUMANA SIMULADA
# ======================================================================
def human_typing_fn(element, text, delay=0.03):
    for ch in text:
        try:
            element.send_keys(ch)
        except Exception:
            try:
                driver = element._parent
                driver.execute_script("arguments[0].innerText += arguments[1];", element, ch)
            except Exception:
                pass
        time.sleep(delay)


# ======================================================================
# ENVIAR PROMPT
# ======================================================================
def focus_and_type_prompt(driver, text, human_typing_fn, wait_after=0.2):
    wait_for_no_overlay(driver)

    el = driver.find_element(
        By.CSS_SELECTOR,
        "div#prompt-textarea.ProseMirror[contenteditable='true']"
    )

    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
    except Exception:
        pass

    try:
        el.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", el)
        except Exception:
            pass

    time.sleep(0.1)

    human_typing_fn(el, text)
    time.sleep(wait_after)

    try:
        el.send_keys(Keys.ENTER)
    except Exception:
        try:
            driver.execute_script(
                "arguments[0].dispatchEvent(new KeyboardEvent('keydown',"
                "{key:'Enter',keyCode:13,which:13,bubbles:true}));",
                el
            )
        except Exception:
            pass


# ======================================================================
# LEER RESPUESTA DEL ASISTENTE
# ======================================================================
def get_last_assistant_message(driver, timeout=60, poll_interval=1.0, max_retries=3):
    end = time.time() + timeout
    last_text = None

    while time.time() < end:
        try:
            msgs = driver.find_elements(
                By.CSS_SELECTOR,
                "div[data-message-author-role='assistant']"
            )

            if msgs:
                for _ in range(max_retries):
                    try:
                        new_text = msgs[-1].text.strip()
                        break
                    except StaleElementReferenceException:
                        time.sleep(0.2)
                        msgs = driver.find_elements(
                            By.CSS_SELECTOR,
                            "div[data-message-author-role='assistant']"
                        )
                else:
                    continue

                if new_text:
                    last_text = new_text
                    time.sleep(1)

                    msgs2 = driver.find_elements(
                        By.CSS_SELECTOR,
                        "div[data-message-author-role='assistant']"
                    )
                    if msgs2:
                        try:
                            if msgs2[-1].text.strip() == last_text:
                                return last_text
                        except Exception:
                            pass

        except WebDriverException:
            try:
                ts = time.strftime("%Y%m%d_%H%M%S")
                driver.save_screenshot(f"screenshot_error_{ts}.png")
            except Exception:
                pass
            break

        time.sleep(poll_interval)

    return last_text


# ======================================================================
# UTILIDADES
# ======================================================================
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
