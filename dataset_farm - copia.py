import os
import time
import json
import uuid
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

from farm_config import CAMPOS, EJEMPLOS_POR_SUBGENERO, OUTPUT_DIR

# ============================================
# Inicialización
# ============================================
load_dotenv()

def ensure_output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def append_jsonl(path, data):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False) + "\n")


# ============================================
# Limpieza de listas
# ============================================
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


# ============================================
# Driver sin perfil
# ============================================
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


# ============================================
# PROCESO PRINCIPAL
# ============================================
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

    # ==========================================================
    # 1) CAMPOS — mismo comportamiento de siempre (misma conversación)
    # ==========================================================
    print("\n=== MODO: 1 SOLO CHAT PARA CAMPOS (COMPORTAMIENTO ORIGINAL) ===")

    ok = new_chat(driver)
    if not ok or not wait_for_chat_ready(driver, 40):
        print("[!] Chat no listo. Abortando.")
        return

    for campo in CAMPOS:
        print("\n--- FARM: CAMPO:", campo)

        prompt = (
            f"Dime una lista numerada y clara de géneros dentro del campo \"{campo}\". "
            "Cada género en una línea. Nada más."
        )

        focus_and_type_prompt(driver, prompt, human_typing_fn)
        text = get_last_assistant_message(driver, 100)

        try:
            chat_link = current_chat_url(driver)
        except:
            chat_link = "UNKNOWN"

        ts = int(time.time())

        campos_saved[campo] = {
            "raw": text,
            "timestamp": ts,
            "chat_link": chat_link
        }
        save_json(campos_file, campos_saved)

        genres = basic_filter_list(text or "")
        generos_saved[campo] = {"genres": genres, "source_chat": chat_link}
        save_json(generos_file, generos_saved)

        print("Géneros detectados:", genres)

    # ==========================================================
    # 2) SUBGÉNEROS — limpiar conversaciones y usar nuevo chat antes de cada subgénero
    # ==========================================================
    for campo, info in generos_saved.items():
        for genero in info.get("genres", []):
            print(f"\n--- FARM SUBGÉNEROS → {genero} (campo {campo})")

            # intentar eliminar conversaciones antes de crear nuevo chat
            try:
                delete_all_chats(driver)
            except Exception as e:
                print(f"[!] delete_all_chats() falló: {e}")

            ok = new_chat(driver)
            if not ok:
                print("[!] new_chat falló; continuando igual...")

            if not wait_for_chat_ready(driver):
                print("[!] chat no listo para subgénero, saltando...")
                continue

            prompt = (
                f"Dame una lista numerada de subgéneros dentro de \"{genero}\" "
                f"(campo {campo})."
            )

            focus_and_type_prompt(driver, prompt, human_typing_fn)
            text = get_last_assistant_message(driver, 80)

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

    # ==========================================================
    # 3) EJEMPLOS — limpiamos conversaciones y abrimos nuevo chat antes de cada ejemplo
    # ==========================================================
    import re

    for key, info in subgeneros_saved.items():
        campo, genero = key.split("|||")

        for sub in info.get("subgenres", []):
            print(f"\n--- Generando ejemplos: {campo}/{genero}/{sub}")

            for i in range(EJEMPLOS_POR_SUBGENERO):
                try:
                    delete_all_chats(driver)
                except Exception as e:
                    print(f"[!] delete_all_chats() falló antes de generar ejemplo: {e}")

                ok = new_chat(driver)
                if not ok:
                    print("[!] new_chat falló antes de generar ejemplo; intentando continuar...")

                if not wait_for_chat_ready(driver):
                    print("[!] chat no listo para generar ejemplo, saltando...")
                    continue

                ll_prompt = (
                    "Genera un JSON con claves: sft, conversation, instruction, metadata. "
                    f"Contexto: campo='{campo}', genero='{genero}', subgenero='{sub}', index={i}. "
                    "Devuelve SOLO el JSON válido, sin texto adicional."
                )

                focus_and_type_prompt(driver, ll_prompt, human_typing_fn)
                text = get_last_assistant_message(driver, 120)

                if not text:
                    print("[!] No response para ejemplo, saltando.")
                    continue

                try:
                    m = re.search(r"{(.|\n)*}", text)
                    parsed = json.loads(m.group(0)) if m else json.loads(text)
                except Exception as e:
                    print(f"[!] No se pudo parsear JSON: {e}. Guardando raw para inspección.")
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

                # SFT (proteger si viene string)
                if isinstance(parsed.get("sft"), dict):
                    sft_obj = parsed["sft"]
                    sft_obj.setdefault("id", entry_id)
                    sft_obj.setdefault("category", campo)
                    sft_obj.setdefault("genre", genero)
                    sft_obj.setdefault("subgenre", sub)
                    append_jsonl(sft_file, sft_obj)
                else:
                    # si viene como string o está ausente, guardar fallback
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
                if isinstance(parsed.get("instruction"), dict):
                    entry = {
                        "id": entry_id,
                        "category": campo,
                        "genre": genero,
                        "subgenre": sub,
                        "instruction": parsed["instruction"],
                        "timestamp": ts,
                        "chat_link": chat_link
                    }
                    append_jsonl(instr_file, entry)
                else:
                    if parsed.get("instruction"):
                        append_jsonl(os.path.join(OUTPUT_DIR, "data_instruction_fallback.jsonl"),
                                    {"id": entry_id, "raw": parsed.get("instruction"), "category": campo, "genre": genero, "subgenre": sub})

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


# ============================================
# MAIN
# ============================================
if __name__ == "__main__":

    ensure_output_dir()
    driver = start_driver_no_profile()

    print("Abre la ventana del navegador resultante y, si no estás logueado, inicia sesión MANUALMENTE en chat.openai.com.")
    input("Una vez logueado, presiona ENTER aquí para que el farmeo continúe automáticamente...")

    try:
        farm_all(driver)
    finally:
        try:
            driver.quit()
        except Exception:
            pass
