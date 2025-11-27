import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
import time
import json
import random

def human_typing(element, text):
    """Simula escritura humana"""
    for char in text:
        element.send_keys(char)
        time.sleep(random.uniform(0.05, 0.2))

# 1. Abrir navegador
driver = uc.Chrome()

# 2. Abrir ChatGPT
driver.get("https://chat.openai.com/")

# 3. Esperar login manual
print("\nINSTRUCCIONES:")
print("1. Inicia sesión en la ventana que se abrió.")
print("2. Cuando estés dentro de ChatGPT, vuelve y pulsa ENTER.\n")
input("Presiona ENTER cuando ya hayas iniciado sesión >>> ")

print("Perfecto. Enviando mensaje...")

# 4. ENVIAR UN MENSAJE
prompt = "Dame una explicación corta sobre qué es la fotosíntesis."

# Buscar textarea
textarea = driver.find_element(By.TAG_NAME, "textarea")

# Escribir como humano
human_typing(textarea, prompt)

# Enviar mensaje (equivalente a Enter)
textarea.send_keys("\n")

# 5. Esperar respuesta
print("Esperando respuesta...")
time.sleep(10)

# 6. Obtener el último mensaje del bot
messages = driver.find_elements(By.CSS_SELECTOR, "div[data-message-author-role='assistant']")
response = messages[-1].text if messages else "No se encontró respuesta."

print("\nRespuesta recibida:")
print(response)

# 7. Guardar respuesta en archivo
data = {"prompt": prompt, "response": response}

with open("respuesta_chatgpt.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print("\nArchivo guardado como respuesta_chatgpt.json")

# 8. Cerrar navegador correctamente
driver.quit()
print("\nScript finalizado sin errores.")
