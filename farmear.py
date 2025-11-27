import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, ElementNotInteractableException
import time
import random

def human_typing(element, text):
    """Simula escritura humana"""
    for char in text:
        element.send_keys(char)
        time.sleep(random.uniform(0.05, 0.2))

options = uc.ChromeOptions()
options.add_argument("--disable-popup-blocking")
options.add_argument("--start-maximized")
options.add_argument("--disable-dev-shm-usage")
options.add_argument("--no-sandbox")
options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                     "AppleWebKit/537.36 (KHTML, like Gecko) "
                     "Chrome/142.0.7444.60 Safari/537.36")

print("Iniciando Chrome SIN perfil (sesión limpia)...")
driver = uc.Chrome(options=options)

try:
    CHATGPT_URL = "https://chat.openai.com/chat"
    print(f"Abriendo ChatGPT: {CHATGPT_URL}")
    driver.get(CHATGPT_URL)

    # Esperar si está en login
    try:
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "input[name='username'], input[type='email'], input[name='email']"))
        )
        print("Parece que estás en la pantalla de login. Por favor, inicia sesión MANUALMENTE en la ventana del navegador.")
        input("Después de iniciar sesión y estar en el chat, presiona ENTER aquí para continuar...")
    except TimeoutException:
        pass  # No está en login, continuamos

    # Esperar el área de texto (selector actualizado)
    try:
        WebDriverWait(driver, 30).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div#prompt-textarea.ProseMirror[contenteditable='true']"))
        )
        print("Campo de escritura visible encontrado, página lista.")
    except TimeoutException:
        print("No se encontró el campo de escritura de chat ni pantalla de login.")
        driver.save_screenshot("error_carga.png")
        print("Captura guardada como error_carga.png para inspección.")
        input("Presiona ENTER para cerrar el navegador y terminar...")
        driver.quit()
        exit(1)

    print("\nINSTRUCCIONES:")
    print("Si ChatGPT pide login, por favor inicia sesión MANUALMENTE en la ventana del navegador.")
    input("Cuando estés dentro del chat y puedas escribir, presiona ENTER para continuar >>> ")

    time.sleep(1)
    chat_input = driver.find_element(By.CSS_SELECTOR, "div#prompt-textarea.ProseMirror[contenteditable='true']")

    prompt = "AYUDA"
    print(f"Escribiendo el texto: {prompt}")

    human_typing(chat_input, prompt)
    chat_input.send_keys("\n")

    print("Esperando respuesta...")
    time.sleep(15)

    messages = driver.find_elements(By.CSS_SELECTOR, "div[data-message-author-role='assistant']")
    response = messages[-1].text if messages else "No se encontró respuesta."

    print("\nRespuesta recibida:")
    print(response)

    input("\nPresiona ENTER para cerrar el navegador y terminar el script...")

except ElementNotInteractableException as e:
    print("Error: El elemento no está interactuable:", e)
    driver.save_screenshot("error_interactable.png")
    print("Captura guardada como error_interactable.png para inspección.")
    input("Presiona ENTER para cerrar el navegador y terminar...")
except TimeoutException as e:
    print("Error: Timeout esperando elementos en la página:", e)
    driver.save_screenshot("error_timeout.png")
    print("Captura guardada como error_timeout.png para inspección.")
    input("Presiona ENTER para cerrar el navegador y terminar...")
except Exception as e:
    print("Error inesperado:", e)
    driver.save_screenshot("error_unexpected.png")
    print("Captura guardada como error_unexpected.png para inspección.")
    input("Presiona ENTER para cerrar el navegador y terminar...")
finally:
    driver.quit()
    print("\nScript finalizado.")
