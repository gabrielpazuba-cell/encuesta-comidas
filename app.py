import flet as ft
import flet_video as ftv
import asyncio
import time
import requests
import unicodedata
import difflib
import os
import hashlib
from datetime import datetime, timedelta, timezone
from datetime import time as time_cls
from flet.auth.providers import GoogleOAuthProvider

# La habilitación diaria de la encuesta (y la hora que se guarda en cada
# respuesta) tiene que basarse siempre en el horario de Argentina, sin
# importar en qué huso horario esté corriendo el servidor (Render corre en
# UTC). Argentina no cambia de horario en el año (UTC-3 fijo), así que
# alcanza con este offset fijo, sin depender de una base de datos de husos
# horarios (zoneinfo) que no siempre está disponible en todos los entornos.
ZONA_ARGENTINA = timezone(timedelta(hours=-3))


def ahora_argentina():
    return datetime.now(ZONA_ARGENTINA)


# ==========================================================
# --- CONFIGURACIÓN Y VARIABLES MODIFICABLES ---
# ==========================================================
SUPABASE_BASE_URL = "https://szlifnbfpbzempsrltot.supabase.co/rest/v1"
# "encuesta_comidas" es la tabla propia de esta app. Ojo: en este mismo
# proyecto de Supabase también existe "resultados_encuesta", que pertenece
# a otra app (evaluación cognitiva semanal) y no hay que tocarla.
SUPABASE_URL = f"{SUPABASE_BASE_URL}/encuesta_comidas"
SUPABASE_USUARIOS_URL = f"{SUPABASE_BASE_URL}/usuarios"
SUPABASE_KEY = "sb_publishable_sCVlACuKjCXauLHPUwGT2A_9Jtq7t3y"
HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json"
}

# Login con Google (opcional): a diferencia de la clave de Supabase de
# arriba, esto SÍ es un secreto real, así que no va hardcodeado acá.
# Se configura poniendo estas 3 variables de entorno (en Render, o en tu
# compu si querés probarlo local). Si no están seteadas, el botón de
# "Iniciar sesión con Google" directamente no aparece y la app sigue
# funcionando con el login por mail de siempre.
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URL = os.environ.get("GOOGLE_REDIRECT_URL", "")  # ej: https://tu-app.onrender.com/oauth_callback

COMIDAS_DEL_DIA = ["Desayuno", "Almuerzo", "Merienda", "Cena"]

# Dirección a la que escriben los participantes desde el botón "Contacto".
EMAIL_CONTACTO = "gamification.utdt@gmail.com"

# Límites de participación en el estudio. Cuando se alcanza cualquiera de los
# dos, la persona ya no puede completar más encuestas ni entrar al resto de la
# app: solo ve la pantalla de agradecimiento correspondiente.
MAX_CARGAS = 5           # cargas completas por participante
DIAS_PARTICIPACION = 15  # días disponibles, contados desde la primera carga (eran 10 hasta el 06/11/2026)

# Horario habitual de cada comida: se usa como sugerencia inicial en el
# reloj, pero cada persona lo puede editar libremente antes de confirmar.
HORARIOS_SUGERIDOS = {
    "Desayuno": time_cls(8, 0),
    "Almuerzo": time_cls(13, 0),
    "Merienda": time_cls(17, 0),
    "Cena": time_cls(21, 0),
}


# Para armar frases naturales: "el desayuno", "la merienda", etc.
ARTICULO_COMIDA = {
    "Desayuno": "el desayuno",
    "Almuerzo": "el almuerzo",
    "Merienda": "la merienda",
    "Cena": "la cena",
}

# Verbos en pasado (vos) para la pregunta "¿[verbo]?" de cada comida.
VERBO_PASADO = {
    "Desayuno": "desayunaste",
    "Almuerzo": "almorzaste",
    "Merienda": "merendaste",
    "Cena": "cenaste",
}

# Además de las 4 comidas principales, la encuesta pregunta por "snacking"
# una sola vez, al final de las 4 comidas: ahí se pueden cargar todas las
# colaciones del día, cada una con su hora.
#
# Las dos primeras claves quedan de cuando el snacking se preguntaba también
# entre desayuno/almuerzo y entre merienda/cena: ya no se usan para cargar,
# pero se mantienen para que el resumen siga mostrando bien los registros
# viejos que quedaron guardados con esas etiquetas en Supabase.
ETIQUETAS_SNACK = {
    "desayuno_almuerzo": "Snack entre desayuno y almuerzo",
    "merienda_cena": "Snack entre merienda y cena",
    "final": "Snack en otro momento",
}

# ==========================================================
# --- DESPLEGABLES DE COMIDAS Y BEBIDAS ---
# ----------------------------------------------------------
# La carga de items arranca eligiendo de estas listas (con opción "Otra
# comida"/"Otra bebida"), y después un campo de texto libre donde la
# persona cuenta qué fue exactamente (preparación, si fue plato principal
# o guarnición, marca, etc.). Antes era al revés (texto libre primero y
# un desplegable condicionado a lo escrito), pero era muy difícil que el
# desplegable se alineara con lo que la persona había puesto.
# ==========================================================
OPCION_OTRA_COMIDA = "Otra comida"
OPCION_OTRA_BEBIDA = "Otra bebida"

OPCIONES_DESPLEGABLE_COMIDA = [
    "Milanesa",
    "Asado / carne",
    "Pastas (fideos, ñoquis, ravioles...)",
    "Pollo",
    "Guiso / estofado",
    "Pizza",
    "Empanadas",
    "Tarta",
    "Sándwich",
    "Hamburguesa",
    "Ensalada",
    "Sopa",
    "Tostadas",
    "Medialunas / facturas",
    "Galletitas",
    "Alfajor",
    "Torta / postre",
    "Fruta",
    "Yogur / cereales",
    "Huevos",
    OPCION_OTRA_COMIDA,
]

OPCIONES_DESPLEGABLE_BEBIDA = [
    "Agua / agua saborizada",
    "Mate / tereré",
    "Café / café con leche",
    "Té",
    "Chocolatada / leche",
    "Jugo",
    "Licuado",
    "Gaseosa",
    "Cerveza",
    "Vino",
    OPCION_OTRA_BEBIDA,
]

# Tamaño de la porción autodeclarado (antes era un slider con una imagen
# que se agrandaba/achicaba, pero como la imagen se modificaba completa
# —plato y contenido— era difícil establecer una proporción clara).
TAMANOS_PORCION = ["Pequeña", "Mediana", "Grande"]

# Emoji ilustrativo para cada opción de los desplegables de arriba.
EMOJI_DESPLEGABLE = {
    "Milanesa": "🍖",
    "Asado / carne": "🥩",
    "Pastas (fideos, ñoquis, ravioles...)": "🍝",
    "Pollo": "🍗",
    "Guiso / estofado": "🍲",
    "Pizza": "🍕",
    "Empanadas": "🥟",
    "Tarta": "🥧",
    "Sándwich": "🥪",
    "Hamburguesa": "🍔",
    "Ensalada": "🥗",
    "Sopa": "🍜",
    "Tostadas": "🍞",
    "Medialunas / facturas": "🥐",
    "Galletitas": "🍪",
    "Alfajor": "🍫",
    "Torta / postre": "🍰",
    "Fruta": "🍎",
    "Yogur / cereales": "🥣",
    "Huevos": "🥚",
    OPCION_OTRA_COMIDA: "🍽️",
    "Agua / agua saborizada": "💧",
    "Mate / tereré": "🧉",
    "Café / café con leche": "☕",
    "Té": "🍵",
    "Chocolatada / leche": "🥛",
    "Jugo": "🧃",
    "Licuado": "🥤",
    "Gaseosa": "🥤",
    "Cerveza": "🍺",
    "Vino": "🍷",
    OPCION_OTRA_BEBIDA: "🥤",
}

# ==========================================================
# --- CATÁLOGO DE COMIDAS/BEBIDAS TÍPICAS ---
# ----------------------------------------------------------
# Hoy solo se usa para reconocer nombres de comidas escritos a mano (con
# errores de tipeo, plurales, etc.) y asignarles un emoji cuando el item
# no vino de los desplegables de arriba (ej. datos viejos).
# ==========================================================
CATALOGO_DETALLE = {
    # --- Comidas de almuerzo/cena ---
    "milanesa": [
        "Con puré", "Con papas fritas", "Con arroz", "Con ensalada", "Con fideos",
        "A caballo (con huevo)", "A la napolitana (con salsa y queso)", "Sola, sin acompañamiento",
        "Con verduras salteadas", "Con arroz y huevo frito",
    ],
    "asado": [
        "Con chimichurri", "Con ensalada", "Con papas fritas", "Con pan", "Con puré",
        "Con achuras (chinchulín, morcilla, etc.)", "Con provoleta", "Con salsa criolla",
        "Con verduras a la parrilla", "Solo, sin acompañamiento",
    ],
    "pasta": [
        "Con tuco (salsa de tomate)", "Con salsa blanca", "Con manteca y queso", "Con pesto",
        "Con crema", "Con estofado", "Con salsa boloñesa", "Con salsa rosa",
        "Con aceite y ajo", "Con verduras",
    ],
    "pollo al horno": [
        "Con papas", "Con ensalada", "Con puré", "Con arroz", "Con batatas",
        "Con verduras al horno", "Con limón", "Con curry", "Entero", "En trozos/presas",
    ],
    "guiso": [
        "De lentejas", "De carne", "De mondongo", "De arroz", "De fideos",
        "Con verduras", "Con chorizo", "Con papa", "De calabaza", "De porotos",
    ],
    "pizza": [
        "Muzzarella", "Napolitana", "Fugazzeta", "De jamón y morrón", "Calabresa",
        "Con rúcula", "Cuatro quesos", "Especial", "De anchoas", "Con huevo",
    ],
    "empanadas": [
        "De carne", "De pollo", "De jamón y queso", "De humita", "De verdura",
        "De queso", "Criollas (picantes)", "Árabes", "De atún", "Fritas",
    ],
    "tarta": [
        "De verdura", "De jamón y queso", "De choclo", "De calabaza", "De acelga",
        "De cebolla y queso", "De zapallitos", "Pascualina", "Caprese", "De espinaca",
    ],
    "sandwich de miga": [
        "De jamón y queso", "Triple", "De lomito", "De pollo", "De atún",
        "De vegetales", "Tostado", "Común (sin tostar)", "Con lechuga y tomate", "Integral",
    ],

    # --- Comidas de desayuno/merienda ---
    "tostadas": [
        "Con manteca y mermelada", "Con dulce de leche", "Con queso crema", "Con palta",
        "Con manteca", "Con miel", "Con jamón y queso", "Integrales", "Con huevo", "Francesas",
    ],
    "medialunas": [
        "De manteca", "De grasa", "Rellenas de dulce de leche", "Con jamón y queso",
        "Con mermelada", "Solas", "Tostadas", "Glaseadas", "Integrales", "Con manteca y mermelada",
    ],
    "facturas": [
        "Vigilantes", "Cañoncitos", "Sacramentos", "Bolas de fraile", "Churros",
        "Tortitas negras", "Libritos", "Espirales", "Palmeritas", "Surtidas",
    ],
    "alfajores": [
        "De maicena", "De chocolate", "Triples", "Marplatenses", "De dulce de leche",
        "Con coco", "Glaseados", "Negros", "Blancos", "Artesanales",
    ],
    "torta": [
        "De chocolate", "De manzana", "De zanahoria", "De cumpleaños", "Marmolada",
        "Esponjosa", "Con dulce de leche", "De vainilla", "Con crema", "Con frutas",
    ],

    # --- Bebidas ---
    "cafe con leche": [
        "Con azúcar", "Sin azúcar", "Con edulcorante", "Cortado", "Con medialunas",
        "Con leche entera", "Con leche descremada", "Doble", "Con canela", "Con espuma",
    ],
    "te": [
        "Negro", "Verde", "De manzanilla", "Con leche", "Con limón",
        "Saborizado", "Con azúcar", "Con edulcorante", "De boldo", "Frío",
    ],
    "mate": [
        "Cebado con bombilla", "Dulce", "Amargo", "Con yuyos", "Cocido",
        "Con leche", "Con azúcar", "Con edulcorante", "Con hierbas", "Con jengibre",
    ],
    "jugo de naranja": [
        "Exprimido", "En polvo", "En caja/tetrabrik", "Natural", "Con agua",
        "Sin azúcar", "Con hielo", "De otra fruta", "Mixto", "Light",
    ],
    "chocolatada": [
        "Fría", "Caliente", "Con cacao", "Industrial (de caja)", "Casera",
        "Con menos azúcar", "Con leche entera", "Con leche descremada", "Con hielo", "Batida",
    ],
    "gaseosa": [
        "Cola", "Cola light/zero", "Lima-limón", "Naranja", "Pomelo",
        "Con hielo", "En lata", "En botella", "Sin azúcar", "Saborizada",
    ],
    "agua": [
        "Sin gas", "Con gas", "Saborizada", "Mineral", "De la canilla",
        "Fría", "Con hielo", "Con limón", "En botella", "Natural",
    ],
    "vino": [
        "Tinto", "Blanco", "Rosado", "Con hielo", "Espumante",
        "Dulce", "Seco", "Con soda (vino y soda)", "De la casa", "Malbec",
    ],
    "soda": [
        "Sola", "Con jugo", "Con vino", "Con hielo", "De sifón",
        "Con limón", "Natural", "Con gaseosa", "Fría", "En botella",
    ],
    "cerveza": [
        "Rubia", "Negra", "IPA", "Sin alcohol", "Con limón (shandy)",
        "En lata", "En botella", "Tirada/de barril", "Artesanal", "Helada",
    ],
}

# Sinónimos/variantes frecuentes -> nombre canónico del catálogo de arriba.
# (además del matching difuso, esto resuelve los casos más comunes al toque)
SINONIMOS_DETALLE = {
    "milanesas": "milanesa",
    "milaneza": "milanesa",
    "milanesa de pollo": "milanesa",
    "milanesa de carne": "milanesa",
    "fideos": "pasta",
    "ñoquis": "pasta",
    "ravioles": "pasta",
    "canelones": "pasta",
    "lasagna": "pasta",
    "lasaña": "pasta",
    "pastas": "pasta",
    "pollo": "pollo al horno",
    "pollo horneado": "pollo al horno",
    "estofado": "guiso",
    "guisos": "guiso",
    "empanada": "empanadas",
    "tostada": "tostadas",
    "medialuna": "medialunas",
    "factura": "facturas",
    "alfajor": "alfajores",
    "tortas": "torta",
    "sandwich": "sandwich de miga",
    "sanguche": "sandwich de miga",
    "sanguche de miga": "sandwich de miga",
    "cafe": "cafe con leche",
    "café": "cafe con leche",
    "café con leche": "cafe con leche",
    "te con leche": "te",
    "té": "te",
    "yerba": "mate",
    "mates": "mate",
    "jugo": "jugo de naranja",
    "jugo de fruta": "jugo de naranja",
    "chocolatadas": "chocolatada",
    "leche chocolatada": "chocolatada",
    "gaseosas": "gaseosa",
    "coca cola": "gaseosa",
    "coca": "gaseosa",
    "sprite": "gaseosa",
    "aguas": "agua",
    "cervezas": "cerveza",
    "vinos": "vino",
    "sodas": "soda",
}

def _normalizar_texto(texto):
    """minúsculas, sin tildes, sin espacios de más (para poder comparar)."""
    texto = (texto or "").strip().lower()
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return " ".join(texto.split())


def _sin_plural(texto):
    # Achica "milanesas" -> "milanesa", "facturas" -> "factura", para que el
    # match funcione aunque la persona haya escrito en plural.
    if texto.endswith("es") and len(texto) > 4:
        return texto[:-2]
    if texto.endswith("s") and len(texto) > 3:
        return texto[:-1]
    return texto


_CLAVES_NORMALIZADAS = {_normalizar_texto(clave): clave for clave in CATALOGO_DETALLE}
_SINONIMOS_NORMALIZADOS = {_normalizar_texto(k): v for k, v in SINONIMOS_DETALLE.items()}


def clave_canonica_para_item(nombre_item):
    # Resuelve el nombre que escribió la persona (con errores de tipeo,
    # plurales, mayúsculas/tildes distintas) al nombre canónico del
    # catálogo de arriba, o None si no coincide con nada conocido.
    normalizado = _normalizar_texto(nombre_item)
    if not normalizado:
        return None

    candidatos = [normalizado, _sin_plural(normalizado)]

    # 1) Coincidencia exacta (con o sin plural) contra claves o sinónimos
    for candidato in candidatos:
        if candidato in _CLAVES_NORMALIZADAS:
            return _CLAVES_NORMALIZADAS[candidato]
        if candidato in _SINONIMOS_NORMALIZADOS:
            return _SINONIMOS_NORMALIZADOS[candidato]

    # 1.5) Coincidencia exacta de alguna palabra suelta dentro de la frase
    # (ej. "pizza de muzzarella" o "agua mineral" contienen una palabra que
    # sola sí es una clave o sinónimo conocido).
    for palabra in normalizado.split():
        palabra = _sin_plural(palabra)
        if palabra in _CLAVES_NORMALIZADAS:
            return _CLAVES_NORMALIZADAS[palabra]
        if palabra in _SINONIMOS_NORMALIZADOS:
            return _SINONIMOS_NORMALIZADOS[palabra]

    # 2) Coincidencia difusa (tolera errores de tipeo) contra claves y sinónimos
    universo = {**_CLAVES_NORMALIZADAS, **_SINONIMOS_NORMALIZADOS}
    for candidato in candidatos:
        parecidos = difflib.get_close_matches(candidato, universo.keys(), n=1, cutoff=0.72)
        if parecidos:
            return universo[parecidos[0]]

    return None


# ==========================================================
# --- EMOJI PARA CADA ITEM DE LA LISTA ---
# ----------------------------------------------------------
# En la lista de "comidas y bebidas cargadas" mostramos un emoji a modo
# ilustrativo. Los items ahora vienen de los desplegables, así que casi
# siempre alcanza con EMOJI_DESPLEGABLE (arriba); el matching difuso de
# abajo queda como red de seguridad para nombres escritos a mano.
# ==========================================================
EMOJI_CATALOGO = {
    "milanesa": "🍖", "asado": "🥩", "pasta": "🍝", "pollo al horno": "🍗",
    "guiso": "🍲", "pizza": "🍕", "empanadas": "🥟", "tarta": "🥧",
    "sandwich de miga": "🥪", "tostadas": "🍞", "medialunas": "🥐",
    "facturas": "🥐", "alfajores": "🍪", "torta": "🍰",
    "cafe con leche": "☕", "te": "🍵", "mate": "🧉", "jugo de naranja": "🧃",
    "chocolatada": "🥛", "gaseosa": "🥤", "agua": "🥛", "vino": "🍷",
    "soda": "🥤", "cerveza": "🍺",
}

# Ojo con el orden: las frases de más de una palabra van primero, para que
# "papas fritas" se detecte antes que la genérica "papa".
EMOJI_PALABRAS_EXTRA = {
    "papas fritas": "🍟",
    "ensalada": "🥗",
    "fruta": "🍎", "manzana": "🍎", "banana": "🍌", "naranja": "🍊",
    "pera": "🍐", "uva": "🍇", "frutilla": "🍓",
    "queso": "🧀", "huevo": "🥚", "sopa": "🍲", "pan": "🍞", "arroz": "🍚",
    "papa": "🥔", "yogur": "🥣", "yogurt": "🥣", "helado": "🍨",
}


def emoji_para_item(nombre_item, categoria):
    if nombre_item in EMOJI_DESPLEGABLE:
        return EMOJI_DESPLEGABLE[nombre_item]

    clave = clave_canonica_para_item(nombre_item)
    if clave in EMOJI_CATALOGO:
        return EMOJI_CATALOGO[clave]

    normalizado = _normalizar_texto(nombre_item)
    palabras = set(normalizado.split())
    palabras |= {_sin_plural(p) for p in palabras}
    for palabra, emoji in EMOJI_PALABRAS_EXTRA.items():
        if palabra in palabras or (len(palabra) >= 4 and palabra in normalizado):
            return emoji

    return "🍽️" if categoria == "Comida" else "🥤"

# ==========================================================
# --- IMÁGENES ---
# Poné acá los nombres de tus archivos PNG. Todos tienen que estar
# dentro de una carpeta llamada "assets" (al lado de este archivo).
# Si todavía NO tenés la imagen, dejá el valor en None y la app igual funciona.
# ==========================================================
FONDO = None                # Ej: "fondo.png"  -> fondo de todas las pantallas

# Video instructivo que se muestra antes de la primera encuesta. Vive en la
# carpeta "assets" y la app lo sirve desde su propia dirección, así que no
# depende de YouTube ni de ningún servicio externo. Es 1920x1080 (16:9).
#
# Cada app tiene el suyo, grabado con SU versión de la app (29/09/2026): la
# app 1 el "Instructivo GC", la app 2 el "GG" y la app 3 el "GN". Se llama
# instructivo_v2 para que ningún navegador siga mostrando el anterior desde
# su memoria, como podía pasar si se reemplazaba con el mismo nombre. Se le
# pasó el índice al principio del archivo (sin volver a comprimirlo), así
# empieza a verse antes de terminar de bajar.
VIDEO_INSTRUCTIVO = "/instructivo_v2.mp4"

# Logos institucionales (ESN + Laboratorio de Neurociencia Di Tella), que van
# en la pantalla de inicio y en el menú principal. El PNG tiene fondo
# transparente, así que se apoya bien sobre la tarjeta blanca de las
# pantallas. Poniéndolo en None, la app sigue andando sin mostrarlos.
LOGOS = "logos_esn_lndt.png"


# PBKDF2-HMAC-SHA256 con sal aleatoria por usuario y 600.000 iteraciones:
# recomendación vigente de OWASP (Password Storage Cheat Sheet) para que
# probar contraseñas por fuerza bruta sea lento incluso si la base de
# datos se filtrara.
PBKDF2_ITERACIONES = 600_000


def generar_salt():
    return os.urandom(16).hex()


def hash_contrasena(contrasena, salt_hex):
    salt = bytes.fromhex(salt_hex)
    derivado = hashlib.pbkdf2_hmac("sha256", contrasena.encode("utf-8"), salt, PBKDF2_ITERACIONES)
    return derivado.hex()


AFIRMACIONES_INICIALES = [
    "A veces tiro basura en la calle o en parques.",
    "Siempre reconozco mis errores, incluso cuando hacerlo puede traerme problemas.",
    "Cuando manejo un auto, siempre soy amable y respetuoso con los otros usuarios de la vía pública.",
    "Siempre acepto otros puntos de vista, incluso cuando son diferentes de los míos.",
    "A veces me la agarro con los demás cuando estoy de mal humor.",
    "Alguna vez me aproveché de una situación perjudicando otra persona.",
    "Escucho atentamente y dejo que las demás personas terminen de hablar cuando converso.",
    "Nunca dudo en ayudar en una emergencia.",
    "Cumplo mis promesas a toda costa.",
    "A veces hablo mal de alguien cuando no está presente.",
    "Nunca dejaría que otra persona se ocupe de mí.",
    "Siempre mantengo un trato amable y cordial, incluso cuando estoy estresado.",
    "Siempre mantengo la calma y me atengo a los hechos cuando hay un desacuerdo.",
    "Alguna vez no devuelvo algo que me prestaron.",
    "Siempre mantengo una alimentación equilibrada.",
    "A veces ayudo a otros para recibir algo a cambio.",
]


# Botón grande de la pantalla de bienvenida, la primera que se ve al abrir
# el link.
TEXTO_BOTON_COMENZAR = "COMENZAR EL REGISTRO ALIMENTARIO EN LÍNEA"

# En el menú principal el botón vive DENTRO de la tarjeta de estado, en la
# columna de "Hoy", así que va corto.
TEXTO_BOTON_MENU = "COMENZAR"

# Consentimiento informado: aparece una única vez, la primera vez que la
# persona toca el botón de comenzar, antes de cualquier otra sección.
#
# El texto va TEXTUAL como lo entregó el equipo de investigación. Es un
# documento que puede haber pasado por un comité de ética, así que no se
# reescribe, ni se resume, ni se le corrigen erratas por razones de diseño:
# si no entra en la pantalla, se arregla el layout, no el texto.
CONSENTIMIENTO_PARRAFOS = [
    # Corregido a pedido de Gabriel (18/08/2026): el original decía "de el
    # presente estudio". Es el único cambio sobre el texto entregado.
    "Acepto participar del presente estudio que dura 5 días durante los que "
    "completaré diariamente un registro en línea indicando los alimentos y "
    "bebidas que consumí (el día anterior). Cada registro toma aproximadamente "
    "15 minutos (esto puede variar para cada persona según el contenido a "
    "escribir cada día) y, solo durante este período, acepto recibir "
    "recordatorios diarios por correo electrónico que me ayuden a completar la "
    "tarea.",
    "Entiendo que mi participación es voluntaria y que puedo dejar el estudio "
    "en cualquier momento, sin consecuencias. La información que proporcione "
    "será tratada de manera confidencial y utilizada únicamente con fines de "
    "investigación.",
    "Al aceptar, confirmo que soy mayor de 18 años y que he leído y comprendido "
    "esta información.",
]

CONSENTIMIENTO_ACEPTA = "ACEPTA"
CONSENTIMIENTO_RECHAZA = "NO ACEPTA"


# Encuesta de cierre: aparece una única vez, al terminar la ÚLTIMA de las
# MAX_CARGAS cargas, antes de volver al menú. Se responde con una escala de
# 1 a 7 (1 = totalmente en desacuerdo, 4 = ni de acuerdo ni en desacuerdo,
# 7 = totalmente de acuerdo).
#
# Los enunciados son la traducción al español de una escala de engagement en
# tareas; en la app se muestran SOLO en español, por pedido expreso.
AFIRMACIONES_CIERRE = [
    "Sentí que me desconectaba durante la tarea.",
    "Perdí el interés en la tarea.",
    "Me distraje.",
    "Me sentí comprometido/a con terminar la tarea.",
    "Sentí que mi participación era importante para el resultado del estudio.",
    "Quise dedicar toda mi atención a la tarea.",
    "Sentí que participar en el estudio tenía sentido.",
    "Disfruté mientras realizaba la tarea.",
    "La tarea me resultó atrapante.",
    "Me sentí motivado/a a hacer un esfuerzo extra durante la tarea.",
]

CIERRE_MINIMO = 1
CIERRE_MAXIMO = 7
CIERRE_ANCLAS = {
    1: "totalmente en desacuerdo",
    4: "ni de acuerdo ni en desacuerdo",
    7: "totalmente de acuerdo",
}


# ==========================================================
# DESDE QUÉ APARATO SE HIZO CADA REGISTRO
# ----------------------------------------------------------
# Pedido de Gabriel (01/10/2026), igual en las tres apps: saber si cada
# registro diario se hizo desde un celular, una tablet o una computadora.
# Ver fila_del_dispositivo, adentro de main.
# ==========================================================
NOMBRES_DE_SISTEMA = {
    ft.PagePlatform.ANDROID: "Android",
    ft.PagePlatform.ANDROID_TV: "Android TV",
    ft.PagePlatform.IOS: "iOS (iPhone o iPad)",
    ft.PagePlatform.WINDOWS: "Windows",
    ft.PagePlatform.MACOS: "macOS",
    ft.PagePlatform.LINUX: "Linux",
}


def navegador_de(agente):
    """El navegador, sacado del "user agent" (lo que el navegador dice de sí
    mismo). El orden importa: Edge, Opera y el de Samsung también dicen
    "Chrome", y Chrome también dice "Safari"."""
    agente = agente or ""
    for marca, nombre in (
        ("SamsungBrowser", "Samsung Internet"),
        ("EdgA/", "Edge"),
        ("EdgiOS/", "Edge"),
        ("Edg/", "Edge"),
        ("OPR/", "Opera"),
        ("FxiOS/", "Firefox"),
        ("Firefox/", "Firefox"),
        ("CriOS/", "Chrome"),
        ("Chrome/", "Chrome"),
        ("Safari/", "Safari"),
    ):
        if marca in agente:
            return nombre
    return "otro"


def tipo_de_aparato(plataforma, ancho, alto):
    """Devuelve "celular", "tablet" o "computadora", según el sistema y la
    pantalla.

    En Android y en iOS decide la pantalla: si su lado más corto mide menos
    de 600 puntos es un celular, y si no, una tablet (es el mismo corte que
    usa Android). Flutter reconoce el iPad como iOS aunque su navegador se
    presente como una Mac.
    """
    if plataforma in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS):
        return "celular" if min(ancho or 0, alto or 0) < 600 else "tablet"
    if plataforma in (ft.PagePlatform.WINDOWS, ft.PagePlatform.MACOS, ft.PagePlatform.LINUX):
        return "computadora"
    return "otro"


# ==========================================================
# AVISOS EN ROJO DEBAJO DE LOS CAMPOS
# ----------------------------------------------------------
# En Flet 0.84 los campos de texto llaman a ese aviso `error`, y los
# desplegables `error_text`. Con el nombre equivocado Flet no protesta: el
# aviso simplemente no aparece. Pasó en las tres apps: en "Contanos sobre
# vos" salía "Revisá los campos marcados en rojo" sin nada en rojo, porque
# Nombre, Edad y Ocupación no se marcaban (lo encontró una colaboradora,
# 05/10/2026). Por eso todos los avisos pasan por acá.
# ==========================================================
def marcar_error(campo, texto):
    """Pone el aviso en rojo debajo de un campo, o lo saca con None."""
    if isinstance(campo, ft.Dropdown):
        campo.error_text = texto
    else:
        campo.error = texto


# ==========================================================
# TOQUES REPETIDOS EN LAS PREGUNTAS DE SÍ / NO
# ----------------------------------------------------------
# Las preguntas de cada comida ("¿Ayer merendaste?", "¿Ayer cenaste?") y la
# de si se comió algo fuera de las comidas tienen el "Sí" y el "No" en el
# mismo lugar de la pantalla. Si alguien tocaba "No" dos veces seguidas
# (por ejemplo porque la página tardaba en responder), el segundo toque caía
# en la pregunta siguiente apenas aparecía y la contestaba "No" sin que la
# persona llegara a verla. Le pasó a una participante de la app 1: le quedó
# que no cenó (reportado el 09/10/2026). Por eso esos botones no hacen caso
# durante el primer segundo después de que aparece la pregunta. Nadie la lee
# y contesta tan rápido, así que a quien contesta normal no le cambia nada.
# Desde el 11/11/2026 los botones además llegan desactivados durante ese
# segundo (ver esperar_antes_de_responder, dentro de main).
# ==========================================================
ESPERA_ANTES_DE_RESPONDER = 1.0  # segundos


def toque_apurado(aparecio):
    """Si el toque llegó antes de que pasara ESPERA_ANTES_DE_RESPONDER desde
    que apareció la pregunta (aparecio es el time.monotonic() de ese
    momento). En ese caso es un toque repetido de la pantalla anterior, y se
    ignora."""
    return time.monotonic() - aparecio < ESPERA_ANTES_DE_RESPONDER


# ==========================================================
# RESPUESTAS DEL NAVEGADOR QUE LLEGAN TARDE
# ----------------------------------------------------------
# Algunas cosas el servidor se las tiene que preguntar al navegador y esperar
# la respuesta: por ejemplo, si el video está andando (ver vigilar_arranque).
# Si mientras la respuesta viaja la persona cambia de pantalla (tocó "Ya lo
# vi, continuar" o "Atrás"), el video deja de existir para el servidor. Flet
# 0.84 trata esa respuesta tardía como un error grave: corta la conexión con
# ese navegador, y la persona se queda con la pantalla trabada o tiene que
# recargar la página y perder lo que venía cargando. Esto se veía en la
# pantalla del video, que en la app 1 sale todos los días (reportado el
# 04/11 y el 10/11/2026).
#
# Arreglo (11/11/2026): una respuesta tardía se entrega igual a quien la
# estaba esperando, y la conexión sigue. No hace falta nada más: quien
# preguntaba ve que su pantalla ya no está y termina solo.
#
# Toca una pieza interna de Flet, así que depende de la versión: está fija
# en 0.84.0 en requirements.txt. Si algún día se cambia, revisar que
# handle_invoke_method_results siga existiendo y haciendo lo mismo.
# ==========================================================
from flet.messaging.session import Session as _SesionDeFlet

_atender_respuesta_de_flet = _SesionDeFlet.handle_invoke_method_results


def _atender_respuesta_sin_cortar(self, control_id, call_id, result, error):
    try:
        _atender_respuesta_de_flet(self, control_id, call_id, result, error)
    except RuntimeError:
        # El control ya no está en pantalla. Se le entrega la respuesta a
        # quien la esperaba (si todavía la espera), para que no quede colgado.
        esperando = getattr(self, "_Session__method_calls", {})
        respuestas = getattr(self, "_Session__method_call_results", None)
        aviso = esperando.pop(call_id, None)
        if aviso is not None and respuestas is not None:
            respuestas[aviso] = (result, error)
            aviso.set()
        print(f"Respuesta tardía del navegador (control {control_id} ya fuera de pantalla): se ignora sin cortar la conexión.")


_SesionDeFlet.handle_invoke_method_results = _atender_respuesta_sin_cortar


def main(page: ft.Page):
    page.title = "Registro Diario de Comidas"
    # El tamaño de ventana fijo solo tiene sentido en escritorio. En celular
    # (o en el navegador) la app tiene que ocupar la pantalla real del
    # dispositivo, no un recuadro de 400x750.
    if page.platform in (ft.PagePlatform.WINDOWS, ft.PagePlatform.MACOS, ft.PagePlatform.LINUX):
        page.window.width = 400
        page.window.height = 750
    page.vertical_alignment = ft.MainAxisAlignment.CENTER
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 0

    # Ancho responsivo para inputs/botones: usa 300px como diseño base,
    # pero nunca más ancho que la pantalla disponible (con margen para el
    # padding/margin de la tarjeta), y nunca menos de 220px.
    def ancho_campo(base=300):
        disponible = (page.width or (base + 70)) - 70
        return max(220, min(base, disponible))

    # --- ESTADO DE LA APLICACIÓN ---
    estado = {
        "email": "",
        "usuario_id": None,
        "modo_local": False,              # True cuando se entra con el acceso piloto (no toca Supabase)
        "sesiones_historicas": 0,
        "ultima_fecha_completado": None,  # "YYYY-MM-DD" o None
        "fecha_primera_carga": None,      # "YYYY-MM-DD": desde acá se cuentan los DIAS_PARTICIPACION
        "_dashboard_token": None,         # controla el hilo de la cuenta regresiva
        "_latido_token": None,            # controla el hilo del latido (mantener viva la conexión)

        "tiene_password": True,    # False si entró solo con Google (no tiene contraseña propia)
        "pregunta_seguridad": "",  # solo el texto de la pregunta (no la respuesta), para precargarla en "Mi perfil"

        "nombre": "",       # cómo se lo saluda ("Hola, {nombre}!"); si está vacío se usa el email
        "edad": None,
        "genero": "",       # obligatorio al completar el perfil por primera vez
        "educacion": "",
        "ocupacion": "",
        "ubicacion": "",    # provincia donde vive
        "vio_instrucciones": False,  # si ya vio la pantalla de instrucciones/video alguna vez
        "preguntas_previas_completas": False,  # si ya respondió las dos preguntas previas a la checklist
        "encuesta_inicial_completa": False,  # si ya completó la checklist de afirmaciones (solo se hace una vez)

        "indice_comida": 0,
        "hora_ingresada": "",
        "_hora_snack_temp": None,  # hora elegida para el snack que se está por cargar (antes de confirmar)
        "_contexto_snack": None,   # None = comida principal; o una clave de ETIQUETAS_SNACK si se está en un bloque de snacks
        "_snacks_en_bloque": 0,    # cuántos snacks ya cargó en el bloque actual (cambia el texto de la pregunta)

        "items_temporales": [],
        "indice_item_actual": 0,

        # Datos acumulados en memoria durante la encuesta; se mandan todos
        # a Supabase de una sola vez al finalizar.
        "comidas": {i: {"tuvo": None, "hora": None, "items": []} for i in range(len(COMIDAS_DEL_DIA))},
        "snacks_pendientes": {k: [] for k in ETIQUETAS_SNACK},
    }

    # ==========================================================
    # SISTEMA DE NAVEGACIÓN (para el botón "volver atrás")
    # ----------------------------------------------------------
    # historial: va guardando las pantallas por las que pasaste.
    # historial_adelante: guarda las pantallas que se saltearon con "volver".
    # ir_a(pantalla): avanza a una pantalla nueva (limpia el adelante).
    # volver(): retrocede guardando la pantalla actual en historial_adelante.
    # adelantar(): avanza de nuevo si el usuario había vuelto atrás.
    # ==========================================================
    historial = []
    historial_adelante = []

    # Al rotar el celular o cambiar el tamaño de la ventana, volvemos a
    # dibujar la pantalla actual para que los anchos responsivos se recalculen.
    # OJO: en celular, cuando aparece/desaparece el teclado también se
    # dispara on_resize (cambia el alto, no el ancho). Si redibujáramos la
    # pantalla entera en ese momento, se perdía lo que la persona estaba
    # escribiendo y a veces los botones quedaban sin responder. Por eso acá
    # solo redibujamos si el ANCHO cambió de verdad (rotación de pantalla),
    # ignorando los cambios de alto por el teclado.
    _ultimo_ancho = {"valor": None}

    def _al_cambiar_tamano(e):
        ancho_actual = page.width
        ancho_previo = _ultimo_ancho["valor"]
        _ultimo_ancho["valor"] = ancho_actual
        if historial and ancho_previo is not None and ancho_actual is not None and abs(ancho_actual - ancho_previo) > 20:
            historial[-1]()

    page.on_resize = _al_cambiar_tamano

    def ir_a(pantalla_funcion):
        estado["_dashboard_token"] = None
        historial_adelante.clear()
        # Captura el contexto de navegación en el momento de la llamada.
        # Al volver atrás o adelante, se restaura este contexto antes de
        # redibujar la pantalla, para que cada pantalla siempre vea el
        # estado correcto (qué comida, qué hora, qué items estaban cargados).
        _idx   = estado["indice_comida"]
        _ctx   = estado["_contexto_snack"]
        _snk   = estado["_snacks_en_bloque"]
        _hora  = estado["hora_ingresada"]
        _items = estado["items_temporales"]  # referencia compartida (no copia)

        def entry():
            estado["indice_comida"]     = _idx
            estado["_contexto_snack"]   = _ctx
            estado["_snacks_en_bloque"] = _snk
            estado["hora_ingresada"]    = _hora
            estado["items_temporales"]  = _items
            pantalla_funcion()

        # Cada paso del historial recuerda qué pantalla es y de qué momento
        # del día (comida, bloque de snacks y número de snack), para saber
        # después si el camino guardado para adelante sigue sirviendo (ver
        # es_la_de_adelante).
        entry.pantalla = pantalla_funcion
        entry.momento = (_idx, _ctx, _snk)
        historial.append(entry)
        pantalla_funcion()

    def volver(e=None):
        if len(historial) > 1:
            estado["_dashboard_token"] = None
            historial_adelante.append(historial.pop())  # guarda la pantalla actual para poder volver
            historial[-1]()

    def adelantar(e=None):
        if historial_adelante:
            estado["_dashboard_token"] = None
            fn = historial_adelante.pop()
            historial.append(fn)
            fn()

    def es_la_de_adelante(pantalla_funcion, momento):
        """Si la pantalla guardada para adelante es justo esta, del mismo
        momento del día (comida, bloque de snacks y número de snack)."""
        if not historial_adelante:
            return False
        siguiente = historial_adelante[-1]
        return (
            getattr(siguiente, "pantalla", None) is pantalla_funcion
            and getattr(siguiente, "momento", None) == momento
        )

    def avanzar_o_adelantar(fn_siguiente):
        """Al avanzar hacia adelante, si ya recorrimos estas pantallas antes
        (hay historial de avance), retomamos desde ahí en vez de crear una ruta
        nueva. Así los datos de comidas ya cargadas se mantienen intactos.

        Pero SOLO si la pantalla guardada para adelante es justo la que toca
        ahora. Si la persona volvió atrás y cambió la respuesta (había dicho
        que no desayunó y ahora dice que sí), el camino guardado ya no sirve:
        seguirlo la mandaba a la comida siguiente sin dejarla cargar lo que
        comió (reportado con un video el 29/09/2026; pasaba en las 3 apps).
        En ese caso se descarta y se va a la pantalla que corresponde.
        """
        momento = (estado["indice_comida"], estado["_contexto_snack"], estado["_snacks_en_bloque"])
        if es_la_de_adelante(fn_siguiente, momento):
            adelantar()
        else:
            ir_a(fn_siguiente)

    # ==========================================================
    # CRONÓMETRO DEL REGISTRO DEL DÍA
    # ----------------------------------------------------------
    # Mide cuánto tarda cada persona en hacer su registro diario: el total
    # (desde que entra a la encuesta, video de instrucciones incluido, hasta
    # que toca enviar) y cuánto de ese tiempo pasó en cada parte
    # (instrucciones, cada comida, snacks).
    #
    # Hasta el 06/08/2026 la app medía los segundos de cada pantalla, pero
    # con el rediseño del 07/08/2026 (guardar todo junto al final, para
    # poder ir y volver por la encuesta) esa medición se perdió. Se recuperó
    # el 01/12/2026 con este cronómetro, que convive con la navegación libre.
    #
    # Cómo mide: cada vez que se dibuja una pantalla (ver pantalla()), el
    # rato desde la pantalla anterior se le suma a la parte a la que
    # pertenecía esa pantalla anterior. Si la persona vuelve atrás al
    # desayuno y lo corrige, ese rato se le suma al desayuno. Usa
    # time.monotonic(), al que no lo afectan los cambios del reloj.
    # ==========================================================
    def arrancar_cronometro():
        estado["_crono"] = {
            "inicio": time.monotonic(),
            "inicio_reloj": ahora_argentina().strftime("%Y-%m-%dT%H:%M:%S"),
            "tramos": {},          # parte de la encuesta -> segundos acumulados
            "tramo_actual": None,  # parte de la pantalla que está a la vista
            "desde": None,         # desde cuándo está a la vista
            "total": None,         # se fija una sola vez, al tocar enviar
        }

    def tramo_de_la_pantalla():
        """A qué parte de la encuesta pertenece la pantalla que se dibuja."""
        funcion = getattr(historial[-1], "pantalla", None) if historial else None
        if funcion is mostrar_instrucciones:
            return "Instrucciones"
        if funcion not in (
            mostrar_pregunta_hora,
            mostrar_ingreso_items,
            mostrar_tamano_item,
            mostrar_pregunta_snack,
            mostrar_hora_snack,
        ):
            return "Otras pantallas"
        if estado["_contexto_snack"] is not None or estado["indice_comida"] >= len(COMIDAS_DEL_DIA):
            return "Snacks"
        return COMIDAS_DEL_DIA[estado["indice_comida"]]

    def _sumar_al_tramo(crono, ahora):
        if crono["tramo_actual"] is not None:
            tramo = crono["tramo_actual"]
            crono["tramos"][tramo] = crono["tramos"].get(tramo, 0.0) + (ahora - crono["desde"])

    def anotar_tiempo_de_pantalla():
        """Se llama cada vez que se dibuja una pantalla (desde pantalla())."""
        crono = estado.get("_crono")
        if not crono or crono["total"] is not None:
            return  # no hay un registro del día en curso
        ahora = time.monotonic()
        _sumar_al_tramo(crono, ahora)
        crono["tramo_actual"] = tramo_de_la_pantalla()
        crono["desde"] = ahora

    def parar_cronometro():
        """Al tocar enviar: cierra la parte en curso y fija el total.

        Si el envío falla y la persona toca "Reintentar", no se vuelve a
        medir: el total queda hasta la primera vez que mandó la encuesta.
        """
        crono = estado.get("_crono")
        if not crono or crono["total"] is not None:
            return
        ahora = time.monotonic()
        _sumar_al_tramo(crono, ahora)
        crono["tramo_actual"] = None
        crono["total"] = ahora - crono["inicio"]

    def segundos_del_tramo(nombre):
        """Segundos que pasó en una parte de la encuesta (None si no pasó)."""
        crono = estado.get("_crono")
        if not crono or nombre not in crono["tramos"]:
            return None
        return round(crono["tramos"][nombre], 1)

    # ==========================================================
    # DIBUJANTE DE PANTALLAS
    # ----------------------------------------------------------
    # Esta función arma cada pantalla: agrega el fondo, la "tarjeta"
    # blanca con el contenido y el botón de volver arriba a la izquierda.
    # Todas las pantallas la usan, así el diseño queda unificado.
    # ==========================================================
    def pantalla(*controles, mostrar_volver=True, overlays=None):
        # Antes de dibujar: suma al cronómetro el rato que estuvo en la
        # pantalla anterior (ver CRONÓMETRO DEL REGISTRO DEL DÍA).
        anotar_tiempo_de_pantalla()
        page.controls.clear()
        page.overlay.clear()
        if overlays:
            page.overlay.extend(overlays)

        filas = []
        # Botones de navegación atrás / adelante
        if mostrar_volver:
            botones_nav = []
            if len(historial) > 1:
                botones_nav.append(
                    ft.IconButton(
                        icon=ft.Icons.ARROW_BACK,
                        tooltip="Volver",
                        on_click=volver,
                        icon_color=ft.Colors.WHITE,
                        bgcolor=ft.Colors.BLUE_400,
                    )
                )
            if historial_adelante:
                botones_nav.append(
                    ft.IconButton(
                        icon=ft.Icons.ARROW_FORWARD,
                        tooltip="Ir para adelante",
                        on_click=adelantar,
                        icon_color=ft.Colors.WHITE,
                        bgcolor=ft.Colors.BLUE_400,
                    )
                )
            if botones_nav:
                filas.append(ft.Row(botones_nav, alignment=ft.MainAxisAlignment.START, spacing=8))
        filas.extend(controles)

        columna = ft.Column(
            filas,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=15,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

        tarjeta = ft.Container(
            content=columna,
            padding=20,
            margin=15,
            border_radius=20,
            bgcolor=ft.Colors.with_opacity(0.92, ft.Colors.WHITE),  # blanco semitransparente
            expand=True,
        )

        if FONDO:
            # Fondo con imagen: la imagen ocupa toda la pantalla y la tarjeta va encima
            fondo = ft.Stack(
                [
                    ft.Image(src=FONDO, fit=ft.BoxFit.COVER, expand=True),
                    ft.Container(content=tarjeta, alignment=ft.Alignment.CENTER, expand=True),
                ],
                expand=True,
            )
            page.add(fondo)
        else:
            # Sin imagen de fondo: solo la tarjeta
            page.add(ft.Container(content=tarjeta, alignment=ft.Alignment.CENTER, expand=True))

        page.update()
        _iniciar_latido()

    def mostrar_error_guardado():
        # Se usa cuando falla el guardado en Supabase (ej. corte de
        # conexión momentáneo): avisamos y NO avanzamos de pantalla, para
        # que la persona pueda tocar el botón de nuevo y reintentar sin
        # perder la respuesta que ya cargó.
        page.show_dialog(
            ft.SnackBar(
                ft.Text("No se pudo guardar. Revisá tu conexión y tocá el botón de nuevo."),
                bgcolor=ft.Colors.RED_400,
            )
        )

    # Late "latido" (heartbeat): en algunos casos Render corta la conexión
    # en vivo con la app si pasa un ratito sin que viaje ningún dato entre
    # el navegador y el servidor (a veces bastan varios segundos), y ahí
    # parece que la app "deslogueó" cuando en realidad se reconectó de
    # cero. Para evitarlo, mientras se está mostrando cualquier pantalla
    # mandamos una actualización liviana cada 20 segundos, así la conexión
    # nunca queda del todo quieta. Cada pantalla nueva cancela el latido
    # de la anterior (por eso el token), para no ir acumulando latidos.
    #
    # Desde el 11/11/2026 es una tarea del event loop (ver lanzar_tarea) en
    # vez de un hilo aparte: Flet no está hecho para que se le actualice la
    # pantalla desde otro hilo, y eso podía demorar o mezclar pantallas.
    def _iniciar_latido():
        token = object()
        estado["_latido_token"] = token

        async def latir():
            while estado.get("_latido_token") is token:
                await asyncio.sleep(20)
                if estado.get("_latido_token") is not token:
                    return
                try:
                    page.update()
                except Exception:
                    return

        lanzar_tarea(latir)

    # Botón de contacto: se usa en el login y en el menú principal.
    #
    # No alcanza con abrir un enlace "mailto" y listo: si la persona no tiene
    # un programa de correo asociado en su navegador (muy común en una compu
    # de escritorio), al tocarlo no pasa absolutamente nada y parece que el
    # botón está roto. Por eso primero mostramos un cartel con la dirección
    # a la vista, con la opción de copiarla o de intentar abrir el correo.
    def abrir_contacto(e=None):
        # Solo mostrar la dirección y ofrecer copiarla.
        #
        # No se puede abrir el correo desde acá: en Flet el clic viaja al
        # servidor y la orden de abrir el enlace vuelve desde ahí, así que
        # para el navegador deja de ser "algo que tocó el usuario" y bloquea
        # tanto los mailto como las pestañas nuevas. Probado sin éxito en
        # computadora y en celular.
        aviso = ft.Text("", size=12, color=ft.Colors.GREEN_700, text_align=ft.TextAlign.CENTER)

        def cerrar(_=None):
            page.pop_dialog()

        async def copiar(_=None):
            await page.clipboard.set(EMAIL_CONTACTO)
            aviso.value = "¡Copiada! Pegala en tu correo."
            page.update()

        page.show_dialog(ft.AlertDialog(
            title=ft.Text("Contacto"),
            content=ft.Column(
                [
                    ft.Text(
                        "Ante cualquier duda o problema, escribinos a:",
                        text_align=ft.TextAlign.CENTER,
                    ),
                    # La dirección va grande, en un recuadro y seleccionable:
                    # en el celular se copia manteniéndola presionada, y en la
                    # computadora se puede marcar con el mouse.
                    ft.Container(
                        content=ft.SelectionArea(
                            content=ft.Text(
                                EMAIL_CONTACTO,
                                size=17,
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.BLUE_800,
                                selectable=True,
                                text_align=ft.TextAlign.CENTER,
                            )
                        ),
                        padding=14,
                        bgcolor=ft.Colors.BLUE_50,
                        border_radius=8,
                        alignment=ft.Alignment.CENTER,
                    ),
                    ft.OutlinedButton(
                        "Copiar dirección",
                        icon=ft.Icons.CONTENT_COPY,
                        on_click=copiar,
                        width=250,
                    ),
                    ft.Text(
                        "También podés mantenerla presionada para seleccionarla y copiarla.",
                        size=11,
                        color=ft.Colors.GREY_600,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    aviso,
                ],
                tight=True,
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            actions=[ft.TextButton("Cerrar", on_click=cerrar)],
        ))

    def boton_contacto():
        return ft.TextButton(
            "Contacto",
            icon=ft.Icons.MAIL_OUTLINE,
            on_click=abrir_contacto,
            tooltip=f"Escribinos a {EMAIL_CONTACTO}",
        )

    def logos_institucionales(ancho=None):
        """Los logos de ESN y del Laboratorio de Neurociencia Di Tella.

        Devuelve una LISTA para poder desparramarla con * dentro de
        pantalla(): si LOGOS quedara en None, no agrega nada y las pantallas
        siguen funcionando igual que antes.
        """
        if not LOGOS:
            return []
        return [
            ft.Image(
                src=LOGOS,
                width=ancho or ancho_campo(),
                fit=ft.BoxFit.CONTAIN,
            )
        ]

    # ==========================================================
    # PANTALLA 1: LOGIN / REGISTRO POR EMAIL
    # ----------------------------------------------------------
    # Cada usuario se identifica con su mail + contraseña. Si el mail no
    # existe todavía en Supabase se crea una cuenta nueva con esa
    # contraseña (alta automática); si ya existe, hay que acertar la
    # contraseña guardada (hasheada con sal, nunca en texto plano).
    # ==========================================================
    def mostrar_error(texto_control, mensaje):
        texto_control.value = mensaje
        page.update()

    # ----------------------------------------------------------
    # BOTONES QUE ESPERAN A LA BASE DE DATOS
    # ----------------------------------------------------------
    # Flet atiende a TODOS los participantes conectados con un solo
    # "mozo" (el event loop). Un botón común (def) que le pregunta algo a
    # Supabase deja al mozo parado esperando la respuesta, y mientras tanto
    # no atiende a nadie más: a los demás se les congela la pantalla y sus
    # toques se acumulan y llegan todos juntos después. Por eso esos botones
    # son async y la espera va con asyncio.to_thread: la consulta se hace
    # aparte y el mozo sigue atendiendo (arreglo del 11/11/2026).
    #
    # Un botón async tiene una contra: si llega un segundo toque mientras el
    # primero espera, Flet arranca otra copia en paralelo. de_a_uno lo evita:
    # mientras una copia está trabajando, los toques que llegan se ignoran.
    def de_a_uno(handler):
        trabajando = {"valor": False}

        async def envuelto(e=None):
            if trabajando["valor"]:
                return
            trabajando["valor"] = True
            try:
                await handler(e)
            finally:
                trabajando["valor"] = False

        return envuelto

    # Tareas que siguen trabajando después de dibujar una pantalla (traer el
    # resumen, el latido, la cuenta regresiva, el guardado final). Corren en
    # el mismo event loop, sin hilos aparte, así que pueden tocar la pantalla
    # sin pisarse. asyncio solo se acuerda de cada tarea "de reojo" y podría
    # descartarla a mitad de camino: por eso quedan anotadas acá hasta que
    # terminan. Si una falla, queda el aviso en el registro del servidor.
    tareas_en_curso = set()

    def lanzar_tarea(corrutina, *args):
        async def con_aviso_de_error():
            try:
                await corrutina(*args)
            except Exception as error:
                print(f"Error en una tarea de fondo ({corrutina.__name__}):", repr(error))

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # Llamada desde fuera del event loop (no debería pasar): se la
            # pasamos a Flet, que sabe meterla en el loop desde un hilo.
            page.run_task(con_aviso_de_error)
            return
        tarea = loop.create_task(con_aviso_de_error())
        tareas_en_curso.add(tarea)
        tarea.add_done_callback(tareas_en_curso.discard)

    # ----------------------------------------------------------
    # EL SÍ Y EL NO LLEGAN DESACTIVADOS DURANTE UN SEGUNDO
    # ----------------------------------------------------------
    # Complemento de toque_apurado (arreglo del 11/11/2026). toque_apurado
    # mide el segundo con el reloj del servidor: desde que dibuja la pregunta
    # hasta que le llega el toque. Con la conexión lenta, un toque repetido
    # puede tardar más de un segundo en llegar y contar igual como respuesta.
    # Por eso ahora el Sí y el No llegan al celular desactivados y el
    # servidor los activa un segundo después: el toque repetido se pierde en
    # el propio celular, tarde lo que tarde la conexión. Desactivados se ven
    # exactamente igual que activos (son los colores de siempre de Flet,
    # comparados en pantalla el 11/11/2026), así que la persona no nota
    # nada. toque_apurado queda como segunda red.
    #
    # Se llama ANTES de pantalla(), para que el primer dibujo ya llegue con
    # los botones desactivados.
    def esperar_antes_de_responder(boton_si, boton_no):
        def siempre(valor):
            return {ft.ControlState.DEFAULT: valor, ft.ControlState.DISABLED: valor}

        boton_si.disabled = True
        boton_no.disabled = True
        boton_si.style = ft.ButtonStyle(
            color=siempre(ft.Colors.PRIMARY),
            bgcolor=siempre(ft.Colors.SURFACE_CONTAINER_LOW),
            elevation={ft.ControlState.HOVERED: 3, ft.ControlState.DEFAULT: 1, ft.ControlState.DISABLED: 1},
        )
        boton_no.style = ft.ButtonStyle(
            color=siempre(ft.Colors.PRIMARY),
            side=siempre(ft.BorderSide(1, ft.Colors.OUTLINE)),
        )

        async def activar():
            await asyncio.sleep(ESPERA_ANTES_DE_RESPONDER)
            boton_si.disabled = False
            boton_no.disabled = False
            page.update()

        lanzar_tarea(activar)

    def buscar_usuario_por_email(email):
        try:
            resp = requests.get(
                SUPABASE_USUARIOS_URL,
                headers=HEADERS,
                params={"email": f"eq.{email}", "select": "*"},
                timeout=10,
            )
            if not resp.ok:
                print(f"Error Supabase GET usuarios [{resp.status_code}]: {resp.text}")
                return None, False
            resultados = resp.json()
            return (resultados[0], True) if resultados else (None, True)
        except Exception as e:
            print("Error de red (usuarios):", repr(e))
            return None, False

    def crear_usuario(email, password_hash, password_salt=None):
        try:
            resp = requests.post(
                SUPABASE_USUARIOS_URL,
                headers={**HEADERS, "Prefer": "return=representation"},
                json={"email": email, "password_hash": password_hash, "password_salt": password_salt},
                timeout=10,
            )
            if not resp.ok:
                print(f"Error Supabase POST usuarios [{resp.status_code}]: {resp.text}")
                return None
            creados = resp.json()
            return creados[0] if creados else None
        except Exception as e:
            print("Error de red (crear usuario):", repr(e))
            return None

    def buscar_o_crear_usuario_google(email):
        # Usado solo por el login con Google: no pide/valida contraseña.
        usuario, ok = buscar_usuario_por_email(email)
        if not ok:
            return None
        if usuario:
            return usuario
        return crear_usuario(email, None)

    def actualizar_password_supabase(usuario_id, password_hash, password_salt):
        try:
            resp = requests.patch(
                f"{SUPABASE_USUARIOS_URL}?id=eq.{usuario_id}",
                headers=HEADERS,
                json={"password_hash": password_hash, "password_salt": password_salt},
                timeout=10,
            )
            resp.raise_for_status()
            return True
        except Exception as e:
            print("Error de red (actualizar password):", e)
            return False

    # Accesos rápidos para la prueba piloto: se saltan la validación de mail
    # y entran directo en modo local, sin tocar Supabase para nada. Los tres
    # funcionan exactamente igual; cada uno tiene su propio mail interno solo
    # para no confundirlos. Sacar esto cuando termine el piloto.
    #
    # Tienen que ser los MISMOS en las tres apps del estudio, así cualquiera
    # del equipo prueba las tres condiciones con el mismo usuario.
    #
    # El usuario se escribe en el campo "Email" (da igual en mayúsculas o
    # minúsculas); la contraseña va exacta.
    PILOTOS = {
        # usuario: (contraseña, mail interno)
        "gaby": ("taekwondo", "gaby.piloto@test.local"),
        "leo": ("Leo12345", "leo.piloto@test.local"),
        "mara": ("Mara12345", "mara.piloto@test.local"),
    }

    def secciones_iniciales_hechas(email):
        # Devuelve (dio_consentimiento, hizo_preguntas_previas,
        # hizo_encuesta_inicial) en una sola consulta.
        #
        # Si la red falla, para las dos secciones de preguntas asumimos que ya
        # están hechas: es preferible dejar entrar a la encuesta que hacer
        # repetir una sección que la persona ya completó.
        #
        # Con el consentimiento el criterio es el OPUESTO a propósito: ante la
        # duda se vuelve a pedir. Dejar entrar a alguien sin que quede
        # registrado su consentimiento invalidaría su participación en el
        # estudio; volver a mostrarle la pantalla, en el peor caso, le hace
        # tildar una opción de nuevo.
        #
        # OJO: esto bloquea. Llamarla siempre desde un handler async con
        # asyncio.to_thread, nunca directo en un handler sincrónico.
        try:
            resp = requests.get(
                SUPABASE_URL,
                headers=HEADERS,
                params={
                    "usuario": f"eq.{email}",
                    "tipo_registro": "in.(consentimiento,preguntas_previas,encuesta_inicial)",
                    "select": "tipo_registro,item_detalle",
                },
                timeout=8,
            )
            if resp.ok:
                filas = resp.json()
                tipos = {r.get("tipo_registro") for r in filas}
                # OJO: no alcanza con que EXISTA una fila de consentimiento.
                # Quien contestó "no acepto" también deja una, y darla por
                # buena lo metería en el estudio sin haber aceptado. Solo
                # cuenta si el valor guardado es el de aceptación.
                acepto = any(
                    r.get("tipo_registro") == "consentimiento"
                    and (r.get("item_detalle") or "").strip().upper() == CONSENTIMIENTO_ACEPTA
                    for r in filas
                )
                return (
                    acepto,
                    "preguntas_previas" in tipos,
                    "encuesta_inicial" in tipos,
                )
            print(f"Error Supabase al verificar secciones iniciales [{resp.status_code}]: {resp.text}")
        except Exception as e:
            print("Error de red al verificar secciones iniciales:", repr(e))
        return (False, True, True)

    def entrar_con_usuario(usuario, local=False):
        estado["email"] = usuario["email"]
        estado["usuario_id"] = usuario["id"]
        estado["sesiones_historicas"] = usuario.get("sesiones_historicas") or 0
        estado["ultima_fecha_completado"] = usuario.get("ultima_fecha_completado")
        estado["fecha_primera_carga"] = usuario.get("fecha_primera_carga")
        estado["modo_local"] = local
        estado["tiene_password"] = usuario.get("password_hash") is not None
        estado["pregunta_seguridad"] = usuario.get("pregunta_seguridad") or ""
        estado["nombre"] = usuario.get("nombre") or ""
        estado["edad"] = usuario.get("edad")
        estado["genero"] = usuario.get("genero") or ""
        estado["educacion"] = usuario.get("educacion") or ""
        estado["ocupacion"] = usuario.get("ocupacion") or ""
        estado["ubicacion"] = usuario.get("ubicacion") or ""
        estado["vio_instrucciones"] = bool(usuario.get("vio_instrucciones"))
        # Al entrar arrancamos un historial nuevo: así "Atrás" desde el menú
        # principal no lleva de nuevo a la pantalla de login.
        historial.clear()
        # Acá NO va ninguna llamada de red. Flet ejecuta los handlers
        # sincrónicos (incluido el de login con Google) directamente sobre
        # el event loop de asyncio, sin hilo de por medio: un requests.get
        # bloqueante acá congela el loop, el WebSocket con el navegador deja
        # de atenderse y la pantalla se queda en blanco después de elegir la
        # cuenta de Google. Si hace falta consultar algo, va con handler
        # async + asyncio.to_thread (ver comenzar_encuesta).
        # Si ya terminó su participación, va directo al agradecimiento: no
        # tiene que pasar por el perfil ni por ningún otro formulario.
        fin = estado_participacion()
        if fin == "completo":
            ir_a(mostrar_participacion_completa)
        elif fin == "vencido":
            ir_a(mostrar_participacion_vencida)
        elif estado["nombre"]:
            ir_a(mostrar_dashboard)
        elif local:
            # Piloto sin perfil: se le pregunta si quiere hacer el alta
            # completa o ir derecho al menú. A un participante real NUNCA
            # se le ofrece esto: la condición `local` solo es verdadera
            # entrando con alguno de los usuarios piloto (ver PILOTOS).
            ir_a(mostrar_entrada_piloto)
        else:
            # Primera vez que entra este usuario: tiene que completar su
            # perfil antes de poder usar la encuesta.
            ir_a(mostrar_perfil)

    # Login con Google: se configura solo si están las 3 variables de
    # entorno (ver arriba). El resultado llega de forma asíncrona al
    # evento page.on_login, no al click del botón.
    google_provider = None
    if GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REDIRECT_URL:
        google_provider = GoogleOAuthProvider(
            client_id=GOOGLE_CLIENT_ID,
            client_secret=GOOGLE_CLIENT_SECRET,
            redirect_url=GOOGLE_REDIRECT_URL,
        )
        # Obligar a Google a mostrar SIEMPRE el selector de cuenta.
        #
        # Si no se le aclara nada, Google decide solo: cuando en el
        # navegador hay una sola cuenta conectada y ya dio permiso antes,
        # entra derecho sin preguntar. En una compu compartida (o en el
        # celular de otra persona) eso registra al participante con la
        # cuenta equivocada, y después no hay forma de darse cuenta
        # mirando los datos.
        #
        # GoogleOAuthProvider no expone este parámetro en su constructor,
        # pero la clase base sí lo soporta: authorization_params se vuelca
        # como query params en la URL de autorización (ver
        # flet/auth/authorization_service.py).
        google_provider.authorization_params = {"prompt": "select_account"}

    def _al_iniciar_sesion_google(e):
        if e.error:
            print("Error de login con Google:", e.error, e.error_description)
            return
        email_google = (page.auth.user.get("email") or "").strip().lower()
        if not email_google:
            return
        usuario = buscar_o_crear_usuario_google(email_google)
        if usuario:
            entrar_con_usuario(usuario, local=False)

    page.on_login = _al_iniciar_sesion_google

    # ==========================================================
    # PANTALLA 0: BIENVENIDA
    # ----------------------------------------------------------
    # Lo primero que ve quien abre el link: solo los logos y el botón
    # para arrancar. El login viene después y ya SIN logos, para no
    # repetirlos en dos pantallas seguidas.
    # ==========================================================
    def mostrar_bienvenida():
        pantalla(
            ft.Divider(height=20, color=ft.Colors.TRANSPARENT),
            *logos_institucionales(ancho=ancho_campo(360)),
            ft.Divider(height=30, color=ft.Colors.TRANSPARENT),
            ft.ElevatedButton(
                content=ft.Text(
                    TEXTO_BOTON_COMENZAR,
                    size=14,
                    weight=ft.FontWeight.BOLD,
                    text_align=ft.TextAlign.CENTER,
                ),
                on_click=lambda _: ir_a(mostrar_login),
                width=ancho_campo(),
                height=70,
            ),
            mostrar_volver=False,
        )

    def mostrar_login():
        async def iniciar_con_google(e):
            await page.login(google_provider)

        # async: busca o crea la cuenta en Supabase (ver de_a_uno). La
        # contraseña también se calcula aparte: son 600.000 vueltas de
        # cálculo y en el servidor tardan casi un segundo.
        @de_a_uno
        async def iniciar_sesion(e):
            valor = (input_email.value or "").strip()
            contrasena = input_contrasena.value or ""

            piloto = PILOTOS.get(valor.lower())
            es_piloto = piloto is not None and contrasena == piloto[0]

            if es_piloto:
                # Modo local: no toca Supabase para nada, usa datos en memoria.
                usuario_local = {
                    "email": piloto[1],
                    "id": "local-piloto",
                    "sesiones_historicas": estado.get("sesiones_historicas", 0),
                    "ultima_fecha_completado": estado.get("ultima_fecha_completado"),
                    "nombre": estado.get("nombre", ""),
                    "edad": estado.get("edad"),
                    "educacion": estado.get("educacion", ""),
                    "ocupacion": estado.get("ocupacion", ""),
                    "ubicacion": estado.get("ubicacion", ""),
                }
                entrar_con_usuario(usuario_local, local=True)
                return

            email = valor.lower()
            if "@" not in email or "." not in email.split("@")[-1]:
                marcar_error(input_email, "Ingresá un email válido")
                page.update()
                return
            marcar_error(input_email, None)

            if len(contrasena) < 6:
                marcar_error(input_contrasena, "La contraseña tiene que tener al menos 6 caracteres")
                page.update()
                return
            marcar_error(input_contrasena, None)

            texto_error.value = ""
            boton_ingresar.disabled = True
            boton_ingresar.text = "Ingresando..."
            page.update()

            usuario, ok = await asyncio.to_thread(buscar_usuario_por_email, email)

            if not ok:
                boton_ingresar.disabled = False
                boton_ingresar.text = "Ingresar"
                mostrar_error(texto_error, "No pudimos conectar. Revisá tu conexión e intentá de nuevo.")
                return

            if usuario is None:
                # Cuenta nueva: se registra con esta contraseña, con una
                # sal aleatoria propia (no derivada del email).
                salt_nueva = generar_salt()
                hash_nuevo = await asyncio.to_thread(hash_contrasena, contrasena, salt_nueva)
                usuario = await asyncio.to_thread(crear_usuario, email, hash_nuevo, salt_nueva)
                boton_ingresar.disabled = False
                boton_ingresar.text = "Ingresar"
                if usuario is None:
                    mostrar_error(texto_error, "No pudimos crear tu cuenta. Revisá tu conexión e intentá de nuevo.")
                    return
                entrar_con_usuario(usuario, local=False)
                return

            boton_ingresar.disabled = False
            boton_ingresar.text = "Ingresar"

            if usuario.get("password_hash") is None:
                mostrar_error(texto_error, "Esta cuenta fue creada con Google. Iniciá sesión con el botón de Google.")
                return

            salt_guardada = usuario.get("password_salt")
            if not salt_guardada:
                mostrar_error(texto_error, "Hubo un problema con tu cuenta. Contactanos para ayudarte a recuperarla.")
                return

            hash_ingresado = await asyncio.to_thread(hash_contrasena, contrasena, salt_guardada)
            if usuario.get("password_hash") != hash_ingresado:
                mostrar_error(texto_error, "Contraseña incorrecta.")
                return

            entrar_con_usuario(usuario, local=False)

        # Enter en el email: si la contraseña ya está escrita, es como tocar
        # "Ingresar"; si no, pasa derecho a la contraseña. focus() es una
        # corrutina en Flet 0.84, por eso este handler es async.
        async def enter_en_el_email(e):
            if input_contrasena.value:
                await iniciar_sesion(e)
            else:
                await input_contrasena.focus()

        # Enter en la contraseña es como tocar "Ingresar" (pedido de Gabriel,
        # 28/09/2026: ir con el mouse al botón cada vez era muy pesado). En el
        # celular hace lo mismo la tecla de "Ir" del teclado. No hay riesgo de
        # entrar dos veces: Flet atiende los Enter de a uno, y los que llegan
        # después de cambiar de pantalla los descarta, porque ese campo ya no
        # está en la página.
        input_email = ft.TextField(
            label="Email", width=ancho_campo(), keyboard_type=ft.KeyboardType.EMAIL, on_submit=enter_en_el_email
        )
        input_contrasena = ft.TextField(
            label="Contraseña", width=ancho_campo(), password=True, can_reveal_password=True, on_submit=iniciar_sesion
        )
        texto_error = ft.Text("", color=ft.Colors.RED)
        boton_ingresar = ft.ElevatedButton("Ingresar", on_click=iniciar_sesion, width=ancho_campo(), height=50)

        # Sin logos: ya los mostró la pantalla de bienvenida, que es la
        # anterior a esta.
        controles = [ft.Text("Bienvenido", size=30, weight=ft.FontWeight.BOLD)]

        if google_provider:
            controles.append(
                ft.ElevatedButton(
                    "Iniciar sesión con Google",
                    icon=ft.Icons.LOGIN,
                    on_click=iniciar_con_google,
                    width=ancho_campo(),
                    height=50,
                )
            )
            controles.append(ft.Text("— o —", color=ft.Colors.GREY_500))

        controles.extend([
            input_email,
            input_contrasena,
            texto_error,
            boton_ingresar,
            ft.TextButton("¿Olvidaste tu contraseña?", on_click=lambda _: ir_a(mostrar_recuperar_paso1)),
            boton_contacto(),
        ])

        pantalla(*controles)

    # ==========================================================
    # RECUPERAR CONTRASEÑA
    # ----------------------------------------------------------
    # Sin envío de mails (la app no tiene ese servicio configurado): se
    # verifica identidad con una pregunta de seguridad que la persona
    # eligió y respondió en "Mi perfil" (guardada con el mismo esquema de
    # hash+sal que la contraseña, nunca en texto plano). Si la cuenta es
    # de Google, o todavía no configuró una pregunta, se le avisa en vez
    # de dejarla en un callejón sin salida.
    # ==========================================================
    def mostrar_recuperar_paso1():
        input_email = ft.TextField(label="Tu email", width=ancho_campo(), keyboard_type=ft.KeyboardType.EMAIL)
        texto_error = ft.Text("", color=ft.Colors.RED)
        boton_continuar = ft.ElevatedButton("Continuar", width=ancho_campo(), height=50)

        # async: busca la cuenta en Supabase (ver de_a_uno).
        @de_a_uno
        async def continuar(e):
            email = (input_email.value or "").strip().lower()
            if "@" not in email or "." not in email.split("@")[-1]:
                mostrar_error(texto_error, "Ingresá un email válido.")
                return

            boton_continuar.disabled = True
            boton_continuar.text = "Buscando..."
            page.update()

            usuario, ok = await asyncio.to_thread(buscar_usuario_por_email, email)

            boton_continuar.disabled = False
            boton_continuar.text = "Continuar"

            if not ok:
                mostrar_error(texto_error, "No pudimos conectar. Revisá tu conexión e intentá de nuevo.")
                return
            if usuario is None:
                mostrar_error(texto_error, "No encontramos una cuenta con ese email.")
                return
            if usuario.get("password_hash") is None:
                mostrar_error(texto_error, "Esta cuenta fue creada con Google. Iniciá sesión con el botón de Google.")
                return
            if not usuario.get("pregunta_seguridad") or not usuario.get("respuesta_seguridad_hash"):
                mostrar_error(texto_error, "Esta cuenta todavía no tiene una pregunta de seguridad configurada. Contactanos para ayudarte a recuperarla.")
                return

            ir_a(lambda: mostrar_recuperar_paso2(usuario))

        boton_continuar.on_click = continuar

        pantalla(
            ft.Icon(ft.Icons.LOCK_RESET, size=44, color=ft.Colors.BLUE_400),
            ft.Text("Recuperar tu cuenta", size=22, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
            ft.Text(
                "Ingresá el email con el que te registraste.",
                color=ft.Colors.GREY_700,
                text_align=ft.TextAlign.CENTER,
            ),
            input_email,
            texto_error,
            boton_continuar,
            ft.TextButton("Volver a iniciar sesión", on_click=lambda _: ir_a(mostrar_login)),
            mostrar_volver=False,
        )

    def mostrar_recuperar_paso2(usuario):
        input_respuesta = ft.TextField(label="Tu respuesta", width=ancho_campo())
        texto_error = ft.Text("", color=ft.Colors.RED)

        # async: la respuesta se calcula aparte, igual que la contraseña (ver
        # iniciar_sesion y de_a_uno).
        @de_a_uno
        async def continuar(e):
            respuesta = (input_respuesta.value or "").strip()
            if not respuesta:
                mostrar_error(texto_error, "Escribí tu respuesta para poder seguir.")
                return
            respuesta_normalizada = _normalizar_texto(respuesta)
            hash_ingresado = await asyncio.to_thread(
                hash_contrasena, respuesta_normalizada, usuario["respuesta_seguridad_salt"]
            )
            if hash_ingresado != usuario["respuesta_seguridad_hash"]:
                mostrar_error(texto_error, "Esa no es la respuesta que tenemos guardada. Probá de nuevo.")
                return
            ir_a(lambda: mostrar_recuperar_paso3(usuario))

        pantalla(
            ft.Icon(ft.Icons.LOCK_RESET, size=44, color=ft.Colors.BLUE_400),
            ft.Text("Tu pregunta de seguridad", size=22, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
            ft.Text(usuario["pregunta_seguridad"], color=ft.Colors.GREY_700, text_align=ft.TextAlign.CENTER),
            input_respuesta,
            texto_error,
            ft.ElevatedButton("Continuar", on_click=continuar, width=ancho_campo(), height=50),
            ft.TextButton("Volver a iniciar sesión", on_click=lambda _: ir_a(mostrar_login)),
            mostrar_volver=False,
        )

    def mostrar_recuperar_paso3(usuario):
        input_nueva = ft.TextField(label="Nueva contraseña", width=ancho_campo(), password=True, can_reveal_password=True)
        texto_error = ft.Text("", color=ft.Colors.RED)
        boton_guardar = ft.ElevatedButton("Guardar nueva contraseña", width=ancho_campo(), height=50)

        # async: calcula la contraseña y la guarda en Supabase (ver de_a_uno).
        @de_a_uno
        async def guardar(e):
            nueva = input_nueva.value or ""
            if len(nueva) < 6:
                mostrar_error(texto_error, "La contraseña tiene que tener al menos 6 caracteres.")
                return

            boton_guardar.disabled = True
            boton_guardar.text = "Guardando..."
            page.update()

            salt_nueva = generar_salt()
            hash_nuevo = await asyncio.to_thread(hash_contrasena, nueva, salt_nueva)
            ok = await asyncio.to_thread(actualizar_password_supabase, usuario["id"], hash_nuevo, salt_nueva)

            boton_guardar.disabled = False
            boton_guardar.text = "Guardar nueva contraseña"

            if not ok:
                mostrar_error(texto_error, "No pudimos guardar la contraseña nueva. Revisá tu conexión e intentá de nuevo.")
                return

            ir_a(mostrar_recuperar_listo)

        boton_guardar.on_click = guardar

        pantalla(
            ft.Icon(ft.Icons.LOCK_RESET, size=44, color=ft.Colors.BLUE_400),
            ft.Text("Elegí tu nueva contraseña", size=22, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
            input_nueva,
            texto_error,
            boton_guardar,
            mostrar_volver=False,
        )

    def mostrar_recuperar_listo():
        pantalla(
            ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=44, color=ft.Colors.GREEN),
            ft.Text("Listo, ya podés ingresar", size=22, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
            ft.Text(
                "Tu contraseña se actualizó. Iniciá sesión con la nueva.",
                color=ft.Colors.GREY_700,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.ElevatedButton("Ir a iniciar sesión", on_click=lambda _: ir_a(mostrar_login), width=ancho_campo(), height=50),
            mostrar_volver=False,
        )

    # ==========================================================
    # PANTALLA 2: INICIO / DASHBOARD
    # ----------------------------------------------------------
    # La encuesta de hoy queda inhabilitada una vez completada, y
    # recién vuelve a habilitarse a la medianoche. Mientras tanto se
    # muestra un tilde verde y una cuenta regresiva en vivo.
    # ==========================================================
    def esta_habilitado_hoy():
        if estado["modo_local"]:
            # Acceso piloto: siempre habilitada, para poder probar el flujo
            # completo las veces que haga falta sin esperar al día siguiente.
            return True
        return estado["ultima_fecha_completado"] != ahora_argentina().date().isoformat()

    def estado_participacion():
        # Devuelve None si la persona todavía puede participar, o el motivo
        # por el que ya no: "completo" (llegó a las MAX_CARGAS) o "vencido"
        # (pasaron los DIAS_PARTICIPACION desde su primera carga).
        #
        # El acceso piloto SÍ pasa por este corte, para poder probarlo. Como
        # sus contadores viven solo en memoria, alcanza con cerrar sesión y
        # volver a entrar para empezar de cero.
        if estado["sesiones_historicas"] >= MAX_CARGAS:
            return "completo"

        primera = estado.get("fecha_primera_carga")
        if primera:
            try:
                dia_inicio = datetime.strptime(str(primera)[:10], "%Y-%m-%d").date()
            except ValueError:
                # Fecha con formato inesperado: no cortamos el acceso por eso.
                return None
            # El día de la primera carga cuenta como día 1, así que quedan
            # disponibles DIAS_PARTICIPACION días en total.
            if (ahora_argentina().date() - dia_inicio).days >= DIAS_PARTICIPACION:
                return "vencido"

        return None

    def mostrar_participacion_completa():
        pantalla(
            ft.Icon(ft.Icons.CHECK_CIRCLE, size=56, color=ft.Colors.GREEN),
            ft.Text("¡Completaste el estudio!", size=24, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
            ft.Text(
                f"Ya registraste las {MAX_CARGAS} cargas. Muchas gracias por haber participado: "
                "la constancia día a día es justamente lo que hace posible este tipo de investigación.",
                text_align=ft.TextAlign.CENTER, color=ft.Colors.GREY_700,
            ),
            ft.Text(
                "Con esto tu participación queda terminada. No hace falta que vuelvas a entrar.",
                text_align=ft.TextAlign.CENTER, color=ft.Colors.GREY_700,
            ),
            ft.Divider(height=10, color=ft.Colors.TRANSPARENT),
            ft.TextButton("Cerrar sesión", on_click=cerrar_sesion),
            mostrar_volver=False,
        )

    def mostrar_participacion_vencida():
        pantalla(
            ft.Icon(ft.Icons.EVENT_AVAILABLE, size=56, color=ft.Colors.BLUE_GREY),
            ft.Text("Gracias por haber participado", size=24, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
            ft.Text(
                f"El período de participación de {DIAS_PARTICIPACION} días ya terminó, "
                "así que la encuesta no está más disponible.",
                text_align=ft.TextAlign.CENTER, color=ft.Colors.GREY_700,
            ),
            ft.Text(
                "Los registros que llegaste a cargar quedaron guardados y son un aporte "
                "para la investigación. ¡Gracias por el tiempo que le dedicaste!",
                text_align=ft.TextAlign.CENTER, color=ft.Colors.GREY_700,
            ),
            ft.Divider(height=10, color=ft.Colors.TRANSPARENT),
            ft.TextButton("Cerrar sesión", on_click=cerrar_sesion),
            mostrar_volver=False,
        )

    def debe_mostrar_instrucciones():
        # El video se muestra TODOS los días, antes de cada registro: sirve de
        # recordatorio de cómo completarlo. Quien ya lo vio no queda atrapado,
        # porque el botón para continuar está a la vista desde el primer
        # momento, sin esperar a que el video termine.
        #
        # Se sigue guardando `vio_instrucciones` en la base (ver
        # marcar_instrucciones_vistas): permite saber quién llegó a esta
        # pantalla alguna vez, que es un dato del estudio y no solo de la
        # interfaz.
        return True

    def entrar_a_la_encuesta():
        """Arranca el registro del día: primero el video, si corresponde.

        Está separado en una función porque se entra a la encuesta desde
        varios lados (el botón del menú, y el final de cada sección que se
        hace una sola vez), y todos tienen que hacer exactamente lo mismo.
        """
        aplicar_progreso_guardado()
        # Arranca el cronómetro del registro del día (video incluido).
        arrancar_cronometro()
        # Arrancamos un historial nuevo para la encuesta: si no, al reanudar
        # directo en medio de una comida o en la parte de snacks, "Atrás"
        # quedaba con el menú principal debajo en la pila y te mandaba ahí de
        # un salto en vez de quedarse dentro de la encuesta.
        historial.clear()
        if debe_mostrar_instrucciones():
            ir_a(mostrar_instrucciones)
        else:
            ir_a_pregunta_o_items()

    def marcar_instrucciones_vistas():
        # Si ya estaba marcado, no se vuelve a escribir: esta pantalla ahora
        # aparece todos los días, y sería un pedido a la base al pedo (y
        # bloqueante) cada vez que alguien arranca su registro.
        if estado["vio_instrucciones"]:
            return

        estado["vio_instrucciones"] = True
        if not estado["modo_local"]:
            try:
                requests.patch(
                    f"{SUPABASE_USUARIOS_URL}?id=eq.{estado['usuario_id']}",
                    headers=HEADERS,
                    json={"vio_instrucciones": True},
                    timeout=10,
                )
            except Exception as e:
                print("Error de red (marcar instrucciones vistas):", e)

    # ----------------------------------------------------------
    # Reanudar encuesta sin terminar: cada respuesta se manda a Supabase
    # apenas se confirma (ver enviar_o_actualizar_registro), así que si la
    # persona cierra la app a mitad de la encuesta, la próxima vez que
    # entra retomamos desde la comida donde se quedó en vez de empezar el
    # día de nuevo. Ojo: si ya había empezado a cargar items para una
    # comida pero se fue antes de guardar el tamaño de al menos uno, esos
    # items sueltos no quedan guardados y hay que volver a escribirlos
    # (solo se recuerda la comida y la hora, no la lista de items a medias).
    # Esto solo cubre las 4 comidas principales: si se fue a mitad de un
    # bloque de snacks, al volver se retoma desde la siguiente comida
    # principal pendiente (o desde el bloque final de snacks si ya
    # respondió las 4). No se pierde nada grave: la pregunta final de
    # "¿comiste algo más en algún otro momento?" cubre cualquier snack
    # que haya quedado sin cargar.
    # ----------------------------------------------------------
    def obtener_registros_de_hoy():
        inicio = datetime.combine(ahora_argentina().date(), datetime.min.time()).strftime("%Y-%m-%dT%H:%M:%S")
        fin = datetime.combine(ahora_argentina().date() + timedelta(days=1), datetime.min.time()).strftime("%Y-%m-%dT%H:%M:%S")
        try:
            resp = requests.get(
                SUPABASE_URL,
                headers=HEADERS,
                params={"usuario": f"eq.{estado['email']}", "fecha": [f"gte.{inicio}", f"lt.{fin}"], "select": "*"},
                timeout=10,
            )
            if not resp.ok:
                print(f"Error Supabase GET progreso [{resp.status_code}]: {resp.text}")
                return None
            return resp.json()
        except Exception as e:
            print("Error de red (progreso):", repr(e))
            return None

    def aplicar_progreso_guardado():
        estado["indice_comida"] = 0
        estado["hora_ingresada"] = ""
        estado["items_temporales"] = []
        estado["indice_item_actual"] = 0
        estado["_contexto_snack"] = None
        estado["_snacks_en_bloque"] = 0
        estado["comidas"] = {i: {"tuvo": None, "hora": None, "items": []} for i in range(len(COMIDAS_DEL_DIA))}
        estado["snacks_pendientes"] = {k: [] for k in ETIQUETAS_SNACK}

    def ir_a_pregunta_o_items():
        if estado["indice_comida"] >= len(COMIDAS_DEL_DIA):
            ir_a(mostrar_pregunta_snack)
        else:
            ir_a(mostrar_pregunta_hora)

    def enviar_o_actualizar_registro(registro, id_previo):
        # Guarda cada respuesta apenas se confirma (no al final de la
        # encuesta), para que se pueda reanudar si la persona se va a
        # mitad de camino. Si ya se había mandado esta misma respuesta
        # antes (ej. volvió atrás y la cambió), la actualiza en vez de
        # crear una fila duplicada.
        # Devuelve (exito, id): si exito es False, quien llama NO debe avanzar
        # de pantalla (para no perder en silencio la respuesta si hubo un
        # corte de conexión momentáneo).
        if estado["modo_local"]:
            return True, None
        try:
            if id_previo is not None:
                resp = requests.patch(
                    f"{SUPABASE_URL}?id=eq.{id_previo}",
                    headers=HEADERS,
                    json=registro,
                    timeout=10,
                )
                if not resp.ok:
                    print(f"Error Supabase PATCH encuesta_comidas [{resp.status_code}]: {resp.text}")
                    return False, id_previo
                return True, id_previo
            resp = requests.post(
                SUPABASE_URL,
                headers={**HEADERS, "Prefer": "return=representation"},
                json=registro,
                timeout=10,
            )
            if not resp.ok:
                print(f"Error Supabase POST encuesta_comidas [{resp.status_code}]: {resp.text}")
                return False, None
            creados = resp.json()
            return True, (creados[0]["id"] if creados else None)
        except Exception as e:
            print("Error de red (guardar respuesta):", repr(e))
            return False, id_previo

    def tiempo_restante_texto():
        ahora = ahora_argentina()
        medianoche = datetime.combine(ahora.date() + timedelta(days=1), datetime.min.time(), tzinfo=ZONA_ARGENTINA)
        segundos = max(0, int((medianoche - ahora).total_seconds()))
        horas, resto = divmod(segundos, 3600)
        minutos, segundos = divmod(resto, 60)
        return f"{horas:02d}:{minutos:02d}:{segundos:02d}"

    # Tarea del event loop, no un hilo aparte (ver _iniciar_latido).
    def iniciar_countdown(texto_control, token):
        async def contar():
            while estado.get("_dashboard_token") is token:
                await asyncio.sleep(1)
                if estado.get("_dashboard_token") is not token:
                    return
                if not esta_habilitado_hoy():
                    texto_control.value = tiempo_restante_texto()
                    try:
                        page.update()
                    except Exception:
                        return
                else:
                    # Cruzamos la medianoche: se volvió a habilitar, refrescamos el dashboard.
                    ir_a(mostrar_dashboard)
                    return

        lanzar_tarea(contar)

    def cerrar_sesion(e):
        estado["email"] = ""
        estado["usuario_id"] = None
        estado["modo_local"] = False
        estado["sesiones_historicas"] = 0
        estado["ultima_fecha_completado"] = None
        estado["fecha_primera_carga"] = None
        estado["tiene_password"] = True
        estado["pregunta_seguridad"] = ""
        estado["nombre"] = ""
        estado["edad"] = None
        estado["genero"] = ""
        estado["educacion"] = ""
        estado["ocupacion"] = ""
        estado["ubicacion"] = ""
        page.logout()
        historial.clear()
        ir_a(mostrar_login)

    # ==========================================================
    # PANTALLA: CONSENTIMIENTO INFORMADO
    # ----------------------------------------------------------
    # Es lo PRIMERO que ve la persona después de tocar el botón de
    # comenzar, y aparece una única vez. La respuesta se guarda en
    # encuesta_comidas con tipo_registro="consentimiento", igual que
    # el resto de las secciones que se hacen una sola vez, así que no
    # hizo falta agregar ninguna columna nueva en Supabase.
    #
    # Se guarda tanto el "acepto" como el "no acepto": para un estudio
    # importa poder mostrar quién decidió qué y cuándo.
    #
    # No hay botón de volver: la persona tiene que elegir una opción.
    # ==========================================================
    def mostrar_consentimiento():
        eleccion = {"valor": None}
        enviando = {"valor": False}

        def al_elegir(e):
            # El botón arranca deshabilitado, así que no hace falta ningún
            # cartel de "elegí una opción": no se puede seguir sin elegir.
            eleccion["valor"] = e.control.value
            boton_continuar.disabled = False
            page.update()

        opciones = ft.RadioGroup(
            content=ft.Column(
                [
                    ft.Radio(value=CONSENTIMIENTO_ACEPTA, label="Acepto participar"),
                    ft.Radio(value=CONSENTIMIENTO_RECHAZA, label="No acepto participar"),
                ],
                spacing=4,
            ),
            on_change=al_elegir,
        )

        async def confirmar(e):
            if enviando["valor"] or not eleccion["valor"]:
                return

            enviando["valor"] = True
            boton_continuar.disabled = True
            page.update()

            registro = {
                "usuario": estado["email"],
                "fecha": ahora_argentina().strftime("%Y-%m-%dT%H:%M:%S"),
                "tipo_registro": "consentimiento",
                "momento_dia": "consentimiento",
                "item_nombre": "consentimiento_informado",
                "item_detalle": eleccion["valor"],
            }
            exito, _ = await asyncio.to_thread(enviar_o_actualizar_registro, registro, None)

            enviando["valor"] = False
            boton_continuar.disabled = False

            # Si no se pudo guardar, NO se avanza: quedaría alguien haciendo
            # la encuesta sin constancia de haber aceptado.
            if not exito:
                page.update()
                mostrar_error_guardado()
                return

            if eleccion["valor"] == CONSENTIMIENTO_RECHAZA:
                historial.clear()
                ir_a(mostrar_consentimiento_rechazado)
                return

            # Aceptó: sigue derecho, sin pasar por el menú. Si le faltan las
            # otras secciones que se hacen una sola vez, van primero y esas
            # encadenan solas hasta la encuesta; si ya las tenía hechas,
            # entra directo al video y al registro del día.
            historial.clear()
            if not estado["preguntas_previas_completas"]:
                ir_a(mostrar_preguntas_previas)
            elif not estado["encuesta_inicial_completa"]:
                ir_a(mostrar_encuesta_inicial)
            else:
                entrar_a_la_encuesta()

        boton_continuar = ft.ElevatedButton(
            "Continuar",
            on_click=confirmar,
            disabled=True,
            width=ancho_campo(),
            height=50,
        )

        # Ancho tope para el texto y las opciones. Sin esto, en una pantalla
        # de computadora los párrafos se estiran de borde a borde de la
        # tarjeta y quedan renglones larguísimos, incómodos de leer. Con el
        # tope, el bloque queda como una columna centrada (la pantalla ya
        # centra a sus hijos). Es el mismo ancho que usa la encuesta inicial.
        ANCHO_TEXTO = ancho_campo(560)

        parrafos = [
            ft.Text(p, size=14, text_align=ft.TextAlign.JUSTIFY)
            for p in CONSENTIMIENTO_PARRAFOS
        ]

        pantalla(
            ft.Text(
                "Consentimiento informado",
                size=20,
                weight=ft.FontWeight.BOLD,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Container(
                content=ft.Column(parrafos, spacing=12),
                width=ANCHO_TEXTO,
                padding=16,
                bgcolor=ft.Colors.BLUE_50,
                border_radius=10,
            ),
            ft.Divider(height=5, color=ft.Colors.TRANSPARENT),
            # Las dos opciones van centradas como bloque, pero alineadas
            # entre sí a la izquierda: si se centrara cada una por separado,
            # los círculos quedarían desalineados uno respecto del otro.
            ft.Container(
                content=opciones,
                width=ANCHO_TEXTO,
                alignment=ft.Alignment.CENTER,
            ),
            boton_continuar,
            mostrar_volver=False,
        )

    def mostrar_consentimiento_rechazado():
        # No se bloquea la cuenta a propósito: si la persona cambia de
        # opinión, entra de nuevo, toca comenzar y vuelve a ver la pantalla
        # de consentimiento.
        pantalla(
            ft.Text(
                "Gracias por tu tiempo",
                size=20,
                weight=ft.FontWeight.BOLD,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                "Indicaste que no querés participar del estudio, así que no vas "
                "a completar ningún registro ni recibir recordatorios.",
                size=14,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                "Si cambiás de opinión, podés volver al menú y tocar el botón "
                "de comenzar otra vez.",
                size=13,
                color=ft.Colors.GREY_700,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Divider(height=10, color=ft.Colors.TRANSPARENT),
            ft.ElevatedButton(
                "Volver al menú",
                on_click=lambda _: ir_a(mostrar_dashboard),
                width=ancho_campo(),
                height=50,
            ),
            mostrar_volver=False,
        )

    # ==========================================================
    # PANTALLA: PREGUNTAS PREVIAS (antes de la checklist)
    # ----------------------------------------------------------
    # Aparece una única vez, justo antes de la checklist.
    # Pregunta cuántas investigaciones previas tuvo la persona
    # y por qué quiere participar en este estudio.
    # ==========================================================
    def mostrar_preguntas_previas():
        OPCION_MAS_DE_10 = "Más de 10"
        opciones_investigaciones = [str(i) for i in range(11)] + [OPCION_MAS_DE_10]

        dropdown_investigaciones = ft.Dropdown(
            label="Elegí una opción",
            options=[ft.dropdown.Option(op) for op in opciones_investigaciones],
            width=ancho_campo(),
        )
        input_cantidad_exacta = ft.TextField(
            label="¿Cuántas exactamente?",
            hint_text="Escribí el número",
            width=ancho_campo(),
            visible=False,
            keyboard_type=ft.KeyboardType.NUMBER,
        )

        def on_dropdown_change(e):
            input_cantidad_exacta.visible = dropdown_investigaciones.value == OPCION_MAS_DE_10
            marcar_error(input_cantidad_exacta, None)
            error_investigaciones.value = ""
            page.update()

        dropdown_investigaciones.on_change = on_dropdown_change

        input_motivacion = ft.TextField(
            label="¿Por qué te gustaría participar en este estudio?",
            hint_text="Contanos brevemente",
            width=ancho_campo(),
            multiline=True,
            min_lines=2,
            max_lines=4,
        )
        error_investigaciones = ft.Text("", color=ft.Colors.RED_700, size=12)
        error_motivacion = ft.Text("", color=ft.Colors.RED_700, size=12)
        enviando = {"valor": False}

        # async: guarda las respuestas en Supabase (ver de_a_uno).
        async def guardar(e):
            if enviando["valor"]:
                return
            ok = True
            error_investigaciones.value = ""
            error_motivacion.value = ""
            marcar_error(input_cantidad_exacta, None)

            if not dropdown_investigaciones.value:
                error_investigaciones.value = "Elegí una opción"
                ok = False
            elif dropdown_investigaciones.value == OPCION_MAS_DE_10:
                if not (input_cantidad_exacta.value or "").strip():
                    marcar_error(input_cantidad_exacta, "Escribí la cantidad")
                    ok = False

            if not (input_motivacion.value or "").strip():
                error_motivacion.value = "Contanos brevemente por qué"
                ok = False

            if not ok:
                page.update()
                return

            enviando["valor"] = True
            boton_continuar.disabled = True
            page.update()

            valor_investigaciones = dropdown_investigaciones.value
            if valor_investigaciones == OPCION_MAS_DE_10:
                valor_investigaciones = f"Más de 10: {input_cantidad_exacta.value.strip()}"

            fecha_str = ahora_argentina().strftime("%Y-%m-%dT%H:%M:%S")
            error = False
            for nombre_item, detalle_item in [
                ("investigaciones_previas", valor_investigaciones),
                ("motivacion_participacion", (input_motivacion.value or "").strip()),
            ]:
                registro = {
                    "usuario": estado["email"],
                    "fecha": fecha_str,
                    "tipo_registro": "preguntas_previas",
                    "momento_dia": "preguntas_previas",
                    "item_nombre": nombre_item,
                    "item_detalle": detalle_item,
                }
                exito, _ = await asyncio.to_thread(enviar_o_actualizar_registro, registro, None)
                if not exito:
                    error = True
                    break

            if error:
                enviando["valor"] = False
                boton_continuar.disabled = False
                page.update()
                mostrar_error_guardado()
                return

            estado["preguntas_previas_completas"] = True
            historial.clear()
            ir_a(mostrar_encuesta_inicial)

        boton_continuar = ft.ElevatedButton("Continuar", on_click=guardar, width=ancho_campo(), height=50)

        pantalla(
            ft.Text("¿En cuántas investigaciones participaste en los últimos 12 meses?", size=16, weight=ft.FontWeight.BOLD),
            dropdown_investigaciones,
            input_cantidad_exacta,
            error_investigaciones,
            ft.Divider(color=ft.Colors.TRANSPARENT),
            ft.Text("¿Por qué te gustaría participar en este estudio?", size=16, weight=ft.FontWeight.BOLD),
            input_motivacion,
            error_motivacion,
            ft.Divider(color=ft.Colors.TRANSPARENT),
            boton_continuar,
            mostrar_volver=False,
        )

    # ==========================================================
    # PANTALLA: ENCUESTA INICIAL (CHECKLIST DE AFIRMACIONES)
    # ----------------------------------------------------------
    # Aparece una única vez, después del perfil y antes del menú
    # principal. Las respuestas se guardan en encuesta_comidas con
    # tipo_registro="encuesta_inicial" para poder detectar si ya
    # se completó en sesiones futuras.
    # ==========================================================
    def mostrar_encuesta_inicial():
        respuestas = {}  # idx -> "VERDADERO" | "FALSO"
        chips_por_fila = {}  # idx -> {"VERDADERO": Container, "FALSO": Container}
        fila_containers = {}  # idx -> Container (para resaltar errores)

        ANCHO_COL = 78
        # Ancho fijo de la tabla: sin esto, en una pantalla ancha la fila se
        # estira a lo largo de toda la tarjeta y las casillas quedan lejísimos
        # del enunciado, que es justo lo que se quiere evitar.
        ANCHO_TABLA = ancho_campo(560)

        # Filas alternadas en dos tonos, para poder seguir el renglón sin
        # perderse al pasar del enunciado a las casillas.
        def color_de_fila(i):
            return ft.Colors.GREY_100 if i % 2 else ft.Colors.WHITE

        def actualizar_chips_fila(idx):
            seleccionado = respuestas.get(idx)
            for opcion, chip in chips_por_fila[idx].items():
                activo = opcion == seleccionado
                chip.content = ft.Icon(
                    ft.Icons.CHECK_BOX if activo else ft.Icons.CHECK_BOX_OUTLINE_BLANK,
                    color=ft.Colors.BLUE_700 if activo else ft.Colors.GREY_400,
                    size=22,
                )
            if seleccionado:
                # Vuelve a su color alternado, no a "sin color": si no, la fila
                # que se acaba de responder rompería el rayado.
                fila_containers[idx].bgcolor = color_de_fila(idx)
            page.update()

        def on_chip(e, idx, opcion):
            respuestas[idx] = opcion
            actualizar_chips_fila(idx)

        enviando = {"valor": False}
        texto_faltan = ft.Text("", color=ft.Colors.RED_700, size=13, text_align=ft.TextAlign.CENTER)

        # Cabecera: queda FUERA de la lista que scrollea, así el par
        # VERDADERO / FALSO sigue a la vista mientras se baja por la encuesta.
        cabecera = ft.Container(
            content=ft.Row(
                [
                    ft.Container(expand=True),
                    ft.Text("VERDADERO", size=11, weight=ft.FontWeight.BOLD,
                            width=ANCHO_COL, text_align=ft.TextAlign.CENTER, color=ft.Colors.BLUE_900),
                    ft.Text("FALSO", size=11, weight=ft.FontWeight.BOLD,
                            width=ANCHO_COL, text_align=ft.TextAlign.CENTER, color=ft.Colors.BLUE_900),
                ],
                spacing=8,
            ),
            width=ANCHO_TABLA,
            padding=ft.padding.symmetric(vertical=8, horizontal=6),
            bgcolor=ft.Colors.BLUE_50,
            border_radius=6,
        )

        filas = []
        for i, afirmacion in enumerate(AFIRMACIONES_INICIALES):
            chips_fila = {}
            chips_controles = []
            for opcion in ("VERDADERO", "FALSO"):
                activo = respuestas.get(i) == opcion
                chip = ft.Container(
                    content=ft.Icon(
                        ft.Icons.CHECK_BOX if activo else ft.Icons.CHECK_BOX_OUTLINE_BLANK,
                        color=ft.Colors.BLUE_700 if activo else ft.Colors.GREY_400,
                        size=22,
                    ),
                    width=ANCHO_COL,
                    alignment=ft.Alignment.CENTER,
                    on_click=lambda e, idx=i, op=opcion: on_chip(e, idx, op),
                )
                chips_fila[opcion] = chip
                chips_controles.append(chip)
            chips_por_fila[i] = chips_fila

            fila_container = ft.Container(
                content=ft.Row(
                    [ft.Text(afirmacion, size=13, expand=True), *chips_controles],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=8,
                ),
                width=ANCHO_TABLA,
                padding=ft.padding.symmetric(vertical=9, horizontal=6),
                border_radius=6,
                bgcolor=color_de_fila(i),
            )
            fila_containers[i] = fila_container
            filas.append(fila_container)

        # Alto de la zona que scrollea: lo que queda de pantalla después del
        # título, la cabecera y el botón. El mínimo evita que quede una
        # ventanita inusable en pantallas muy bajas.
        alto_lista = max(240, int((page.height or 800) - 320))
        lista_afirmaciones = ft.Column(
            filas,
            spacing=2,
            scroll=ft.ScrollMode.AUTO,
            height=alto_lista,
            width=ANCHO_TABLA,
        )

        # async: guarda las respuestas en Supabase (ver de_a_uno).
        async def guardar_encuesta_inicial(e):
            if enviando["valor"]:
                return
            falta = [i for i in range(len(AFIRMACIONES_INICIALES)) if i not in respuestas]
            if falta:
                for i in falta:
                    fila_containers[i].bgcolor = ft.Colors.RED_100
                # El aviso va acá abajo, fuera de la zona que scrollea: las
                # filas que faltan pueden haber quedado fuera de la vista y el
                # rojo solo pasaría desapercibido.
                texto_faltan.value = (
                    "Te falta responder 1 afirmación (marcada en rojo)."
                    if len(falta) == 1
                    else f"Te faltan responder {len(falta)} afirmaciones (marcadas en rojo)."
                )
                page.update()
                return
            texto_faltan.value = ""

            enviando["valor"] = True
            boton_continuar.disabled = True
            page.update()

            fecha_str = ahora_argentina().strftime("%Y-%m-%dT%H:%M:%S")
            error = False
            for i, afirmacion in enumerate(AFIRMACIONES_INICIALES):
                registro = {
                    "usuario": estado["email"],
                    "fecha": fecha_str,
                    "tipo_registro": "encuesta_inicial",
                    "momento_dia": "encuesta_inicial",
                    "item_nombre": f"afirmacion_{i + 1:02d}",
                    "item_detalle": respuestas[i],
                }
                exito, _ = await asyncio.to_thread(enviar_o_actualizar_registro, registro, None)
                if not exito:
                    error = True
                    break

            if error:
                enviando["valor"] = False
                boton_continuar.disabled = False
                page.update()
                mostrar_error_guardado()
                return

            estado["encuesta_inicial_completa"] = True
            # Última sección de una sola vez: de acá se sigue derecho al
            # video y al registro del día, sin rebotar por el menú.
            entrar_a_la_encuesta()

        boton_continuar = ft.ElevatedButton("Continuar", on_click=guardar_encuesta_inicial, width=ancho_campo(), height=50)

        titulo = ft.Text(
            "Leé atentamente cada afirmación e indicá si es VERDADERA o FALSA",
            size=17, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER,
        )
        subtitulo = ft.Text(
            "Esta sección se completa una sola vez.",
            size=13, color=ft.Colors.GREY_600, text_align=ft.TextAlign.CENTER,
        )

        pantalla(
            titulo,
            subtitulo,
            cabecera,
            lista_afirmaciones,
            texto_faltan,
            boton_continuar,
            mostrar_volver=False,
        )

    # ==========================================================
    # PANTALLA: ENCUESTA DE CIERRE
    # ----------------------------------------------------------
    # Aparece una única vez, al terminar la ÚLTIMA carga (la número
    # MAX_CARGAS), justo antes de volver al menú. Se dispara desde
    # enviar_datos_y_mostrar_agradecimiento(), no desde el menú.
    #
    # Escala de 1 a 7 en vez de dos opciones, así que el enunciado va
    # arriba y los números abajo: siete columnas al lado del texto no
    # entran en la pantalla de un celular.
    #
    # Se guarda en encuesta_comidas con tipo_registro="encuesta_cierre".
    # ==========================================================
    def mostrar_encuesta_cierre():
        respuestas = {}   # idx -> int 1..7
        chips_por_fila = {}   # idx -> {valor: Container}
        fila_containers = {}  # idx -> Container (para resaltar los que faltan)

        ANCHO_TABLA = ancho_campo(560)
        LADO_CHIP = 34

        def color_de_fila(i):
            return ft.Colors.GREY_100 if i % 2 else ft.Colors.WHITE

        def pintar_chip(chip, valor, activo):
            chip.bgcolor = ft.Colors.BLUE_700 if activo else ft.Colors.WHITE
            chip.border = ft.border.all(
                1, ft.Colors.BLUE_700 if activo else ft.Colors.GREY_400
            )
            chip.content = ft.Text(
                str(valor),
                size=14,
                weight=ft.FontWeight.BOLD,
                color=ft.Colors.WHITE if activo else ft.Colors.GREY_800,
                text_align=ft.TextAlign.CENTER,
            )

        def on_chip(e, idx, valor):
            respuestas[idx] = valor
            for v, chip in chips_por_fila[idx].items():
                pintar_chip(chip, v, v == valor)
            # Vuelve a su color alternado, no a "sin color": si no, la fila
            # que se acaba de responder rompería el rayado.
            fila_containers[idx].bgcolor = color_de_fila(idx)
            page.update()

        enviando = {"valor": False}
        texto_faltan = ft.Text("", color=ft.Colors.RED_700, size=13, text_align=ft.TextAlign.CENTER)

        filas = []
        for i, afirmacion in enumerate(AFIRMACIONES_CIERRE):
            chips_fila = {}
            controles_chips = []
            for valor in range(CIERRE_MINIMO, CIERRE_MAXIMO + 1):
                chip = ft.Container(
                    width=LADO_CHIP,
                    height=LADO_CHIP,
                    border_radius=LADO_CHIP // 2,
                    alignment=ft.Alignment.CENTER,
                    on_click=lambda e, idx=i, v=valor: on_chip(e, idx, v),
                    tooltip=CIERRE_ANCLAS.get(valor),
                )
                pintar_chip(chip, valor, False)
                chips_fila[valor] = chip
                controles_chips.append(chip)

            chips_por_fila[i] = chips_fila
            fila = ft.Container(
                content=ft.Column(
                    [
                        ft.Text(f"{i + 1}. {afirmacion}", size=13),
                        ft.Row(
                            controles_chips,
                            spacing=6,
                            alignment=ft.MainAxisAlignment.CENTER,
                            wrap=True,
                        ),
                    ],
                    spacing=8,
                ),
                width=ANCHO_TABLA,
                padding=ft.padding.symmetric(vertical=10, horizontal=10),
                bgcolor=color_de_fila(i),
                border_radius=6,
            )
            fila_containers[i] = fila
            filas.append(fila)

        lista_afirmaciones = ft.Column(filas, spacing=6, width=ANCHO_TABLA)

        async def guardar_encuesta_cierre(e):
            if enviando["valor"]:
                return

            faltan = [i for i in range(len(AFIRMACIONES_CIERRE)) if i not in respuestas]
            if faltan:
                for i in faltan:
                    fila_containers[i].bgcolor = ft.Colors.RED_50
                texto_faltan.value = (
                    "Te falta responder 1 afirmación (marcada en rojo)."
                    if len(faltan) == 1
                    else f"Te faltan responder {len(faltan)} afirmaciones (marcadas en rojo)."
                )
                page.update()
                return
            texto_faltan.value = ""

            enviando["valor"] = True
            boton_continuar.disabled = True
            page.update()

            fecha_str = ahora_argentina().strftime("%Y-%m-%dT%H:%M:%S")
            registros = [
                {
                    "usuario": estado["email"],
                    "fecha": fecha_str,
                    "tipo_registro": "encuesta_cierre",
                    "momento_dia": "encuesta_cierre",
                    "item_nombre": f"cierre_{i + 1:02d}",
                    "item_detalle": str(respuestas[i]),
                }
                for i in range(len(AFIRMACIONES_CIERRE))
            ]

            def _guardar_todo():
                for registro in registros:
                    exito, _ = enviar_o_actualizar_registro(registro, None)
                    if not exito:
                        return False
                return True

            ok = await asyncio.to_thread(_guardar_todo)

            enviando["valor"] = False
            boton_continuar.disabled = False

            if not ok:
                page.update()
                mostrar_error_guardado()
                return

            historial.clear()
            ir_a(mostrar_dashboard)

        boton_continuar = ft.ElevatedButton(
            "Finalizar",
            on_click=guardar_encuesta_cierre,
            width=ancho_campo(),
            height=50,
        )

        # La referencia de la escala queda FUERA de la lista que scrollea,
        # para no tener que subir a buscar qué significaba cada número.
        referencia = ft.Container(
            content=ft.Column(
                [
                    ft.Text(
                        "1 = totalmente en desacuerdo",
                        size=12, color=ft.Colors.BLUE_900,
                    ),
                    ft.Text(
                        "4 = ni de acuerdo ni en desacuerdo",
                        size=12, color=ft.Colors.BLUE_900,
                    ),
                    ft.Text(
                        "7 = totalmente de acuerdo",
                        size=12, color=ft.Colors.BLUE_900,
                    ),
                ],
                spacing=2,
            ),
            width=ANCHO_TABLA,
            padding=ft.padding.symmetric(vertical=8, horizontal=10),
            bgcolor=ft.Colors.BLUE_50,
            border_radius=6,
        )

        pantalla(
            ft.Text(
                "Indicá cuán de acuerdo estás con las siguientes afirmaciones",
                size=17, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                "Es la última parte del estudio y se completa una sola vez.",
                size=13, color=ft.Colors.GREY_600, text_align=ft.TextAlign.CENTER,
            ),
            referencia,
            lista_afirmaciones,
            texto_faltan,
            boton_continuar,
            mostrar_volver=False,
        )

    def mostrar_dashboard():
        # Corte de participación: se chequea acá porque el menú es el paso
        # obligado para llegar a cualquier otra pantalla (encuesta, resumen,
        # perfil). Si ya terminó, solo ve el agradecimiento y "Cerrar sesión".
        fin = estado_participacion()
        if fin == "completo":
            mostrar_participacion_completa()
            return
        if fin == "vencido":
            mostrar_participacion_vencida()
            return

        estado["indice_comida"] = 0

        habilitado = esta_habilitado_hoy()

        # La tarjeta de estado se arma más abajo, después de comenzar_encuesta:
        # el botón "COMENZAR" vive adentro de ella y necesita ese handler.

        # async + asyncio.to_thread: las consultas a Supabase son bloqueantes
        # y Flet corre los handlers sincrónicos sobre el event loop, así que
        # hacerlas directo congelaría la app. Con await, el loop sigue libre
        # y la pantalla responde mientras se consulta.
        async def comenzar_encuesta(e):
            boton_comenzar.disabled = True
            etiqueta_comenzar.value = "Cargando..."
            page.update()

            if estado["modo_local"]:
                dio_consentimiento = hizo_previas = hizo_inicial = True
            else:
                dio_consentimiento, hizo_previas, hizo_inicial = await asyncio.to_thread(
                    secciones_iniciales_hechas, estado["email"]
                )

            boton_comenzar.disabled = False
            etiqueta_comenzar.value = TEXTO_BOTON_MENU

            # Se guardan antes de derivar: la pantalla de consentimiento las
            # usa para saber a qué sección mandar después de aceptar.
            estado["preguntas_previas_completas"] = hizo_previas
            estado["encuesta_inicial_completa"] = hizo_inicial

            # El consentimiento va primero que todo: nada se pregunta ni se
            # guarda antes de que la persona acepte participar.
            if not dio_consentimiento:
                historial.clear()
                ir_a(mostrar_consentimiento)
                return

            if not hizo_previas:
                historial.clear()
                ir_a(mostrar_preguntas_previas)
                return
            if not hizo_inicial:
                historial.clear()
                ir_a(mostrar_encuesta_inicial)
                return

            estado["preguntas_previas_completas"] = True
            estado["encuesta_inicial_completa"] = True

            entrar_a_la_encuesta()

        # "COMENZAR" va DENTRO de la tarjeta, en la columna de "Hoy": es la
        # acción del día y ahí queda pegada al estado que la explica, en vez
        # de repetir abajo un botón ancho. Cuando ya se completó el registro
        # no hay botón: en su lugar aparecen el tilde verde y la cuenta
        # regresiva, que dicen por qué no se puede seguir.
        #
        # La etiqueta se guarda aparte para poder cambiarle el texto mientras
        # consulta a Supabase.
        etiqueta_comenzar = ft.Text(TEXTO_BOTON_MENU, size=13, weight=ft.FontWeight.BOLD)

        # Cuando el registro del día ya se completó, el botón sigue a la vista
        # pero apagado y sin reaccionar al toque. Antes directamente no
        # aparecía, y eso dejaba la duda de si la app se había roto; así se ve
        # que el botón existe, que hoy no se puede, y cuánto falta.
        boton_comenzar = ft.ElevatedButton(
            content=etiqueta_comenzar,
            on_click=comenzar_encuesta if habilitado else None,
            disabled=not habilitado,
            bgcolor=ft.Colors.ORANGE_100 if habilitado else ft.Colors.GREY_300,
            color=ft.Colors.ORANGE_900 if habilitado else ft.Colors.GREY_600,
            height=38,
        )

        if habilitado:
            columna_hoy = ft.Column(
                [ft.Text("Hoy", weight=ft.FontWeight.BOLD), boton_comenzar],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
        else:
            texto_countdown = ft.Text(tiempo_restante_texto(), size=12, color=ft.Colors.GREY_700)
            columna_hoy = ft.Column(
                [
                    ft.Text("Hoy", weight=ft.FontWeight.BOLD),
                    ft.Icon(ft.Icons.CHECK_CIRCLE, color=ft.Colors.GREEN, size=22),
                    boton_comenzar,
                    texto_countdown,
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=6,
            )

        tarjeta_stats = ft.Card(
            content=ft.Container(
                padding=20,
                content=ft.Row(
                    controls=[
                        ft.Column(
                            [
                                ft.Text("Histórico", weight=ft.FontWeight.BOLD),
                                ft.Text(str(estado["sesiones_historicas"]), size=24),
                            ],
                            alignment=ft.MainAxisAlignment.CENTER,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Container(width=2, height=50, bgcolor=ft.Colors.GREY_300),
                        columna_hoy,
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                )
            ),
            width=ancho_campo(),
        )

        boton_resumen = ft.OutlinedButton(
            "Resumen",
            on_click=lambda _: ir_a(mostrar_resumen_historia),
            width=ancho_campo(),
            height=50,
        )

        encabezado = ft.Row(
            [
                ft.IconButton(
                    icon=ft.Icons.PERSON,
                    tooltip="Mi perfil",
                    on_click=lambda _: ir_a(mostrar_perfil),
                    icon_color=ft.Colors.WHITE,
                    bgcolor=ft.Colors.BLUE_400,
                )
            ],
            alignment=ft.MainAxisAlignment.END,
        )

        nombre_mostrar = estado["nombre"] or estado["email"]

        pantalla(
            encabezado,
            ft.Text(f"Hola, {nombre_mostrar}!", size=24, weight=ft.FontWeight.BOLD),
            tarjeta_stats,
            ft.Divider(height=20, color=ft.Colors.TRANSPARENT),
            boton_resumen,
            ft.Divider(height=10, color=ft.Colors.TRANSPARENT),
            boton_contacto(),
            ft.TextButton("Cerrar sesión", on_click=cerrar_sesion),
            # Los logos van al pie: si fueran arriba empujarían el botón de
            # empezar la encuesta fuera de la pantalla en un celular chico.
            ft.Divider(height=10, color=ft.Colors.TRANSPARENT),
            *logos_institucionales(ancho=220),
        )

        if not habilitado:
            token = object()
            estado["_dashboard_token"] = token
            iniciar_countdown(texto_countdown, token)

    # ==========================================================
    # PANTALLA: MI PERFIL
    # ----------------------------------------------------------
    # El nombre que la persona cargue acá es el que usa la app para
    # saludarla ("Hola, {nombre}!") en el menú principal.
    # ==========================================================
    OPCIONES_EDUCACION = [
        "Primario", "Secundario", "Terciario", "Universitario", "Posgrado", "Otro",
    ]
    OPCIONES_GENERO = [
        "Mujer", "Varón", "Otra opción no listada", "Prefiero no decir",
    ]
    OPCIONES_PROVINCIAS = [
        "CABA (Ciudad Autónoma de Buenos Aires)", "Buenos Aires", "Catamarca", "Chaco",
        "Chubut", "Córdoba", "Corrientes", "Entre Ríos", "Formosa", "Jujuy", "La Pampa",
        "La Rioja", "Mendoza", "Misiones", "Neuquén", "Río Negro", "Salta", "San Juan",
        "San Luis", "Santa Cruz", "Santa Fe", "Santiago del Estero", "Tierra del Fuego",
        "Tucumán",
    ]
    # Rango de edad del público objetivo del estudio: fuera de este rango no
    # se continúa con la encuesta (ver mostrar_no_apto más abajo).
    EDAD_MINIMA = 18
    EDAD_MAXIMA = 25

    # Preguntas de seguridad para "¿Olvidaste tu contraseña?": la app no
    # tiene un servicio de mails configurado, así que la recuperación se
    # hace verificando esto en vez de mandar un link. La respuesta se
    # guarda con el mismo esquema de hash+sal que la contraseña (nunca en
    # texto plano), normalizada (sin acentos, en minúscula) para que no
    # se trabe por mayúsculas o tildes al volver a escribirla.
    PREGUNTAS_SEGURIDAD = [
        "¿Cuál fue el nombre de tu primera mascota?",
        "¿En qué ciudad naciste?",
        "¿Cuál es tu comida favorita?",
        "¿Cómo se llamaba tu mejor amigo/a de la infancia?",
        "¿Cuál es tu película favorita?",
    ]

    def guardar_perfil_supabase(nombre, edad, genero, educacion, ocupacion, ubicacion, pregunta_seguridad=None, respuesta_hash=None, respuesta_salt=None):
        datos = {
            "nombre": nombre, "edad": edad, "genero": genero,
            "educacion": educacion, "ocupacion": ocupacion, "ubicacion": ubicacion,
        }
        # Solo se tocan estos campos si la persona escribió una respuesta
        # nueva: si los dejó vacíos porque ya tenía una configurada de
        # antes, no hay que pisarla con nada.
        if pregunta_seguridad is not None:
            datos["pregunta_seguridad"] = pregunta_seguridad
            datos["respuesta_seguridad_hash"] = respuesta_hash
            datos["respuesta_seguridad_salt"] = respuesta_salt

        def _patch(cuerpo):
            return requests.patch(
                f"{SUPABASE_USUARIOS_URL}?id=eq.{estado['usuario_id']}",
                headers=HEADERS,
                json=cuerpo,
                timeout=10,
            )

        try:
            resp = _patch(datos)
            if resp.ok:
                return True

            # Red de seguridad: si todavía no se corrió
            # supabase_agregar_genero.sql, la columna "genero" no existe y
            # Supabase rechaza el PATCH entero (error PGRST204). En ese caso
            # guardamos el resto del perfil igual, para no dejar a la persona
            # trabada en esta pantalla sin poder avanzar.
            if "genero" in datos and "genero" in resp.text:
                print("Falta la columna 'genero' en la tabla usuarios: correr supabase_agregar_genero.sql")
                datos_sin_genero = {k: v for k, v in datos.items() if k != "genero"}
                resp2 = _patch(datos_sin_genero)
                if resp2.ok:
                    return True
                print(f"Error Supabase (guardar perfil sin genero) [{resp2.status_code}]: {resp2.text}")
                return False

            print(f"Error Supabase (guardar perfil) [{resp.status_code}]: {resp.text}")
            return False
        except Exception as e:
            print("Error de red (guardar perfil):", e)
            return False

    def mostrar_no_apto():
        # Pantalla de corte para quienes no están dentro del rango de edad
        # del estudio: no se guarda ningún dato de perfil de esta persona.
        pantalla(
            ft.Icon(ft.Icons.INFO_OUTLINE, size=50, color=ft.Colors.BLUE_GREY),
            ft.Text("¡Gracias por tu interés!", size=22, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
            ft.Text(
                f"Este estudio está dirigido a personas de entre {EDAD_MINIMA} y {EDAD_MAXIMA} años, "
                "así que en este momento no formás parte del público objetivo. ¡Gracias igual por sumarte a probarlo!",
                text_align=ft.TextAlign.CENTER,
            ),
        )

    # ==========================================================
    # PANTALLA: ENTRADA DEL PILOTO (no la ve ningún participante)
    # ----------------------------------------------------------
    # Probar un registro diario obligaba a rehacer cada vez el perfil, el
    # consentimiento y las dos encuestas iniciales. Para el piloto eso es
    # puro trámite: lo que se quiere probar está del menú para adelante.
    #
    # Se ofrecen los dos caminos en vez de saltear siempre, porque el alta
    # completa también hay que poder probarla.
    #
    # Es la misma pantalla que tienen las apps 2 y 3, sin la elección de
    # personaje (esta app no tiene gamificación). Se agregó el 24/09/2026
    # para que los usuarios piloto funcionen igual en las tres apps.
    #
    # Esta pantalla solo aparece entrando con alguno de los usuarios piloto
    # (ver PILOTOS; `local=True` en entrar_con_usuario). Un participante real
    # no tiene forma de llegar acá.
    # ==========================================================
    def mostrar_entrada_piloto():
        def alta_completa(e=None):
            ir_a(mostrar_perfil)

        def directo_al_menu(e=None):
            # Datos de relleno para que el menú y el registro funcionen.
            # No se guardan en ningún lado: el piloto corre en modo local y
            # no toca Supabase, así que esto no ensucia los datos del estudio.
            estado["nombre"] = "Piloto"
            estado["edad"] = 30
            estado["genero"] = "Prefiero no decirlo"
            estado["educacion"] = "Universitario completo"
            estado["ocupacion"] = "Prueba"
            estado["ubicacion"] = "CABA"
            historial.clear()
            ir_a(mostrar_dashboard)

        pantalla(
            ft.Icon(ft.Icons.SCIENCE, size=50, color=ft.Colors.BLUE_GREY),
            ft.Text(
                "Acceso piloto",
                size=24,
                weight=ft.FontWeight.BOLD,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                "Entraste con el usuario de prueba. Elegí por dónde empezar.",
                size=14,
                color=ft.Colors.GREY_800,
                text_align=ft.TextAlign.CENTER,
                width=ancho_campo(),
            ),
            ft.Divider(height=20, color=ft.Colors.TRANSPARENT),
            ft.ElevatedButton(
                content=ft.Column(
                    [
                        ft.Text("Ir directo al menú principal", weight=ft.FontWeight.BOLD),
                        ft.Text("Saltea el perfil, el consentimiento y las dos encuestas iniciales", size=11),
                    ],
                    spacing=2,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    tight=True,
                ),
                on_click=directo_al_menu,
                width=ancho_campo(),
                height=70,
            ),
            ft.Divider(height=10, color=ft.Colors.TRANSPARENT),
            ft.OutlinedButton(
                content=ft.Column(
                    [
                        ft.Text("Hacer el alta completa", weight=ft.FontWeight.BOLD),
                        ft.Text("El mismo recorrido que hace un participante real", size=11),
                    ],
                    spacing=2,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    tight=True,
                ),
                on_click=alta_completa,
                width=ancho_campo(),
                height=70,
            ),
            mostrar_volver=False,
        )

    def mostrar_perfil():
        # Si todavía no cargó su nombre, es la primera vez que entra: hay
        # que completar el perfil sí o sí antes de poder usar la encuesta.
        es_primera_vez = not estado["nombre"]

        input_nombre = ft.TextField(label="Nombre", value=estado["nombre"], width=ancho_campo())
        input_edad = ft.TextField(
            label="Edad",
            value=str(estado["edad"]) if estado["edad"] is not None else "",
            width=ancho_campo(),
            keyboard_type=ft.KeyboardType.NUMBER,
            input_filter=ft.NumbersOnlyInputFilter(),
        )
        dropdown_genero = ft.Dropdown(
            label="Género",
            options=[ft.dropdown.Option(op) for op in OPCIONES_GENERO],
            value=estado["genero"] or None,
            width=ancho_campo(),
        )
        dropdown_educacion = ft.Dropdown(
            label="Nivel educativo",
            options=[ft.dropdown.Option(op) for op in OPCIONES_EDUCACION],
            value=estado["educacion"] or None,
            width=ancho_campo(),
        )
        input_ocupacion = ft.TextField(label="Ocupación", value=estado["ocupacion"], width=ancho_campo())
        dropdown_ubicacion = ft.Dropdown(
            label="¿Dónde vivís?",
            options=[ft.dropdown.Option(op) for op in OPCIONES_PROVINCIAS],
            value=estado["ubicacion"] or None,
            width=ancho_campo(),
        )
        dropdown_pregunta_seguridad = ft.Dropdown(
            label="Pregunta de seguridad (para recuperar tu cuenta)",
            options=[ft.dropdown.Option(op) for op in PREGUNTAS_SEGURIDAD],
            value=estado.get("pregunta_seguridad") or None,
            width=ancho_campo(),
        )
        input_respuesta_seguridad = ft.TextField(
            label="Tu respuesta",
            hint_text=(
                "Dejalo vacío si no querés cambiarla"
                if (not es_primera_vez and estado.get("pregunta_seguridad"))
                else "La vamos a usar solo si algún día te olvidás la contraseña"
            ),
            width=ancho_campo(),
        )
        texto_error = ft.Text("", color=ft.Colors.RED, text_align=ft.TextAlign.CENTER)

        # Texto único para todos los campos vacíos: aparece en rojo justo
        # debajo del campo que falta completar.
        OBLIGATORIO = "Este campo es obligatorio para continuar"

        campos_del_perfil = [
            input_nombre, input_edad, dropdown_genero,
            dropdown_educacion, input_ocupacion, dropdown_ubicacion,
            dropdown_pregunta_seguridad, input_respuesta_seguridad,
        ]

        # async: calcula la respuesta de seguridad y guarda el perfil en
        # Supabase (ver de_a_uno).
        @de_a_uno
        async def guardar(e):
            texto_error.value = ""
            for campo in campos_del_perfil:
                marcar_error(campo, None)

            nombre_valor = (input_nombre.value or "").strip()
            edad_texto = (input_edad.value or "").strip()
            ocupacion_valor = (input_ocupacion.value or "").strip()

            # Todos los campos son obligatorios. En los desplegables no hace
            # falta una opción "prefiero no decir" salvo en Género, que ya la
            # tiene entre sus opciones.
            hay_error = False
            for campo, valor in [
                (input_nombre, nombre_valor),
                (input_edad, edad_texto),
                (dropdown_genero, dropdown_genero.value),
                (dropdown_educacion, dropdown_educacion.value),
                (input_ocupacion, ocupacion_valor),
                (dropdown_ubicacion, dropdown_ubicacion.value),
            ]:
                if not valor:
                    marcar_error(campo, OBLIGATORIO)
                    hay_error = True

            # La edad, además de estar completa, tiene que ser un número.
            if edad_texto and not edad_texto.isdigit():
                marcar_error(input_edad, "Ingresá tu edad en números")
                hay_error = True

            # Pregunta de seguridad: solo se le pide a quien tiene contraseña
            # propia (quien entró con Google no la necesita, ver más abajo).
            # La primera vez es obligatoria, porque es la única forma de
            # recuperar la cuenta si se la olvida. Si ya tenía una configurada,
            # dejar los campos vacíos significa "no la cambies".
            respuesta_valor = (input_respuesta_seguridad.value or "").strip()
            pregunta_valor = None
            hash_respuesta = None
            salt_respuesta = None
            pide_seguridad = estado.get("tiene_password", True)

            if pide_seguridad:
                obligatoria = es_primera_vez or not estado.get("pregunta_seguridad")
                if not dropdown_pregunta_seguridad.value and (obligatoria or respuesta_valor):
                    marcar_error(dropdown_pregunta_seguridad, OBLIGATORIO)
                    hay_error = True
                if not respuesta_valor and (obligatoria or dropdown_pregunta_seguridad.value):
                    marcar_error(input_respuesta_seguridad, OBLIGATORIO)
                    hay_error = True

            # Un solo corte con todos los campos ya marcados, para que la
            # persona vea de una sola vez todo lo que le falta completar.
            if hay_error:
                texto_error.value = "Revisá los campos marcados en rojo."
                page.update()
                return

            edad_valor = int(edad_texto)
            genero_valor = dropdown_genero.value
            educacion_valor = dropdown_educacion.value
            ubicacion_valor = dropdown_ubicacion.value

            # El filtro de edad solo aplica al completar el perfil por primera
            # vez (no vuelve a echar a alguien que ya venía participando y
            # entra a editar su perfil).
            if es_primera_vez and not (EDAD_MINIMA <= edad_valor <= EDAD_MAXIMA):
                historial.clear()
                ir_a(mostrar_no_apto)
                return

            if pide_seguridad and respuesta_valor and dropdown_pregunta_seguridad.value:
                pregunta_valor = dropdown_pregunta_seguridad.value
                salt_respuesta = generar_salt()
                hash_respuesta = await asyncio.to_thread(hash_contrasena, _normalizar_texto(respuesta_valor), salt_respuesta)

            estado["nombre"] = nombre_valor
            estado["edad"] = edad_valor
            estado["genero"] = genero_valor
            estado["educacion"] = educacion_valor
            estado["ocupacion"] = ocupacion_valor
            estado["ubicacion"] = ubicacion_valor
            if pregunta_valor is not None:
                estado["pregunta_seguridad"] = pregunta_valor

            if not estado["modo_local"]:
                guardado = await asyncio.to_thread(
                    guardar_perfil_supabase, nombre_valor, edad_valor, genero_valor, educacion_valor,
                    ocupacion_valor, ubicacion_valor, pregunta_valor, hash_respuesta, salt_respuesta,
                )
                if not guardado:
                    texto_error.value = "No pudimos guardar los cambios. Revisá tu conexión e intentá de nuevo."
                    page.update()
                    return

            historial.clear()
            if es_primera_vez:
                ir_a(mostrar_preguntas_previas)
            else:
                ir_a(mostrar_dashboard)

        boton_guardar = ft.ElevatedButton("Guardar", on_click=guardar, width=ancho_campo(), height=50)

        controles = [ft.Text("Contanos sobre vos" if es_primera_vez else "Mi perfil", size=24, weight=ft.FontWeight.BOLD)]
        if es_primera_vez:
            controles.append(
                ft.Text(
                    "Antes de empezar necesitamos algunos datos tuyos.",
                    text_align=ft.TextAlign.CENTER,
                    color=ft.Colors.GREY_700,
                )
            )
        controles.extend([input_nombre, input_edad, dropdown_genero, dropdown_educacion, input_ocupacion, dropdown_ubicacion])
        if estado.get("tiene_password", True):
            # No tiene sentido pedir esto a alguien que entró con Google:
            # nunca va a necesitar "¿Olvidaste tu contraseña?" porque no
            # tiene una contraseña propia que recuperar.
            controles.extend([dropdown_pregunta_seguridad, input_respuesta_seguridad])
        controles.extend([texto_error, boton_guardar])

        pantalla(*controles, mostrar_volver=not es_primera_vez)

    # ==========================================================
    # PANTALLA: RESUMEN
    # ----------------------------------------------------------
    # Trae de Supabase todas las respuestas de este usuario y arma un
    # resumen agrupado por día (más reciente primero), mostrando qué
    # comió/bebió (o "no tuvo") en cada comida de cada día.
    # ==========================================================
    def obtener_registros_usuario(email):
        try:
            resp = requests.get(
                SUPABASE_URL,
                headers=HEADERS,
                params={"usuario": f"eq.{email}", "select": "*", "order": "fecha.desc"},
                timeout=10,
            )
            if not resp.ok:
                print(f"Error Supabase GET encuesta_comidas [{resp.status_code}]: {resp.text}")
                return None
            return resp.json()
        except Exception as e:
            print("Error de red (resumen):", repr(e))
            return None

    def mostrar_resumen_historia():
        pantalla(ft.ProgressRing(), ft.Text("Cargando resumen...", size=18, color=ft.Colors.BLUE), mostrar_volver=False)

        # Los registros se traen de Supabase aparte (ver de_a_uno, más
        # arriba): esta pantalla se dibuja desde un botón común, y esperar
        # la consulta acá adentro congelaba a todos los demás. Mientras
        # tanto queda a la vista el "Cargando resumen...". Si la persona se
        # va de la pantalla antes de que llegue la respuesta, no se dibuja
        # nada encima de la pantalla nueva.
        cargando = page.controls[0]

        async def traer_y_mostrar():
            registros = None
            if not estado["modo_local"]:
                registros = await asyncio.to_thread(obtener_registros_usuario, estado["email"])
            if page.controls and page.controls[0] is cargando:
                dibujar_resumen_historia(registros)

        lanzar_tarea(traer_y_mostrar)

    def dibujar_resumen_historia(registros):
        if estado["modo_local"]:
            pantalla(
                ft.Icon(ft.Icons.AUTO_STORIES, size=50, color=ft.Colors.BLUE_GREY),
                ft.Text("Resumen", size=22, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
                ft.Text(
                    "El acceso piloto no guarda historial en la base de datos. "
                    "Iniciá sesión con tu email para ver tu resumen real.",
                    text_align=ft.TextAlign.CENTER,
                ),
            )
            return

        if registros is None:
            pantalla(
                ft.Icon(ft.Icons.ERROR_OUTLINE, size=50, color=ft.Colors.RED),
                ft.Text("No pudimos cargar tu resumen. Revisá tu conexión e intentá de nuevo.", text_align=ft.TextAlign.CENTER),
            )
            return

        if not registros:
            pantalla(
                ft.Icon(ft.Icons.AUTO_STORIES, size=50, color=ft.Colors.BLUE_GREY),
                ft.Text("Todavía no completaste ninguna encuesta.", text_align=ft.TextAlign.CENTER),
            )
            return

        # Agrupamos las respuestas por día y, dentro de cada día, por comida.
        por_dia = {}
        for r in registros:
            dia = (r.get("fecha") or "")[:10]
            por_dia.setdefault(dia, {}).setdefault(r.get("momento_dia") or "", []).append(r)

        def _descripcion_item(it):
            partes = [p for p in (it.get("item_detalle"), it.get("item_tamano")) if p]
            extra = f" ({', '.join(partes)})" if partes else ""
            return f"{it.get('item_nombre')}{extra}"

        # Orden cronológico de los momentos del día en el resumen.
        # "Snack" a secas es la etiqueta vieja (de antes de preguntar
        # snacking entre comidas), por si hay datos guardados de antes.
        orden_momentos = [
            "Desayuno",
            ETIQUETAS_SNACK["desayuno_almuerzo"],
            "Almuerzo",
            "Merienda",
            ETIQUETAS_SNACK["merienda_cena"],
            "Cena",
            ETIQUETAS_SNACK["final"],
            "Snack",
        ]

        tarjetas = []
        for dia in sorted(por_dia.keys(), reverse=True):
            filas_dia = []
            for comida in orden_momentos:
                regs_comida = por_dia[dia].get(comida)
                if not regs_comida:
                    continue

                items = [r for r in regs_comida if r.get("tipo_registro") == "item"]

                if comida not in COMIDAS_DEL_DIA:
                    # Snacks: cada uno tiene su propia hora (a diferencia
                    # de las comidas principales), así que la mostramos
                    # por item.
                    if items:
                        detalle = ", ".join(
                            f"{_descripcion_item(it)} a las {it.get('hora_consumo')}"
                            for it in items
                        )
                        filas_dia.append(ft.Text(f"• {comida}: {detalle}"))
                    continue

                sin_comida = any(
                    r.get("tipo_registro") == "comida_hora" and r.get("tuvo_comida") is False
                    for r in regs_comida
                )

                if items:
                    detalle = ", ".join(_descripcion_item(it) for it in items)
                    filas_dia.append(ft.Text(f"• {comida}: {detalle}"))
                elif sin_comida:
                    filas_dia.append(ft.Text(f"• {comida}: no tuvo"))

            if filas_dia:
                tarjetas.append(
                    ft.Card(
                        content=ft.Container(
                            padding=15,
                            content=ft.Column([ft.Text(dia, weight=ft.FontWeight.BOLD, size=16)] + filas_dia, spacing=5),
                        ),
                        width=ancho_campo(340),
                    )
                )

        pantalla(
            ft.Text("Resumen", size=22, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
            *tarjetas,
        )

    # ==========================================================
    # VIDEO CON UN PLAY GRANDE EN EL MEDIO
    # ----------------------------------------------------------
    # Pedido de Gabriel (28/09/2026): tener que ir al botón chiquito de la
    # caja para empezar un video era muy raro.
    #
    # El video puede arrancar solo apenas se entra a su pantalla. Casi todos
    # los navegadores lo dejan, y con sonido, porque para llegar ahí la
    # persona ya tocó algo en la página. Si el navegador no lo deja (Safari
    # en el iPhone, por ejemplo), el video queda quieto y aparece un botón de
    # play grande en el medio. Probado el 28/09/2026: en ese caso el
    # reproductor avisa bien que no está andando.
    #
    # Si no tiene que arrancar solo, el play grande está a la vista desde el
    # principio, para que la persona lo arranque cuando quiera.
    # ==========================================================
    def lado_del_play(alto_video):
        # Grande de verdad: un cuarto del alto del video, entre 64 y 110 px
        # (en el celular el video es chico y no tiene que taparlo entero).
        return max(64, min(110, alto_video // 4))

    def video_con_play_grande(recurso, ancho, alto, sigue_a_la_vista, arranca_solo):
        """La caja del video, lista para poner en la pantalla.

        `arranca_solo` dice si el video arranca solo al entrar, o si queda
        quieto con el play grande a la vista. `sigue_a_la_vista` es una
        función que dice si la pantalla del video sigue abierta: mientras sí,
        se vigila si el video arrancó (ver vigilar_arranque). Devuelve la caja
        y el botón de play grande, por si después hay que cambiarle el tamaño.
        """
        video = ftv.Video(
            playlist=[ftv.VideoMedia(resource=recurso)],
            autoplay=arranca_solo,
            show_controls=True,
            muted=False,
            fit=ft.BoxFit.CONTAIN,
            fill_color=ft.Colors.BLACK,
            expand=True,
        )

        async def tocar_play(e):
            # En casi todos los navegadores esto alcanza. Si no (el iPhone),
            # el mismo toque igual le llega al reproductor de abajo gracias
            # al TransparentPointer, y se arranca con sus propios controles.
            try:
                await video.play()
            except Exception as error:
                print("No se pudo arrancar el video desde el botón:", repr(error))

        lado = lado_del_play(alto)
        boton_play = ft.Container(
            content=ft.Icon(ft.Icons.PLAY_ARROW_ROUNDED, color=ft.Colors.WHITE, size=lado * 0.64),
            width=lado,
            height=lado,
            shape=ft.BoxShape.CIRCLE,
            bgcolor=ft.Colors.with_opacity(0.6, ft.Colors.BLACK),
            border=ft.Border.all(2, ft.Colors.WHITE),
            alignment=ft.Alignment.CENTER,
            on_click=tocar_play,
            visible=not arranca_solo,
        )

        async def vigilar_arranque(e=None):
            """Muestra el botón de play grande mientras el video esté quieto.

            Arranca cuando el video terminó de cargar. Pregunta cada medio
            segundo si está andando: si al segundo y medio sigue quieto (no
            arrancó solo, o no tenía que hacerlo), el botón queda a la vista;
            apenas arranca (por el botón o por los controles del reproductor),
            el botón se va y no vuelve. Termina sola si la persona se va de la
            pantalla, si se corta la conexión, o a los 15 minutos, para no
            quedar preguntando para siempre.
            """
            esperado = 0.0
            while sigue_a_la_vista() and esperado < 900:
                try:
                    anda = await video.is_playing()
                except Exception:
                    return
                if anda:
                    if boton_play.visible:
                        boton_play.visible = False
                        page.update()
                    return
                if esperado >= 1.5 and not boton_play.visible:
                    boton_play.visible = True
                    page.update()
                await asyncio.sleep(0.5)
                esperado += 0.5

        video.on_load = vigilar_arranque

        caja = ft.Container(
            content=ft.Stack(
                [
                    video,
                    # TransparentPointer: el toque en el botón grande le llega
                    # también al reproductor de abajo, en vez de quedarse en
                    # el botón. Y lo que no es el botón (el resto de la caja,
                    # los controles de abajo) funciona igual que sin botón.
                    ft.TransparentPointer(
                        content=ft.Container(content=boton_play, alignment=ft.Alignment.CENTER),
                    ),
                ],
                fit=ft.StackFit.EXPAND,
            ),
            width=ancho,
            height=alto,
            # Negro de fondo mientras el video termina de cargar, en vez de
            # transparente. Ojo: el instructivo quieto se ve blanco igual,
            # porque su primer cuadro ES blanco (medido el 28/09/2026).
            bgcolor=ft.Colors.BLACK,
            border_radius=10,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )
        return caja, boton_play

    # ==========================================================
    # PANTALLA 3: INSTRUCCIONES Y VIDEO
    # ==========================================================
    def mostrar_instrucciones():
        texto_instrucciones = ft.Text(
            "Por favor, mirá este video antes de comenzar.",
            text_align=ft.TextAlign.CENTER,
        )

        # El video real, servido por la propia app desde la carpeta assets.
        # 1920x1080, así que la caja va en 16:9 y no quedan franjas negras.
        #
        # Arranca solo únicamente el primer día, o sea mientras la persona no
        # completó ningún registro (pedido de Gabriel, 28/09/2026): esa vez es
        # para aprender a cargar y tiene que verse. Si vuelve a aparecer otro
        # día (en la app 1 sale todos los días; en las otras dos, solo el
        # piloto lo ve más de una vez), queda quieto con el play grande a la
        # vista, y lo arranca la persona si quiere. Ver video_con_play_grande,
        # justo arriba.
        ancho_video = ancho_campo(560)
        a_la_vista = {}
        caja_video, _ = video_con_play_grande(
            VIDEO_INSTRUCTIVO,
            ancho_video,
            int(ancho_video * 9 / 16),
            lambda: bool(page.controls) and page.controls[0] is a_la_vista.get("raiz"),
            arranca_solo=estado["sesiones_historicas"] == 0,
        )

        # async: la primera vez anota en Supabase que vio el video (ver
        # marcar_instrucciones_vistas y de_a_uno).
        @de_a_uno
        async def comenzar_click(e):
            await asyncio.to_thread(marcar_instrucciones_vistas)
            ir_a_pregunta_o_items()

        # Etiqueta explícita de "saltear": el video aparece todos los días y
        # quien ya lo vio tiene que poder seguir de largo sin dudar de si se
        # está perdiendo algo por no esperar a que termine.
        boton_comenzar = ft.ElevatedButton(
            "Ya lo vi, continuar",
            on_click=comenzar_click,
            width=ancho_campo(),
            height=50,
        )

        pantalla(texto_instrucciones, caja_video, ft.Divider(color=ft.Colors.TRANSPARENT), boton_comenzar)
        # La pantalla que se acaba de dibujar: mientras siga siendo esta, el
        # video vigila si arrancó.
        a_la_vista["raiz"] = page.controls[0]

    # ==========================================================
    # PANTALLA 4: HORA DE LA COMIDA
    # ==========================================================
    def nombre_momento_actual():
        # Nombre del momento del día que se está cargando ahora mismo:
        # una de las 4 comidas principales, o la etiqueta del bloque de
        # snacks activo (entre comidas, o el cierre del final del día).
        if estado["_contexto_snack"] is not None:
            return ETIQUETAS_SNACK[estado["_contexto_snack"]]
        if estado["indice_comida"] < len(COMIDAS_DEL_DIA):
            return COMIDAS_DEL_DIA[estado["indice_comida"]]
        return ETIQUETAS_SNACK["final"]

    def avanzar_comida():
        if estado["_contexto_snack"] is not None:
            # Cerró un snack: guarda en snacks_pendientes y pregunta si hubo más.
            ctx = estado["_contexto_snack"]
            snk = estado["_snacks_en_bloque"]
            bloque = estado["snacks_pendientes"][ctx]
            datos_snack = {"hora": estado["hora_ingresada"] or None, "items": list(estado["items_temporales"])}
            if snk < len(bloque):
                bloque[snk] = datos_snack
            else:
                bloque.append(datos_snack)
            estado["_snacks_en_bloque"] += 1
            estado["items_temporales"] = []
            avanzar_o_adelantar(mostrar_pregunta_snack)
            return

        # Cerró una comida principal: guarda items (tuvo/hora ya seteados en
        # mostrar_pregunta_hora) y avanza a la próxima comida o bloque de snacks.
        idx = estado["indice_comida"]
        estado["comidas"][idx]["items"] = estado["items_temporales"]
        estado["items_temporales"] = []

        # Los snacks se preguntan una sola vez, al final de las 4 comidas
        # principales (antes se preguntaba también entre desayuno/almuerzo
        # y entre merienda/cena).
        es_la_ultima = idx == len(COMIDAS_DEL_DIA) - 1

        # Si la pantalla que sigue (la pregunta de la próxima comida, o la de
        # snacks) quedó guardada para adelante porque la persona volvió atrás
        # a corregir algo, se retoma desde ahí. Si lo guardado es otra cosa
        # (cambió la respuesta), no: ver avanzar_o_adelantar.
        if es_la_ultima:
            siguiente = (mostrar_pregunta_snack, (idx + 1, "final", 0))
        else:
            siguiente = (mostrar_pregunta_hora, (idx + 1, None, 0))
        if es_la_de_adelante(*siguiente):
            adelantar()
            return

        estado["indice_comida"] += 1
        if es_la_ultima:
            abrir_bloque_snack("final")
        else:
            ir_a(mostrar_pregunta_hora)

    def abrir_bloque_snack(contexto):
        estado["_contexto_snack"] = contexto
        estado["_snacks_en_bloque"] = 0
        ir_a(mostrar_pregunta_snack)

    def cerrar_bloque_snack():
        # Respondió "No" a la pregunta de snacks: seguimos con la próxima
        # comida principal, o cerramos la encuesta si era el bloque final.
        contexto = estado["_contexto_snack"]
        estado["_contexto_snack"] = None
        estado["_snacks_en_bloque"] = 0
        if contexto == "final":
            ir_a(enviar_datos_y_mostrar_agradecimiento)
        else:
            ir_a(mostrar_pregunta_hora)

    def volver_a_pregunta_inicial():
        # Guarda de seguridad de las pantallas de items/tamaño: si por
        # algún motivo no hay items cargados, volvemos a la pregunta
        # correspondiente (de una comida principal, o de snacks).
        if estado["_contexto_snack"] is not None or estado["indice_comida"] >= len(COMIDAS_DEL_DIA):
            mostrar_pregunta_snack()
        else:
            mostrar_pregunta_hora()

    def mostrar_pregunta_hora():
        # Guarda de seguridad: esta pantalla es solo para las 4 comidas
        # principales.
        if estado["indice_comida"] >= len(COMIDAS_DEL_DIA):
            mostrar_pregunta_snack()
            return

        estado["items_temporales"] = []
        comida_actual = COMIDAS_DEL_DIA[estado["indice_comida"]]
        inicio_pregunta = time.monotonic()
        verbo = VERBO_PASADO.get(comida_actual, f"tuviste {comida_actual.lower()}")

        titulo = ft.Text(
            f"¿Ayer {verbo}?",
            size=22, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER,
        )

        hora_sugerida = HORARIOS_SUGERIDOS.get(comida_actual)
        hora_inicial = estado["hora_ingresada"] or (hora_sugerida.strftime("%H:%M") if hora_sugerida else "")
        if hora_inicial:
            estado["hora_ingresada"] = hora_inicial

        campo_hora = ft.TextField(
            value=hora_inicial,
            read_only=True,
            width=ancho_campo(200),
            text_align=ft.TextAlign.CENTER,
            text_size=26,
            hint_text="--:--",
        )

        def cambio_hora(e):
            campo_hora.value = e.control.value.strftime("%H:%M")
            estado["hora_ingresada"] = campo_hora.value
            marcar_error(campo_hora, None)
            page.update()

        # entry_mode=INPUT: el reloj se abre directo en modo teclado, para
        # escribir la hora a mano, y trae el botoncito del relojito para
        # pasar a la esfera y elegirla ahí. Los dos modos en un solo control.
        reloj = ft.TimePicker(
            value=hora_sugerida,
            entry_mode=ft.TimePickerEntryMode.INPUT,
            confirm_text="Aceptar",
            cancel_text="Cancelar",
            help_text="Elegí la hora",
            hour_label_text="Hora",
            minute_label_text="Minutos",
            on_change=cambio_hora,
        )

        def abrir_reloj(e):
            reloj.open = True
            page.update()

        campo_hora.on_click = abrir_reloj

        def confirmar_hora(e):
            if not campo_hora.value:
                marcar_error(campo_hora, "Elegí una hora")
                page.update()
                return
            idx = estado["indice_comida"]
            estado["hora_ingresada"] = campo_hora.value
            estado["comidas"][idx]["tuvo"] = True
            estado["comidas"][idx]["hora"] = campo_hora.value
            avanzar_o_adelantar(mostrar_ingreso_items)

        boton_continuar = ft.ElevatedButton(
            "Continuar", on_click=confirmar_hora, width=ancho_campo(), height=50,
        )

        # Sección de hora: aparece solo después de tocar "Sí"
        seccion_hora = ft.Column([
            ft.Text("Alrededor de las...", size=15, color=ft.Colors.GREY_700),
            campo_hora,
            ft.Text("(tocá para escribirla o elegirla en el reloj)", size=12, color=ft.Colors.GREY_500),
            ft.Divider(height=12, color=ft.Colors.TRANSPARENT),
            boton_continuar,
        ], visible=False, spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER)

        def si_click(e):
            if toque_apurado(inicio_pregunta):
                return  # toque repetido de la pantalla anterior (ver toque_apurado)
            boton_si.visible = False
            boton_no.visible = False
            seccion_hora.visible = True
            page.update()

        def no_click(e):
            if toque_apurado(inicio_pregunta):
                return  # toque repetido de la pantalla anterior (ver toque_apurado)
            idx = estado["indice_comida"]
            estado["comidas"][idx]["tuvo"] = False
            estado["comidas"][idx]["hora"] = None
            avanzar_comida()

        boton_si = ft.ElevatedButton("Sí", on_click=si_click, width=ancho_campo() // 2 - 5, height=50)
        boton_no = ft.OutlinedButton("No", on_click=no_click, width=ancho_campo() // 2 - 5, height=50)
        esperar_antes_de_responder(boton_si, boton_no)

        pantalla(
            titulo,
            ft.Divider(height=20, color=ft.Colors.TRANSPARENT),
            ft.Row([boton_si, boton_no], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            seccion_hora,
            overlays=[reloj],
        )

    # ==========================================================
    # PANTALLA 5: INGRESO DE COMIDAS Y BEBIDAS
    # ==========================================================
    def mostrar_ingreso_items():
        momento = nombre_momento_actual()
        hora = estado["hora_ingresada"]

        if estado["_contexto_snack"] is not None:
            sufijo_hora = f" ({hora})" if hora else ""
            texto_titulo = f"Decinos qué comiste o tomaste en ese momento{sufijo_hora}."
        else:
            texto_titulo = f"Decinos todo lo que tuviste para {ARTICULO_COMIDA.get(momento, momento.lower())} ({hora})."
        titulo = ft.Text(texto_titulo, size=18, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)

        # Mismo ancho que las filas de los inputs de abajo: sin un ancho
        # fijo, el ft.Text(expand=True) de cada fila estira la lista a todo
        # el ancho de la tarjeta y queda desalineada (pegada a la izquierda)
        # respecto de los campos, que sí van con ancho_campo().
        lista_comida_ui = ft.Column(width=ancho_campo(), spacing=0)
        lista_bebida_ui = ft.Column(width=ancho_campo(), spacing=0)

        def actualizar_lista_ui():
            lista_comida_ui.controls.clear()
            lista_bebida_ui.controls.clear()
            for i, item in enumerate(estado["items_temporales"]):
                icono = emoji_para_item(item["nombre"], item["categoria"])
                texto_item = f"{icono} {item['nombre']}"
                if item.get("detalle"):
                    texto_item += f": {item['detalle']}"
                fila = ft.Row([
                    ft.Text(texto_item, expand=True),
                    ft.IconButton(ft.Icons.DELETE, on_click=lambda e, idx=i: eliminar_item(idx), icon_color=ft.Colors.RED)
                ])
                if item["categoria"] == "Comida":
                    lista_comida_ui.controls.append(fila)
                else:
                    lista_bebida_ui.controls.append(fila)
            page.update()

        def eliminar_item(index):
            estado["items_temporales"].pop(index)
            actualizar_lista_ui()

        input_comida_detalle = ft.TextField(
            label="¿Qué comiste?",
            hint_text="Describí en detalle lo que comiste",
            width=ancho_campo(220),
            expand=True,
            multiline=True,
            min_lines=1,
            max_lines=3,
        )
        input_bebida_detalle = ft.TextField(
            label="¿Qué tomaste?",
            hint_text="Describí en detalle lo que tomaste",
            width=ancho_campo(220),
            expand=True,
            multiline=True,
            min_lines=1,
            max_lines=3,
        )

        def _agregar_item(input_campo, categoria):
            texto = (input_campo.value or "").strip()
            if not texto:
                return True
            estado["items_temporales"].append({"nombre": texto, "categoria": categoria, "detalle": None})
            input_campo.value = ""
            actualizar_lista_ui()
            return True

        def agregar_comida(e):
            _agregar_item(input_comida_detalle, "Comida")

        def agregar_bebida(e):
            _agregar_item(input_bebida_detalle, "Bebida")

        def continuar(e):
            _agregar_item(input_comida_detalle, "Comida")
            _agregar_item(input_bebida_detalle, "Bebida")

            if len(estado["items_temporales"]) > 0:
                avanzar_o_adelantar(mostrar_tamano_item)
            else:
                avanzar_comida()

        boton_continuar = ft.ElevatedButton("Continuar", on_click=continuar, width=ancho_campo(), height=50)

        pantalla(
            titulo,
            ft.Text("Comida", weight=ft.FontWeight.BOLD),
            lista_comida_ui,
            ft.Row([input_comida_detalle, ft.IconButton(icon=ft.Icons.ADD_CIRCLE, icon_color=ft.Colors.BLUE, tooltip="Agregar", on_click=agregar_comida)], width=ancho_campo()),
            ft.Divider(color=ft.Colors.TRANSPARENT),
            ft.Text("Bebida", weight=ft.FontWeight.BOLD),
            lista_bebida_ui,
            ft.Row([input_bebida_detalle, ft.IconButton(icon=ft.Icons.ADD_CIRCLE, icon_color=ft.Colors.BLUE, tooltip="Agregar", on_click=agregar_bebida)], width=ancho_campo()),
            ft.Divider(color=ft.Colors.TRANSPARENT),
            boton_continuar,
        )

    # ==========================================================
    # PANTALLA 7: TAMAÑO DE LA PORCIÓN (GRILLA ÚNICA POR ITEM)
    # ==========================================================
    def mostrar_tamano_item():
        if not estado["items_temporales"]:
            volver_a_pregunta_inicial()
            return

        chips_por_item = {}   # idx -> {opcion -> Container}
        error_por_item = {}   # idx -> Text

        def actualizar_chips(idx):
            seleccionado = estado["items_temporales"][idx].get("_tamano")
            for opcion, chip in chips_por_item[idx].items():
                activo = opcion == seleccionado
                chip.bgcolor = ft.Colors.BLUE_700 if activo else ft.Colors.GREY_300
                chip.content.color = ft.Colors.WHITE if activo else ft.Colors.BLACK
            if seleccionado:
                error_por_item[idx].value = ""
            page.update()

        def on_chip_click(e, idx, opcion):
            estado["items_temporales"][idx]["_tamano"] = opcion
            actualizar_chips(idx)

        # Cada ítem va en una columna del mismo ancho y con todo centrado.
        # Sin un ancho fijo, cada bloque se adapta al largo del nombre del
        # ítem y el conjunto queda desparejo y corrido a un costado.
        filas_items = []
        for i, item in enumerate(estado["items_temporales"]):
            icono = emoji_para_item(item["nombre"], item["categoria"])
            label = ft.Text(
                f"{icono} {item['nombre']}",
                size=15, text_align=ft.TextAlign.CENTER,
            )

            chips_item = {}
            chips_fila = []
            for opcion in TAMANOS_PORCION:
                activo = item.get("_tamano") == opcion
                chip = ft.Container(
                    content=ft.Text(opcion, size=13, color=ft.Colors.WHITE if activo else ft.Colors.BLACK),
                    bgcolor=ft.Colors.BLUE_700 if activo else ft.Colors.GREY_300,
                    border_radius=20,
                    padding=ft.padding.symmetric(horizontal=14, vertical=8),
                    on_click=lambda e, idx=i, op=opcion: on_chip_click(e, idx, op),
                )
                chips_item[opcion] = chip
                chips_fila.append(chip)
            chips_por_item[i] = chips_item

            error_text = ft.Text("", color=ft.Colors.RED_700, size=12, text_align=ft.TextAlign.CENTER)
            error_por_item[i] = error_text

            filas_items.append(ft.Column(
                [
                    label,
                    ft.Row(chips_fila, spacing=8, alignment=ft.MainAxisAlignment.CENTER),
                    error_text,
                ],
                spacing=6,
                width=ancho_campo(),
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ))

            if i < len(estado["items_temporales"]) - 1:
                # El separador también con el mismo ancho, para que no cruce
                # toda la tarjeta y quede más ancho que los ítems.
                filas_items.append(ft.Container(content=ft.Divider(), width=ancho_campo()))

        def guardar_todos(e):
            falta_alguno = False
            for i, item in enumerate(estado["items_temporales"]):
                if not item.get("_tamano"):
                    error_por_item[i].value = "Elegí una opción"
                    falta_alguno = True
            if falta_alguno:
                page.update()
                return
            avanzar_comida()

        boton_guardar = ft.ElevatedButton("Guardar", on_click=guardar_todos, width=ancho_campo(), height=50)

        titulo = ft.Text(
            "¿Cuál fue el tamaño de cada porción?",
            size=18, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER,
        )

        pantalla(titulo, ft.Divider(color=ft.Colors.TRANSPARENT), *filas_items, ft.Divider(color=ft.Colors.TRANSPARENT), boton_guardar)

    # ==========================================================
    # PANTALLA 7.5: SNACKING (ENTRE COMIDAS Y AL FINAL DEL DÍA)
    # ----------------------------------------------------------
    # La encuesta pregunta por snacks en tres momentos: entre desayuno y
    # almuerzo, entre merienda y cena, y un cierre general al final del
    # día. En cada bloque se pueden cargar varios snacks, cada uno con su
    # propia hora (a diferencia de las comidas principales, acá la hora
    # se pregunta una vez por cada snack).
    # ==========================================================
    def mostrar_pregunta_snack():
        # Guarda de seguridad: si se llega acá sin un bloque abierto (ej.
        # al reanudar una encuesta con las 4 comidas ya respondidas),
        # usamos el bloque de cierre del final del día.
        if estado["_contexto_snack"] is None:
            estado["_contexto_snack"] = "final"
            estado["_snacks_en_bloque"] = 0

        # Cada vez que se pasa por acá es el punto de partida de un snack
        # nuevo (o el cierre del bloque): si había una hora tildada a
        # medias para un snack anterior que se abandonó, la descartamos.
        estado["_hora_snack_temp"] = None

        ya_cargo_snack = estado["_snacks_en_bloque"] > 0
        texto_pregunta = (
            "¿Comiste o tomaste algo más fuera de las comidas?"
            if ya_cargo_snack
            else "Ayer, ¿comiste o tomaste algo fuera de las comidas?"
        )

        titulo = ft.Text(texto_pregunta, size=20, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)
        subtitulo = ft.Text(
            "Por ejemplo, una colación o un snack en cualquier momento del día."
            if not ya_cargo_snack
            else "Podés cargar todos los que quieras, uno por vez.",
            size=13, color=ft.Colors.GREY_600, text_align=ft.TextAlign.CENTER,
        )

        # Mismo formato que las comidas principales: dos botones al lado,
        # solo "Sí" y "No". Los dos ignoran el toque que llega apenas
        # aparece la pregunta (ver toque_apurado): acá un "No" de más es
        # todavía peor, porque termina el registro del día.
        aparecio = time.monotonic()

        def si_click(e):
            if toque_apurado(aparecio):
                return  # toque repetido de la pantalla anterior
            ir_a(mostrar_hora_snack)

        def no_click(e):
            if toque_apurado(aparecio):
                return  # toque repetido de la pantalla anterior
            cerrar_bloque_snack()

        boton_agregar = ft.ElevatedButton(
            "Sí", on_click=si_click,
            width=ancho_campo() // 2 - 5, height=50,
        )
        boton_terminar = ft.OutlinedButton(
            "No", on_click=no_click,
            width=ancho_campo() // 2 - 5, height=50,
        )
        esperar_antes_de_responder(boton_agregar, boton_terminar)

        pantalla(
            titulo,
            subtitulo,
            ft.Divider(height=20, color=ft.Colors.TRANSPARENT),
            ft.Row([boton_agregar, boton_terminar], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
        )

    def mostrar_hora_snack():
        # Si esta pantalla se vuelve a dibujar sin haber confirmado el
        # snack (ej. al rotar el celular), no pisamos una hora que la
        # persona ya había elegido con el reloj.
        hora_texto_inicial = estado.get("_hora_snack_temp") or ahora_argentina().strftime("%H:%M")
        hora_sugerida_snack = datetime.strptime(hora_texto_inicial, "%H:%M").time()

        titulo = ft.Text("¿A qué hora fue?", size=20, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)

        campo_hora = ft.TextField(
            value=hora_texto_inicial,
            read_only=True,
            width=ancho_campo(200),
            text_align=ft.TextAlign.CENTER,
            text_size=26,
        )

        def cambio_hora(e):
            campo_hora.value = e.control.value.strftime("%H:%M")
            estado["_hora_snack_temp"] = campo_hora.value
            page.update()

        # Igual que en las comidas principales: se abre en modo teclado para
        # escribirla, con el botoncito para pasar a la esfera del reloj.
        reloj = ft.TimePicker(
            value=hora_sugerida_snack,
            entry_mode=ft.TimePickerEntryMode.INPUT,
            confirm_text="Aceptar",
            cancel_text="Cancelar",
            help_text="Elegí la hora",
            hour_label_text="Hora",
            minute_label_text="Minutos",
            on_change=cambio_hora,
        )

        def abrir_reloj(e):
            reloj.open = True
            page.update()

        campo_hora.on_click = abrir_reloj

        def avanzar_con_hora(hora):
            estado["hora_ingresada"] = hora
            estado["_hora_snack_temp"] = None
            estado["items_temporales"] = []
            avanzar_o_adelantar(mostrar_ingreso_items)

        def continuar(e):
            avanzar_con_hora(campo_hora.value or "")

        def no_recuerdo(e):
            avanzar_con_hora("")

        boton_continuar = ft.ElevatedButton("Continuar", on_click=continuar, width=ancho_campo())
        boton_no_recuerdo = ft.OutlinedButton("No recuerdo la hora", on_click=no_recuerdo, width=ancho_campo())

        pantalla(
            titulo,
            campo_hora,
            ft.Text("(tocá para escribirla o elegirla en el reloj)", size=12, color=ft.Colors.GREY_500),
            ft.Divider(height=20, color=ft.Colors.TRANSPARENT),
            boton_continuar,
            boton_no_recuerdo,
            overlays=[reloj],
        )

    # ==========================================================
    # PANTALLA 8: ENVÍO A NUBE Y AGRADECIMIENTO
    # ==========================================================
    def marcar_usuario_completado_hoy():
        hoy = ahora_argentina().date().isoformat()
        nuevo_historico = estado["sesiones_historicas"] + 1
        # La primera carga marca el arranque de los DIAS_PARTICIPACION.
        es_primera_carga = not estado.get("fecha_primera_carga")

        if not estado["modo_local"]:
            datos = {"sesiones_historicas": nuevo_historico, "ultima_fecha_completado": hoy}
            if es_primera_carga:
                datos["fecha_primera_carga"] = hoy

            def _patch(cuerpo):
                return requests.patch(
                    f"{SUPABASE_USUARIOS_URL}?id=eq.{estado['usuario_id']}",
                    headers=HEADERS,
                    json=cuerpo,
                    timeout=10,
                )

            try:
                resp = _patch(datos)
                # Red de seguridad: si todavía no se corrió
                # supabase_agregar_fecha_primera_carga.sql, la columna no
                # existe y Supabase rechaza el PATCH entero. En ese caso
                # guardamos al menos el contador y la fecha del día, para no
                # perder la carga que la persona acaba de completar.
                if not resp.ok and "fecha_primera_carga" in datos and "fecha_primera_carga" in resp.text:
                    print("Falta la columna 'fecha_primera_carga' en usuarios: correr supabase_agregar_fecha_primera_carga.sql")
                    resp = _patch({k: v for k, v in datos.items() if k != "fecha_primera_carga"})
                if not resp.ok:
                    print(f"Error Supabase (actualizar usuario) [{resp.status_code}]: {resp.text}")
            except Exception as e:
                print("Error de red (actualizar usuario):", e)

        # Reflejamos el cambio localmente aunque el PATCH falle (o en modo
        # local directamente no haya PATCH), para no dejar la encuesta
        # habilitada de nuevo por un error de red pasajero.
        estado["sesiones_historicas"] = nuevo_historico
        estado["ultima_fecha_completado"] = hoy
        if es_primera_carga:
            estado["fecha_primera_carga"] = hoy

    def fila_del_dispositivo(fecha_str):
        """La fila que dice desde qué aparato se hizo el registro del día.

        Va en la misma tabla que las comidas, con tipo_registro "dispositivo"
        (no hubo que tocar la estructura de la base), y queda atada a la
        persona (usuario) y a su registro del día (la misma fecha que sus
        comidas):

          item_nombre     "celular", "tablet" o "computadora"
          item_categoria  el sistema (Android, iOS, Windows, macOS, Linux)
          item_detalle    el navegador, el tamaño de la pantalla y el "user
                          agent" completo, por si después hace falta
                          clasificar más fino

        La dirección IP NO se guarda: no hace falta y es un dato más sensible.
        """
        ancho, alto = page.width or 0, page.height or 0
        agente = page.client_user_agent or ""
        return {
            "usuario": estado["email"],
            "fecha": fecha_str,
            "momento_dia": "dispositivo",
            "hora_consumo": None,
            "item_nombre": tipo_de_aparato(page.platform, ancho, alto),
            "item_categoria": NOMBRES_DE_SISTEMA.get(page.platform, "desconocido"),
            "item_detalle": (
                f"navegador: {navegador_de(agente)} | pantalla: {int(ancho)}x{int(alto)} | agente: {agente}"
            ),
            "item_tamano": None,
            "tipo_registro": "dispositivo",
            "tuvo_comida": None,
            "tiempo_respuesta_seg": None,
        }

    def fila_de_la_duracion(fecha_str):
        """La fila que dice cuánto tardó la persona en hacer este registro.

        Va en la misma tabla que las comidas, con tipo_registro "duracion"
        (no hubo que tocar la estructura de la base), y queda atada a la
        persona (usuario) y a su registro del día (la misma fecha que sus
        comidas). Ver el CRONÓMETRO DEL REGISTRO DEL DÍA, más arriba.

          tiempo_respuesta_seg  segundos totales, desde que entró a la
                                encuesta (video incluido) hasta que la mandó
          item_nombre           "medido". Las cargas de antes del 01/12/2026
                                tienen en cambio una fila "estimado_..."
                                cargada aparte, porque ahí no se midió.
          item_categoria        fecha y hora en que empezó
          item_detalle          segundos en cada parte de la encuesta
          item_tamano           los mismos segundos totales pasados a
                                minutos, para leerlo de un vistazo

        Los segundos de cada comida van además en tiempo_respuesta_seg de
        su fila "comida_hora".
        """
        crono = estado.get("_crono")
        if not crono or crono["total"] is None:
            return None
        orden = ["Instrucciones"] + list(COMIDAS_DEL_DIA) + ["Snacks", "Otras pantallas"]
        partes = [
            f"{nombre}: {round(crono['tramos'][nombre], 1)} s"
            for nombre in orden
            if nombre in crono["tramos"]
        ]
        return {
            "usuario": estado["email"],
            "fecha": fecha_str,
            "momento_dia": "duracion",
            "hora_consumo": None,
            "item_nombre": "medido",
            "item_categoria": crono["inicio_reloj"],
            "item_detalle": " | ".join(partes),
            "item_tamano": f"{crono['total'] / 60:.1f} minutos",
            "tipo_registro": "duracion",
            "tuvo_comida": None,
            "tiempo_respuesta_seg": round(crono["total"], 1),
        }

    def enviar_datos_y_mostrar_agradecimiento():
        # Lo primero: parar el cronómetro, antes de la pantalla de
        # "Guardando..." (lo que tarde la red no es tiempo de la persona).
        parar_cronometro()
        texto_estado = ft.Text("Guardando tus respuestas...", size=15, color=ft.Colors.GREY_700)
        pantalla(
            ft.ProgressRing(width=48, height=48),
            texto_estado,
            mostrar_volver=False,
        )

        # Tarea del event loop, no un hilo aparte (ver _iniciar_latido): los
        # pedidos a Supabase van con asyncio.to_thread, y la pantalla se toca
        # solo desde acá.
        async def _enviar():
            ahora_str = ahora_argentina().strftime("%Y-%m-%dT%H:%M:%S")
            registros = []

            for i, comida in enumerate(COMIDAS_DEL_DIA):
                datos = estado["comidas"][i]
                if datos["tuvo"] is None:
                    continue
                registros.append({
                    "usuario": estado["email"],
                    "fecha": ahora_str,
                    "momento_dia": comida,
                    "hora_consumo": datos["hora"],
                    "item_nombre": None,
                    "item_categoria": None,
                    "item_detalle": None,
                    "item_tamano": None,
                    "tipo_registro": "comida_hora",
                    "tuvo_comida": datos["tuvo"],
                    # Segundos que pasó en las pantallas de esta comida.
                    "tiempo_respuesta_seg": segundos_del_tramo(comida),
                })
                for item in datos["items"]:
                    registros.append({
                        "usuario": estado["email"],
                        "fecha": ahora_str,
                        "momento_dia": comida,
                        "hora_consumo": datos["hora"],
                        "item_nombre": item["nombre"],
                        "item_categoria": item["categoria"],
                        "item_detalle": item.get("detalle") or None,
                        "item_tamano": item.get("_tamano"),
                        "tipo_registro": "item",
                        "tuvo_comida": True,
                        "tiempo_respuesta_seg": None,
                    })

            for ctx, bloques in estado["snacks_pendientes"].items():
                for bloque in bloques:
                    for item in bloque.get("items", []):
                        registros.append({
                            "usuario": estado["email"],
                            "fecha": ahora_str,
                            "momento_dia": ctx,
                            "hora_consumo": bloque.get("hora"),
                            "item_nombre": item["nombre"],
                            "item_categoria": item["categoria"],
                            "item_detalle": item.get("detalle") or None,
                            "item_tamano": item.get("_tamano"),
                            "tipo_registro": "item",
                            "tuvo_comida": True,
                            "tiempo_respuesta_seg": None,
                        })

            for reg in registros:
                exito, _ = await asyncio.to_thread(enviar_o_actualizar_registro, reg, None)
                if not exito:
                    texto_estado.value = "Hubo un problema al guardar. ¿Reintentamos?"
                    boton_reintentar = ft.ElevatedButton("Reintentar", on_click=lambda e: ir_a(enviar_datos_y_mostrar_agradecimiento))
                    pantalla(
                        ft.Icon(ft.Icons.ERROR_OUTLINE, color=ft.Colors.RED_700, size=60),
                        ft.Text("No se pudieron guardar tus respuestas.", size=18, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
                        ft.Text("Fijate que tengas conexión a internet y tocá 'Reintentar'.", size=14, color=ft.Colors.GREY_700, text_align=ft.TextAlign.CENTER),
                        boton_reintentar,
                        mostrar_volver=False,
                    )
                    return

            # Desde qué aparato se hizo este registro (ver fila_del_dispositivo).
            # Va aparte y sin frenar nada: si no se pudiera guardar, el registro
            # del día ya quedó completo y la persona sigue de largo igual.
            try:
                guardado, _ = await asyncio.to_thread(enviar_o_actualizar_registro, fila_del_dispositivo(ahora_str), None)
                if not guardado:
                    print("No se pudo guardar el aparato del registro (el registro sí quedó).")
            except Exception as error:
                print("Error al armar la fila del aparato (el registro sí quedó):", repr(error))

            # Cuánto tardó en hacer este registro (ver fila_de_la_duracion).
            # Igual que la del aparato: va aparte y sin frenar nada.
            try:
                fila_duracion = fila_de_la_duracion(ahora_str)
                if fila_duracion is not None:
                    guardado, _ = await asyncio.to_thread(enviar_o_actualizar_registro, fila_duracion, None)
                    if not guardado:
                        print("No se pudo guardar la duración del registro (el registro sí quedó).")
            except Exception as error:
                print("Error al armar la fila de la duración (el registro sí quedó):", repr(error))

            await asyncio.to_thread(marcar_usuario_completado_hoy)
            historial.clear()
            historial_adelante.clear()

            # Si esta fue la última carga, en vez de volver al menú va la
            # encuesta de cierre. marcar_usuario_completado_hoy() ya sumó
            # esta carga al contador, así que acá el número ya es el final.
            ultima_carga = estado["sesiones_historicas"] >= MAX_CARGAS

            pantalla(
                ft.Icon(ft.Icons.CHECK_CIRCLE, color=ft.Colors.GREEN, size=60),
                ft.Text("¡Muchas gracias!", size=24, weight=ft.FontWeight.BOLD),
                ft.Text(
                    "Queda una última encuesta y terminás..."
                    if ultima_carga
                    else "Volviendo al menú de inicio...",
                    size=14,
                    color=ft.Colors.GREY_700,
                ),
                mostrar_volver=False,
            )
            await asyncio.sleep(1.5)
            ir_a(mostrar_encuesta_cierre if ultima_carga else mostrar_dashboard)

        lanzar_tarea(_enviar)

    # Arranque de la app
    ir_a(mostrar_bienvenida)


# ==========================================================
# --- ARRANQUE ---
# ----------------------------------------------------------
# Local (tu compu): "python app.py" abre la ventana de escritorio, como
# siempre.
# Producción (Render): se define la variable de entorno FLET_WEB=1, y en
# ese caso este archivo expone "app" (una app ASGI) para que la sirva
# uvicorn con el comando: uvicorn app:app --host 0.0.0.0 --port $PORT
# ==========================================================
if os.environ.get("FLET_WEB", "").lower() in ("1", "true", "yes"):
    app = ft.app(target=main, assets_dir="assets", export_asgi_app=True)
else:
    ft.app(target=main, assets_dir="assets")