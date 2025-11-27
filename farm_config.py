# farm_config.py
# Configuración global para el farmeo

# Lista de CAMPOS que quieres farmear
CAMPOS = [
    "Matemáticas",
    "Programación",
    "Ciencia",
    "Ingeniería",
    "Medicina",
    "Economía",
    "Derecho básico",
    "Historia",
    "Geografía",
    "Cultura general",
    "Tecnología",
    "Definiciones",
    "Conceptos básicos",
    "Ejemplos reales",
    "Jerga técnica",
    "Contexto cultural",
    "Patrones de lenguaje entre disciplinas",
    "Razonamiento / Matemáticas",
    "Conversación / Instrucciones",
    "Multilingüe",
    "Lenguaje general (CHINO, ESPAÑOL E INGLÉS)",
    "Cadenas de pensamiento",
    "Datos de instrucciones y diálogos",
    "Entrenamiento masivo",
    "Arquitectura avanzada",
    "JSON estructurado",
    "Lógica",
    "Razonamiento con herramientas",
    "Agentes",
    "Largos contextos",
    "Compresión de contexto",
    "Explicaciones",
    "Roles",
    "Python",
    "C/C++",
    "JavaScript",
    "SQL",
    "Lógica simbólica",
    "Preguntas multistep",
    "Libros",
    "Artículos",
    "Blogs",
    "Noticias",
    "Conversaciones"
]

# Cantidad de ejemplos por subgénero
EJEMPLOS_POR_SUBGENERO = 20

# Carpeta donde se guardará el dataset
OUTPUT_DIR = "dataset_output"

# ================================
# Lógica de control de chats/subcalls
# ================================
# Cuántas búsquedas de SUBGÉNERO por cada "nuevo chat" (usuario pidió 4)
SUBGENRES_PER_CHAT = 4

# Cuántas plantillas/probabilidades usar para variar prompts
PROMPT_VARIANTS = 6

# Tiempo de espera por defecto entre acciones (ajustable)
DEFAULT_WAIT_SECONDS = 1.0
