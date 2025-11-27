# dataset_farm.py – Versión final: un chat por campo para subgéneros + espera 30s antes de new_chat

import os
import time
import json
import uuid
import random
from dotenv import load_dotenv
import undetected_chromedriver as uc

from browser import (
    new_chat,
    delete_all_chats,
    wait_for_chat_ready,
    focus_and_type_prompt,
    get_last_assistant_message,
    current_chat_url,
    screenshot_debug,
    human_typing_fn
)

from farm_config import (
    CAMPOS,
    EJEMPLOS_POR_SUBGENERO,
    OUTPUT_DIR,
    SUBGENRES_PER_CHAT,   # si no lo usas, no pasa nada (se mantiene por compatibilidad)
    PROMPT_VARIANTS,      # idem
    # NOTA: No confíes en DEFAULT_WAIT_SECONDS desde farm_config: usamos la constante local abajo.
)

# ---------------------------
# CONFIG: tiempo de espera seguro antes de crear nuevo chat
# ---------------------------
IDLE_WAIT_SECONDS = 50  # <-- lo pediste: al menos 30 segundos

# ---------------------------
# Inicialización
# ---------------------------
load_dotenv()

def ensure_output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def append_jsonl(path, data):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False) + "\n")

# ---------------------------
# Limpieza básica para listas
# ---------------------------
def basic_filter_list(text):
    import re
    if not text:
        return []
    lines = []
    for part in re.split(r"[\r\n]+", text):
        part = part.strip()
        if not part:
            continue
        m = re.findall(r"(?:(?:\d+[\.\)])\s*)?(.*)", part)
        candidate = m[0].strip() if m else part

        if "," in candidate:
            for c in candidate.split(","):
                c = c.strip()
                if c:
                    lines.append(c)
        else:
            candidate = re.sub(r"^[\-\•\u2022]\s*", "", candidate)
            if candidate:
                lines.append(candidate)

    out = []
    seen = set()
    for it in lines:
        key = it.lower().strip()
        if key and key not in seen:
            seen.add(key)
            out.append(it.strip())
    return out

# ---------------------------
# Prompts probabilísticos (mantenidos)
# ---------------------------
GENRE_PROMPT_TEMPLATES = [
    "Dime una lista numerada y exhaustiva de géneros dentro del campo \"{campo}\". Cada género en una línea. Devuelve SOLO la lista, nada más (sin encabezados ni explicaciones).",
    "Lista todos los géneros existentes en el campo \"{campo}\" de forma numerada, uno por línea. IMPORTANTE: solo la lista, sin texto adicional.",
    "Proporciona exclusivamente una lista numerada de todos los géneros del campo \"{campo}\". No añadas nada más, ni comentarios.",
    "Genera una lista clara y completa, numerada, de géneros en \"{campo}\". Devuelve únicamente las líneas con géneros, sin otras palabras.",
    "Enumera TODOS los géneros (completos y existentes) dentro del campo \"{campo}\" en líneas numeradas. Devuelve únicamente esa lista."
]

SUBGENRE_PROMPT_TEMPLATES = [
    "Busca exhaustivamente y enumera TODOS los subgéneros dentro de \"{genero}\" (campo {campo}). Devuelve SOLO la lista numerada, nada más.",
    "Proporciona exclusivamente una lista numerada y completa de subgéneros de \"{genero}\" (campo {campo}). No añadas explicación ni texto extra.",
    "Genera una lista lo más completa posible de subgéneros dentro de \"{genero}\" (campo {campo}), uno por línea numerada. Solo la lista.",
    "Enumera TODOS los subgéneros conocidos de \"{genero}\" (campo {campo}) en una lista numerada. Devuelve únicamente esa lista, sin nada más.",
    "Dame únicamente una lista numerada de subgéneros dentro de \"{genero}\" (campo {campo}). Sé exhaustivo; no escribas nada adicional."
]

EXAMPLE_PROMPT_TEMPLATES = [
    "Genera un JSON válido con claves: sft, conversation, instruction, metadata. Contexto: campo='{campo}', genero='{genero}', subgenero='{sub}', index={index}. Devuelve SOLO el JSON sin texto adicional.",
    "Devuelve únicamente un objeto JSON válido que tenga sft, conversation, instruction y metadata. Contexto: campo='{campo}', genero='{genero}', subgenero='{sub}', index={index}. Nada más.",
    "Crea exclusivamente un JSON (sin comentarios) con las claves sft, conversation, instruction, metadata para: campo='{campo}', genero='{genero}', subgenero='{sub}', index={index}.",
    "Proporciona SOLO un JSON válido con campos: sft, conversation, instruction, metadata. Contexto completo: campo='{campo}', genero='{genero}', subgenero='{sub}', index={index}."
]

def choose_template(templates, **kwargs):
    """
    Elige aleatoriamente una plantilla y hace pequeñas variaciones.
    """
    tpl = random.choice(templates)
    # pequeña variación
    if random.random() < 0.25:
        tpl = tpl.replace("Devuelve SOLO", "Solo devuelve")
    if random.random() < 0.15:
        tpl = tpl.replace("Devuelve únicamente", "Devuelve únicamente")
    return tpl.format(**kwargs)

# ---------------------------
# Driver (sin perfil)
# ---------------------------
def start_driver_no_profile():
    options = uc.ChromeOptions()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--disable-features=IsolateOrigins,site-per-process")

    driver = uc.Chrome(options=options)
    driver.get("https://chat.openai.com")
    return driver

# ---------------------------
# Helper: safe new_chat (espera antes de crear)
# ---------------------------
def safe_new_chat(driver, wait_before=IDLE_WAIT_SECONDS):
    """
    Espera un tiempo (para evitar crear un chat mientras el modelo aún está pensando),
    y luego intenta new_chat().
    """
    if wait_before and wait_before > 0:
        print(f"[*] Esperando {wait_before}s antes de crear nuevo chat (previene race conditions)...")
        time.sleep(wait_before)
    ok = new_chat(driver)
    return ok

# ---------------------------
# Farm main
# ---------------------------
def farm_all(driver):
    ensure_output_dir()

    campos_file = os.path.join(OUTPUT_DIR, "campos_raw.json")
    generos_file = os.path.join(OUTPUT_DIR, "generos_by_campo.json")
    subgeneros_file = os.path.join(OUTPUT_DIR, "subgeneros_by_genero.json")

    sft_file = os.path.join(OUTPUT_DIR, "data_sft.jsonl")
    multiturn_file = os.path.join(OUTPUT_DIR, "data_multiturn.jsonl")
    instr_file = os.path.join(OUTPUT_DIR, "data_instruction.jsonl")
    meta_file = os.path.join(OUTPUT_DIR, "data_metadata.jsonl")

    campos_saved = {}
    generos_saved = {}
    subgeneros_saved = {}

    # ---------------------------
    # 1) CAMPOS — misma conversación (COMPORTAMIENTO ORIGINAL)
    # ---------------------------
    print("\n=== MODO: 1 SOLO CHAT PARA CAMPOS (COMPORTAMIENTO ORIGINAL) ===")
    ok = safe_new_chat(driver, wait_before=0)  # fresh chat para obtener géneros; no esperar aquí
    if not ok or not wait_for_chat_ready(driver, 40):
        print("[!] Chat no listo. Abortando.")
        return

    for campo in CAMPOS:
        print(f"\n--- FARM: CAMPO: {campo}")

        # Prompt probabilístico para géneros
        prompt = choose_template(GENRE_PROMPT_TEMPLATES, campo=campo)

        focus_and_type_prompt(driver, prompt, human_typing_fn)
        text = get_last_assistant_message(driver, 100)

        try:
            chat_link = current_chat_url(driver)
        except:
            chat_link = "UNKNOWN"

        ts = int(time.time())

        campos_saved[campo] = {"raw": text, "timestamp": ts, "chat_link": chat_link}
        save_json(campos_file, campos_saved)

        genres = basic_filter_list(text or "")
        generos_saved[campo] = {"genres": genres, "source_chat": chat_link}
        save_json(generos_file, generos_saved)

        print("Géneros detectados:", genres)

    # ---------------------------
    # 2) SUBGÉNEROS — UN CHAT por CAMPO (todos los géneros del campo en la misma conversación)
    # ---------------------------
    for campo, info in generos_saved.items():
        genres = info.get("genres", [])
        if not genres:
            continue

        print(f"\n=== Iniciando búsqueda de subgéneros PARA TODO EL CAMPO: {campo} (un chat único) ===")

        # eliminar conversaciones anteriores y abrir chat limpio PARA ESTE CAMPO
        try:
            delete_all_chats(driver)
        except Exception as e:
            print(f"[!] delete_all_chats() falló: {e}")

        ok = safe_new_chat(driver, wait_before=IDLE_WAIT_SECONDS)  # ESPERA 30s antes de crear chat por seguridad
        if not ok:
            print("[!] new_chat() falló; intentando continuar sin fresh...")

        if not wait_for_chat_ready(driver):
            print("[!] Chat no listo para subgéneros del campo {campo}, saltando campo.")
            continue

        # ahora, en este único chat, enviamos UN PROMPT POR CADA GENERO del campo, uno detrás de otro
        for genero in genres:
            print(f"\n--- FARM SUBGÉNEROS → {genero} (campo {campo}) — mismo chat del campo")

            prompt = choose_template(SUBGENRE_PROMPT_TEMPLATES, campo=campo, genero=genero)

            focus_and_type_prompt(driver, prompt, human_typing_fn)
            text = get_last_assistant_message(driver, 80)

            # Si no devuelven nada, damos un pequeño margen extra, pero no creamos chat nuevo
            if not text:
                print("[!] No hubo respuesta en el tiempo esperado; esperando unos segundos adicionales...")
                time.sleep(5)
                text = get_last_assistant_message(driver, 20)

            try:
                chat_link = current_chat_url(driver)
            except:
                chat_link = "UNKNOWN"

            ts = int(time.time())
            sub_list = basic_filter_list(text or "")

            key = f"{campo}|||{genero}"
            subgeneros_saved[key] = {
                "subgenres": sub_list,
                "raw": text,
                "timestamp": ts,
                "source_chat": chat_link
            }
            save_json(subgeneros_file, subgeneros_saved)

    # ---------------------------
    # 3) GENERAR EJEMPLOS — prompts probabilísticos para ejemplos
    # ---------------------------
    import re

    for key, info in subgeneros_saved.items():
        campo, genero = key.split("|||")
        for sub in info.get("subgenres", []):
            print(f"\n--- Generando ejemplos: {campo}/{genero}/{sub}")

            for i in range(EJEMPLOS_POR_SUBGENERO):
                # hacemos fresh (delete_all + new_chat) antes de cada ejemplo para tener contexto limpio
                try:
                    delete_all_chats(driver)
                except Exception as e:
                    print(f"[!] delete_all_chats() falló antes de ejemplo: {e}")

                ok = safe_new_chat(driver, wait_before=IDLE_WAIT_SECONDS)
                if not ok:
                    print("[!] new_chat() falló antes de ejemplo; continuando...")

                if not wait_for_chat_ready(driver):
                    print("[!] chat no listo para generar ejemplo, saltando...")
                    continue

                ll_prompt = choose_template(EXAMPLE_PROMPT_TEMPLATES, campo=campo, genero=genero, sub=sub, index=i)

                focus_and_type_prompt(driver, ll_prompt, human_typing_fn)
                text = get_last_assistant_message(driver, 120)

                if not text:
                    print("[!] No response para ejemplo; saltando.")
                    continue

                try:
                    m = re.search(r"{(.|\n)*}", text)
                    parsed = json.loads(m.group(0)) if m else json.loads(text)
                except Exception as e:
                    print(f"[!] No se pudo parsear JSON (error: {e}). Guardando raw para inspección.")
                    raw_path = os.path.join(OUTPUT_DIR, f"raw_example_{campo}_{genero}_{sub}_{i}.txt")
                    try:
                        with open(raw_path, "w", encoding="utf-8") as f:
                            f.write(text or "")
                        print(f"[!] Raw guardado en {raw_path}")
                    except Exception:
                        pass
                    continue

                entry_id = str(uuid.uuid4())

                try:
                    chat_link = current_chat_url(driver)
                except:
                    chat_link = "UNKNOWN"

                ts = int(time.time())

                # SFT (si viene mal formado, fallbacks)
                if isinstance(parsed.get("sft"), dict):
                    sft_obj = parsed["sft"]
                    sft_obj.setdefault("id", entry_id)
                    sft_obj.setdefault("category", campo)
                    sft_obj.setdefault("genre", genero)
                    sft_obj.setdefault("subgenre", sub)
                    append_jsonl(sft_file, sft_obj)
                else:
                    if parsed.get("sft"):
                        append_jsonl(os.path.join(OUTPUT_DIR, "data_sft_fallback.jsonl"),
                                    {"id": entry_id, "raw": parsed.get("sft"), "category": campo, "genre": genero, "subgenre": sub})

                # Multi-turn
                if isinstance(parsed.get("conversation"), list):
                    entry = {
                        "id": entry_id,
                        "category": campo,
                        "genre": genero,
                        "subgenre": sub,
                        "conversation": parsed["conversation"],
                        "timestamp": ts,
                        "chat_link": chat_link
                    }
                    append_jsonl(multiturn_file, entry)
                else:
                    if parsed.get("conversation"):
                        append_jsonl(os.path.join(OUTPUT_DIR, "data_multiturn_fallback.jsonl"),
                                    {"id": entry_id, "raw": parsed.get("conversation"), "category": campo, "genre": genero, "subgenre": sub})

                # Instruction
                if isinstance(parsed.get("instruction"), (dict, str, list)):
                    try:
                        instr_val = parsed.get("instruction")
                        entry = {
                            "id": entry_id,
                            "category": campo,
                            "genre": genero,
                            "subgenre": sub,
                            "instruction": instr_val,
                            "timestamp": ts,
                            "chat_link": chat_link
                        }
                        append_jsonl(instr_file, entry)
                    except Exception:
                        pass

                # Metadata
                if isinstance(parsed.get("metadata"), dict):
                    entry = {
                        "id": entry_id,
                        "category": campo,
                        "genre": genero,
                        "subgenre": sub,
                        "metadata": parsed["metadata"],
                        "timestamp": ts,
                        "chat_link": chat_link
                    }
                    append_jsonl(meta_file, entry)
                else:
                    if parsed.get("metadata"):
                        append_jsonl(os.path.join(OUTPUT_DIR, "data_metadata_fallback.jsonl"),
                                    {"id": entry_id, "raw": parsed.get("metadata"), "category": campo, "genre": genero, "subgenre": sub})

                print(f"Ejemplo {i+1}/{EJEMPLOS_POR_SUBGENERO} OK")

    print("\nFARMEO COMPLETADO. Revisa la carpeta:", OUTPUT_DIR)

# ---------------------------
# MAIN
# ---------------------------
if __name__ == "__main__":
    ensure_output_dir()
    driver = start_driver_no_profile()

    print("Abre la ventana del navegador y, si no estás logueado, inicia sesión MANUALMENTE en chat.openai.com.")
    input("Una vez logueado, presiona ENTER aquí para que el farmeo continúe automáticamente...")

    try:
        farm_all(driver)
    finally:
        try:
            driver.quit()
        except Exception:
            pass
