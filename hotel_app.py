# ===============================================================
#                      AZURE BAY HOTEL
# ===============================================================

# ÍNDICE (de arriba abajo):
#   PARTE 1 - Importaciones         -> Todas las librerías que usamos
#   PARTE 2 - Configuración         -> Configuraciín de datos de la base de datos (online, ayuda de IA), cuenta admin, habitaciones
#   PARTE 3 - Base de datos         -> Conexión (MySQL o SQLite) y la creación de las tablas
#   PARTE 4 - Funciones de la app   -> Contraseñas, usuarios, habitaciones y reservas
#   PARTE 5 - Estado de la sesión   -> Lo que Streamlit "recuerda" entre clics
#   PARTE 6 - Estilos               -> CSS (colores y diseño) - IA (Claude)
#   PARTE 7 - Pop-up de login       -> Iniciar sesión, registrarse o entrar como administrador
#   PARTE 8 - Calendario y reserva  -> Calendario de cada habitación y pop-up de reserva - IA (Claude)
#   PARTE 9 - Cabecera              -> Diseño de la barra de menú superior
#   PARTE 10 - Páginas              -> Páginas de Home, Rooms y Reservations (esta última, solo en el panel del manager)
#   PARTE 11 - Arranque             -> Decide qué se muestra en cada clic - IA (Claude)


# PARTE 1 - IMPORTACIONES

import base64  # Convierte la imagen de fondo a texto para poder usarla en el CSS (IA)
import calendar
import hashlib  # Calcula el hash (cifrado) de las contraseñas (IA)
import hmac  # Compara dos contraseñas de forma segura (IA)
import html  # Escapa textos para que no rompan el HTML
import os  # Variables de entorno y rutas de archivos
import re  # Expresiones regulares (para validar el email) (IA)
import sqlite3  # Base de datos local (un archivo) por si no hay MySQL
import time
from contextlib import contextmanager  # Permite escribir 'with db() as ...' (IA)
from datetime import date, datetime, timedelta

import streamlit as st
import streamlit.components.v1 as components  # Permite insertar un pequeño JavaScript (scroll) (IA)

try:
    import mysql.connector
except ImportError:  # Librería no instalada, de manera que se usa el modo local
    mysql = None


# PARTE 2 - CONFIGURACIÓN (IA - CLAUDE only to help connect with online database)

def cfg(name, default=""):
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.getenv(name, default)

# Datos para conectar con MySQL. Definido y guardado en el archivo "secrets.toml"
DB_HOST = cfg("DB_HOST", "localhost")
DB_PORT = int(cfg("DB_PORT", "3306"))
DB_USER = cfg("DB_USER", "root")
DB_PASSWORD = cfg("DB_PASSWORD", "")
DB_NAME = cfg("DB_NAME", "azure_bay_hotel")
DB_SSL_CA = cfg("DB_SSL_CA", "")
SQLITE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hotel_demo.db")

# Cuenta de administrador
ADMIN_USER = cfg("ADMIN_USER", "admin")
ADMIN_PASSWORD = cfg("ADMIN_PASSWORD", "admin123")

# Imagen página "Home" + Creación de habitaciones
HERO_IMAGE = "AzureTitle.png"

DEFAULT_ROOMS = [
    ("101", "Single", 70.0), ("102", "Single", 70.0), ("103", "Single", 70.0),
    ("104", "Single", 70.0), ("105", "Single", 70.0),
    ("201", "Double", 110.0),
    ("301", "Suite", 220.0),
]

ROOM_INFO = {
    "Single": ("🛏️", "Cozy and comfortable, ideal for one traveler."),
    "Double": ("🌅", "Spacious room with a balcony for two guests."),
    "Suite": ("👑", "Our finest room: space, privacy and the best views."),
}

st.set_page_config(page_title="Azure Bay Hotel", page_icon="🌊", layout="wide")


# PARTE 3 - BASE DE DATOS (IA - CLAUDE help to MySQL configuration)

def _mysql_args(with_db=True):
    args = dict(host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD)
    if DB_SSL_CA:
        args["ssl_ca"] = DB_SSL_CA
    if with_db:
        args["database"] = DB_NAME
    return args

@st.cache_resource  # Hace que se calcule una sola vez y no en cada clic
def get_backend():
    forced = cfg("DB_BACKEND")
    if forced in ("mysql", "sqlite"):
        return forced
    if mysql is not None:
        try:
            mysql.connector.connect(**_mysql_args(False), connection_timeout=3).close()
            return "mysql"
        except Exception:
            pass
    return "sqlite"

BACKEND = get_backend()  # Guardamos la decisión ('mysql' o 'sqlite') y se usa en el resto del código

INTEGRITY_ERRORS = (sqlite3.IntegrityError,) + ((mysql.connector.IntegrityError,) if mysql else ())

class _SqliteCursor:  # Hace que SQLite se use exactamente igual que MySQL (IA - Claude)

    def __init__(self, conn):
        self._cur = conn.cursor()

    def execute(self, query, params=()):
        self._cur.execute(query.replace("%s", "?"), params)

    def fetchone(self):
        row = self._cur.fetchone()
        return dict(row) if row else None

    def fetchall(self):
        return [dict(r) for r in self._cur.fetchall()]

    @property
    def rowcount(self):
        return self._cur.rowcount

    def close(self):
        self._cur.close()


class _SqliteConn:  # Hace que SQLite se use exactamente igual que MySQL (IA - Claude)

    def __init__(self):
        self._conn = sqlite3.connect(SQLITE_FILE)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

    def cursor(self, dictionary=True):
        return _SqliteCursor(self._conn)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


# Conectamos con la base de datos
def get_conn(with_db=True):
    if BACKEND == "sqlite":
        return _SqliteConn()
    return mysql.connector.connect(**_mysql_args(with_db))


@contextmanager  # (IA - Claude)
def db():
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        yield conn, cur
    finally:
        cur.close()
        conn.close()


# Tablas de la base de datos (MySQL y SQLITE):
MYSQL_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(100) NOT NULL,
        email VARCHAR(150) NOT NULL UNIQUE,
        password_hash VARCHAR(255) NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS admins (
        id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(50) NOT NULL UNIQUE,
        password_hash VARCHAR(255) NOT NULL
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS rooms (
        id INT AUTO_INCREMENT PRIMARY KEY,
        number VARCHAR(10) NOT NULL UNIQUE,
        type VARCHAR(20) NOT NULL,
        price DECIMAL(8,2) NOT NULL,
        status ENUM('available','reserved') NOT NULL DEFAULT 'available',
        active TINYINT(1) NOT NULL DEFAULT 1
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS reservations (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        room_id INT NOT NULL,
        check_in DATE NOT NULL,
        check_out DATE NOT NULL,
        total DECIMAL(10,2) NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (room_id) REFERENCES rooms(id)
    ) ENGINE=InnoDB""",
]

SQLITE_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS admins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS rooms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        number TEXT NOT NULL UNIQUE,
        type TEXT NOT NULL,
        price REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'available',
        active INTEGER NOT NULL DEFAULT 1
    )""",
    """CREATE TABLE IF NOT EXISTS reservations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id),
        room_id INTEGER NOT NULL REFERENCES rooms(id),
        check_in TEXT NOT NULL,
        check_out TEXT NOT NULL,
        total REAL NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""",
]

# Crea la base de datos, las tablas, las 7 habitaciones y la cuenta admin (solo si no existen) (IA - Claude)
@st.cache_resource
def init_db(backend):
    if backend == "mysql":
        try:
            server = get_conn(with_db=False)
            cur = server.cursor()
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            cur.close()
            server.close()
        except Exception:
            pass
    schema = MYSQL_SCHEMA if backend == "mysql" else SQLITE_SCHEMA
    with db() as (conn, cur):
        for statement in schema:
            cur.execute(statement)
        cur.execute("SELECT COUNT(*) AS n FROM rooms")
        if cur.fetchone()["n"] == 0:
            for number, room_type, price in DEFAULT_ROOMS:
                cur.execute("INSERT INTO rooms (number, type, price) VALUES (%s, %s, %s)",
                            (number, room_type, price))
        cur.execute("SELECT COUNT(*) AS n FROM admins")
        if cur.fetchone()["n"] == 0:
            cur.execute("INSERT INTO admins (username, password_hash) VALUES (%s, %s)",
                        (ADMIN_USER, hash_password(ADMIN_PASSWORD)))
        conn.commit()
    return True


# PARTE 4 - FUNCIONES DE LA APP (contraseñas, usuarios, habitaciones y reservas)

# Convierte la contraseña en un 'hash' usando una sal (valor aleatorio). Eso es lo que se guarda en la base de datos.
def hash_password(password, salt=None):  # Learned through AI (really useful for the future)
    salt = salt or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()
    return f"{salt}${digest}"

# Comprueba una contraseña: repite el hash con la misma sal y lo compara con el guardado.
def verify_password(password, stored):
    salt = stored.split("$")[0]
    return hmac.compare_digest(hash_password(password, salt), stored)

# USUARIOS: Sign up
def create_user(name, email, password):
    try:
        with db() as (conn, cur):
            cur.execute("INSERT INTO users (name, email, password_hash) VALUES (%s, %s, %s)",
                        (name, email, hash_password(password)))
            conn.commit()
        return None
    except INTEGRITY_ERRORS:
        return "That email is already registered."

# Login users (busca el email y verifica la contraseña. Devuelve un diccionario con sus datos, o None.)
def authenticate(email, password):
    with db() as (_, cur):
        cur.execute("SELECT id, name, email, password_hash FROM users WHERE email = %s", (email,))
        row = cur.fetchone()
    if row and verify_password(password, row["password_hash"]):
        return {"id": row["id"], "name": row["name"], "email": row["email"], "role": "user"}
    return None

# Login manager
def authenticate_admin(username, password):
    with db() as (_, cur):
        cur.execute("SELECT id, username, password_hash FROM admins WHERE username = %s", (username,))
        row = cur.fetchone()
    if row and verify_password(password, row["password_hash"]):
        return {"id": row["id"], "name": row["username"], "email": "", "role": "admin"}
    return None

def cancel_reservation(reservation_id):
    with db() as (conn, cur):
        cur.execute("DELETE FROM reservations WHERE id = %s", (reservation_id,))
        deleted = cur.rowcount > 0
        conn.commit()
    return deleted

# Convierte lo que devuelve la base de datos (texto o fecha) en un objeto date de Python (IA - Claude)
def _to_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])

# Lee TODAS las reservas (une las tablas reservations, rooms y users) para el panel del manager (IA - Claude)
def fetch_reservations():
    with db() as (_, cur):
        cur.execute("""
            SELECT res.id, rm.number, rm.type, u.name AS guest, u.email,
                   res.check_in, res.check_out, res.total, res.created_at
            FROM reservations res
            JOIN rooms rm ON rm.id = res.room_id
            JOIN users u ON u.id = res.user_id
            ORDER BY res.check_in, rm.number""")
        rows = cur.fetchall()
    for r in rows:
        r["check_in"] = _to_date(r["check_in"])
        r["check_out"] = _to_date(r["check_out"])
        r["total"] = float(r["total"])
        r["created_at"] = str(r["created_at"])[:16]
    return rows

# HABITACIONES
# 1. Convierte el precio (que puede venir como Decimal) en un número normal (float)
def _clean_rooms(rooms):
    for room in rooms:
        room["price"] = float(room["price"])
    return rooms

# 2. Devuelve todas las habitaciones, sin mirar fechas
def fetch_rooms():
    with db() as (_, cur):
        cur.execute("SELECT id, number, type, price FROM rooms WHERE active = 1 ORDER BY number")
        return _clean_rooms(cur.fetchall())

# 3. Devuelve SOLO las habitaciones libres en las fechas que eligió el usuario
def fetch_available_rooms(check_in, check_out):
    with db() as (_, cur):
        cur.execute("""
            SELECT id, number, type, price FROM rooms
            WHERE active = 1 AND NOT EXISTS (
                SELECT 1 FROM reservations x
                WHERE x.room_id = rooms.id AND x.check_in < %s AND x.check_out > %s)
            ORDER BY number""", (check_out.isoformat(), check_in.isoformat()))
        return _clean_rooms(cur.fetchall())

# 4. Fechas ya reservadas de UNA habitación (para pintar su calendario).
def fetch_room_bookings(room_id):
    with db() as (_, cur):
        cur.execute("SELECT check_in, check_out FROM reservations "
                    "WHERE room_id = %s AND check_out > %s ORDER BY check_in",
                    (room_id, date.today().isoformat()))
        rows = cur.fetchall()
    return [(_to_date(r["check_in"]), _to_date(r["check_out"])) for r in rows]

# 5. Guarda una reserva si las fechas siguen libres. Devuelve el total, o None si alguien se adelantó.
def reserve_room(user_id, room_id, check_in, check_out):
    with db() as (conn, cur):
        lock = " FOR UPDATE" if BACKEND == "mysql" else ""
        cur.execute("SELECT price FROM rooms WHERE id = %s AND active = 1" + lock, (room_id,))
        room = cur.fetchone()
        if not room:
            conn.rollback()
            return None
        cur.execute("SELECT COUNT(*) AS n FROM reservations "
                    "WHERE room_id = %s AND check_in < %s AND check_out > %s",
                    (room_id, check_out.isoformat(), check_in.isoformat()))
        if cur.fetchone()["n"] > 0:
            conn.rollback()
            return None
        total = float(room["price"]) * (check_out - check_in).days
        cur.execute("INSERT INTO reservations (user_id, room_id, check_in, check_out, total) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (user_id, room_id, check_in.isoformat(), check_out.isoformat(), total))
        conn.commit()
        return total


# PARTE 5 - ESTADO DE LA SESIÓN (lo que Streamlit recuerda entre clics)

st.session_state.setdefault("page", "Home")
st.session_state.setdefault("user", None)
st.session_state.setdefault("auth_shown", False)
st.session_state.setdefault("scroll_to", None)
st.session_state.setdefault("cal_month", (date.today().year, date.today().month))

# Cambia de página. Se usa como on_click de los botones del menú
def go_to(page, anchor=None):
    st.session_state.page = page
    st.session_state.scroll_to = anchor

# Cierra la sesión: borra el usuario y vuelve al Home
def logout():
    st.session_state.user = None
    st.session_state.auth_shown = False
    st.session_state.page = "Home"

# Avanza (+1) o retrocede (-1) un mes en el calendario del manager
def shift_month(delta):
    year, month = st.session_state.cal_month
    index = year * 12 + (month - 1) + delta
    st.session_state.cal_month = (index // 12, index % 12 + 1)


# PARTE 6 - ESTILOS (IA - Claude)

BASE_CSS = """
<style>
:root { --blue:#1E5AA8; --blue-dark:#0B2A55; --blue-soft:#EAF2FF; --line:#D6E4F7; }
.stApp { background:#F5F9FF; }
h1,h2,h3,h4,p,label,li { color:var(--blue-dark); }
header[data-testid="stHeader"], #MainMenu, footer { display:none; visibility:hidden; }
.block-container { max-width:1150px; padding-top:6rem; padding-bottom:2rem; }

/* ---------- Barra superior ---------- */
.st-key-topbar {
    position:fixed; top:0; left:0; right:0; z-index:1000; box-sizing:border-box;
    background:#FFFFFF; border-bottom:1px solid var(--line);
    box-shadow:0 2px 12px rgba(11,42,85,.08);
    padding:.7rem max(1rem, calc(50% - 575px));
}
.st-key-topbar [data-testid="stHorizontalBlock"] { align-items:center; flex-wrap:nowrap !important; gap:.5rem; }
/* La columna del nombre mide lo que mide el texto; el resto se reparte el espacio sobrante */
.st-key-topbar [data-testid="stColumn"], .st-key-topbar [data-testid="column"] {
    flex:1 1 0 !important; width:auto !important; min-width:0 !important; }
.st-key-topbar [data-testid="stColumn"]:first-child, .st-key-topbar [data-testid="column"]:first-child {
    flex:0 0 auto !important; padding-right:1rem; }
.st-key-topbar [data-testid="stColumn"] > div, .st-key-topbar [data-testid="column"] > div { justify-content:center; }
.st-key-topbar [data-testid="stElementContainer"], .st-key-topbar [data-testid="stButton"],
.st-key-topbar .stButton { width:100% !important; margin:0 !important; }
.brand { font-family:Georgia,serif; font-size:1.35rem; font-weight:700; letter-spacing:.12em; color:var(--blue-dark); white-space:nowrap; }
.brand span { color:var(--blue); font-weight:400; }
.st-key-topbar [data-testid="stMarkdownContainer"] { margin-bottom:0 !important; }
.user-chip { text-align:right; margin:0; font-size:.9rem; color:var(--blue-dark); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.st-key-topbar button {
    height:2.5rem; min-height:2.5rem; width:100%; padding:0 .6rem; white-space:nowrap;
    background:transparent !important; border:1px solid transparent !important;
    border-radius:999px; box-shadow:none !important;
}
.st-key-topbar button, .st-key-topbar button * { color:var(--blue-dark) !important; font-weight:600; }
.st-key-topbar button:hover { background:var(--blue-soft) !important; }
.st-key-logout button { border:1px solid var(--blue) !important; }

/* ---------- Botones normales ---------- */
.stButton > button { background:var(--blue); border:none; border-radius:10px; font-weight:600; }
.stButton > button p { color:#FFFFFF; }
.stButton > button:hover { background:var(--blue-dark); }
.stButton > button:disabled { background:#E6ECF5; }
.stButton > button:disabled p { color:#5B6B82; }

/* ---------- Secciones ---------- */
.hero { border-radius:18px; padding:5.5rem 2rem; text-align:center;
        background:linear-gradient(135deg,#0B2A55,#1E5AA8 60%,#4C8DDB); background-size:cover; background-position:center; }
.hero-title { font-family:Georgia,serif; font-size:3.2rem; letter-spacing:.18em; color:#FFFFFF; margin:0 0 .8rem; }
.hero-text { max-width:640px; margin:0 auto; font-size:1.1rem; color:#EAF2FF; }
.section-title { text-align:center; font-family:Georgia,serif; letter-spacing:.18em; font-size:2rem;
                 color:var(--blue-dark); margin:3.5rem 0 .3rem; scroll-margin-top:6rem; }
.section-sub { text-align:center; color:#4F6382; margin-bottom:1.6rem; }
.info-card { background:#FFFFFF; border:1px solid var(--line); border-radius:14px; padding:1.6rem;
             box-shadow:0 4px 14px rgba(11,42,85,.06); }
.info-card h3 { margin:0 0 .5rem; color:var(--blue); }
.info-card p { margin:0; line-height:1.6; }
.info-card ul { margin:.3rem 0 0 1.1rem; padding:0; line-height:1.8; }
.chip-row { display:flex; gap:.8rem; justify-content:center; flex-wrap:wrap; margin:1.5rem 0 .5rem; }
.chip { background:#FFFFFF; border:1px solid var(--line); border-radius:999px; padding:.45rem 1.1rem;
        color:var(--blue-dark); font-weight:600; font-size:.95rem; }
.footer { text-align:center; color:#6B7A90; font-size:.85rem; margin-top:4rem; padding-top:1.2rem; border-top:1px solid var(--line); }

/* ---------- Tarjetas de habitación ---------- */
[class*="st-key-room_"] { background:#FFFFFF; border:1px solid var(--line); border-radius:14px; overflow:hidden;
                          padding-bottom:1rem; box-shadow:0 4px 14px rgba(11,42,85,.06); }
[class*="st-key-room_"] .stButton { padding:0 1rem; }
.room-banner { background:linear-gradient(135deg,#1E5AA8,#4C8DDB); padding:1.6rem; text-align:center; font-size:2.6rem; }
.room-body { padding:.9rem 1rem 0; }
.room-body h4 { margin:0; color:var(--blue-dark); }
.room-body p { margin:.2rem 0; color:#4F6382; font-size:.92rem; }
.room-price { font-size:1.3rem; font-weight:700; color:var(--blue); }
.badge { display:inline-block; padding:.15rem .7rem; border-radius:999px; font-size:.78rem; font-weight:700; }
.badge-ok { background:#E3F6EA; color:#17653A; }
.badge-no { background:#FDE8E8; color:#9B1C1C; }

/* ---------- Calendario ---------- */
.cal-title { text-align:center; font-family:Georgia,serif; font-size:1.4rem; font-weight:700; color:var(--blue-dark); padding-top:.3rem; }
.cal { width:100%; border-collapse:separate; border-spacing:6px; table-layout:fixed; }
.cal th { color:#4F6382; font-size:.8rem; font-weight:600; padding-bottom:.2rem; }
.cal td { background:#FFFFFF; border:1px solid var(--line); border-radius:10px; height:88px; vertical-align:top; padding:6px; }
.cal td.empty { background:transparent; border:none; }
.cal td.busy { background:#EAF2FF; border-color:#9DB9E0; }
.cal td.today { box-shadow:0 0 0 2px var(--blue); }
.cal-num { font-weight:700; font-size:.85rem; color:var(--blue-dark); }
.cal-chip { display:inline-block; background:var(--blue); color:#FFFFFF; border-radius:6px; padding:0 .4rem; font-size:.72rem; margin:2px 2px 0 0; cursor:default; }
.cal-legend { text-align:center; color:#6B7A90; font-size:.85rem; margin-top:.4rem; }
/* Calendario pequeño de cada habitación: los días reservados salen en rojo */
.cal.mini td { height:46px; padding:4px; }
.cal.mini td.busy { background:#FDE8E8; border-color:#E9A5A5; }
.cal.mini td.busy .cal-num { color:#9B1C1C; }
.db-badge { position:fixed; right:10px; bottom:8px; z-index:900; font-size:.66rem; color:#6B7A90; background:#FFFFFF;
            border:1px solid var(--line); border-radius:999px; padding:.05rem .55rem; }

@media (max-width:760px) {
    .brand { font-size:1rem; letter-spacing:.05em; }
    .brand span { display:none; }
    .user-chip { display:none; }
    .hero-title { font-size:2rem; }
    .st-key-topbar button { padding:0 .2rem; font-size:.75rem; }
}
</style>
"""

def inject_css(active_nav=None):
    css = BASE_CSS
    if active_nav is not None:
        # Todo en una línea y sin sangría: si no, Markdown lo muestra como texto
        sel = f".st-key-topbar .st-key-nav_{active_nav} button"
        css += (f"<style>{sel},{sel}:hover{{background:#1E5AA8 !important;}}"
                f"{sel},{sel} *{{color:#FFFFFF !important;}}</style>")
    st.markdown(css, unsafe_allow_html=True)


# Convierte la imagen de fondo (AzureTitle.png) en texto base64 para usarla en el CSS (IA - Claude)
@st.cache_data
def hero_background():
    if os.path.exists(HERO_IMAGE):
        with open(HERO_IMAGE, "rb") as f:
            data = base64.b64encode(f.read()).decode()
        return (f"background-image:linear-gradient(rgba(11,42,85,.55),rgba(11,42,85,.55)),"
                f"url(data:image/png;base64,{data});")
    return ""

# Ejecuta un pequeño JavaScript que baja la página hasta la sección con ese id (IA - Claude)
def scroll_to(anchor):
    components.html(
        f"<!--{time.time()}--><script>setTimeout(()=>{{const el=window.parent.document.getElementById('{anchor}');"
        "if(el){el.scrollIntoView({behavior:'smooth'});}},250);</script>", height=0)


# PARTE 7 - POP-UP DE LOGIN / SIGN UP

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

@st.dialog("Welcome to Azure Bay Hotel")  # st.dialog crea una ventana emergente (pop-up)

def auth_dialog():
    tab_login, tab_signup, tab_admin = st.tabs(["Log in", "Sign up", "Log in as admin"])
    # LOG IN (PESTAÑA 1)
    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Email address")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("LOG IN", use_container_width=True)
        if submitted:
            user = authenticate(email.strip().lower(), password)
            if user:
                st.session_state.user = user
                st.rerun()
            else:
                st.error("Incorrect email or password.")
    # SIGN UP (PESTAÑA 2)
    with tab_signup:
        with st.form("signup_form"):
            name = st.text_input("Your name")
            email = st.text_input("Email address", key="signup_email")
            password = st.text_input("Password (min. 6 characters)", type="password", key="signup_pw")
            confirm = st.text_input("Confirm password", type="password")
            submitted = st.form_submit_button("SIGN UP", use_container_width=True)
        if submitted:
            email = email.strip().lower()
            if not name.strip() or not email or not password:
                st.error("Please fill in all the fields.")
            elif not EMAIL_RE.match(email):
                st.error("Please enter a valid email address.")
            elif len(password) < 6:
                st.error("The password must have at least 6 characters.")
            elif password != confirm:
                st.error("The passwords do not match.")
            else:
                error = create_user(name.strip(), email, password)
                if error:
                    st.error(error)
                else:
                    st.success("Account created! Now go to the “Log in” tab to enter.")
    # ADMINISTRADOR (PESTAÑA 3)
    with tab_admin:
        with st.form("admin_form"):
            username = st.text_input("Admin username")
            password = st.text_input("Admin password", type="password", key="admin_pw")
            submitted = st.form_submit_button("LOG IN AS ADMIN", use_container_width=True)
        if submitted:
            admin = authenticate_admin(username.strip(), password)
            if admin:
                st.session_state.user = admin
                st.session_state.page = "Home"
                st.rerun()
            else:
                st.error("Incorrect admin credentials.")


# PARTE 8 - CALENDARIO DE UNA HABITACIÓN + POP-UP DE RESERVA

# Dibuja el calendario mensual de UNA habitación. Los días ya reservados salen en rojo (IA - Claude)
def render_room_calendar(room_id):  # Cada habitación guarda su propio mes en session_state
    key = f"cal_room_{room_id}"
    st.session_state.setdefault(key, (date.today().year, date.today().month))
    year, month = st.session_state[key]

    def move(delta):
        y, m = st.session_state[key]
        index = y * 12 + (m - 1) + delta
        st.session_state[key] = (index // 12, index % 12 + 1)

    c1, c2, c3 = st.columns([1, 3, 1])
    c1.button("◀", key=f"{key}_prev", on_click=move, args=(-1,), use_container_width=True)
    c2.markdown(f'<div class="cal-title">{calendar.month_name[month]} {year}</div>', unsafe_allow_html=True)
    c3.button("▶", key=f"{key}_next", on_click=move, args=(1,), use_container_width=True)

    blocked = set()
    for start, end in fetch_room_bookings(room_id):
        day = start
        while day < end:
            blocked.add(day)
            day += timedelta(days=1)

    today = date.today()

    # Construye la tabla HTML del calendario
    head = "".join(f"<th>{d}</th>" for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"))
    body = ""
    for week in calendar.Calendar(firstweekday=0).monthdayscalendar(year, month):
        body += "<tr>"
        for d in week:
            if d == 0:
                body += '<td class="empty"></td>'
                continue
            day = date(year, month, d)
            classes = ("busy " if day in blocked else "") + ("today" if day == today else "")
            body += f'<td class="{classes}"><div class="cal-num">{d}</div></td>'
        body += "</tr>"
    st.markdown(f'<table class="cal mini"><tr>{head}</tr>{body}</table>'
                '<div class="cal-legend">Red days are already booked.</div>', unsafe_allow_html=True)

@st.dialog("Room calendar")  # Pop-up que muestra el calendario de la habitación elegida
def room_calendar_dialog(room):
    st.markdown(f"**Room {room['number']} · {room['type']}**")
    render_room_calendar(room["id"])

@st.dialog("Reserve your room")  # Pop-up de confirmación
def reserve_dialog(room, check_in, check_out):
    nights = (check_out - check_in).days
    st.markdown(f"**Room {room['number']} · {room['type']}** — ${room['price']:.2f} per night")
    st.info(f"{check_in.isoformat()} → {check_out.isoformat()} · {nights} night(s) · "
            f"Total: ${nights * room['price']:.2f}")

    if st.button("CONFIRM RESERVATION", use_container_width=True):
        total = reserve_room(st.session_state.user["id"], room["id"], check_in, check_out)
        if total is None:
            st.error("Sorry, someone just booked this room for those dates. "
                     "Close this window and search again.")
        else:
            st.session_state.flash = (f"Booked! Room {room['number']} for {nights} night(s). "
                                      f"Total: ${total:.2f}")
            st.rerun()


# PARTE 9 - CABECERA (menú superior)

NAV = [("Home", "Home", None), ("Who we are", "Home", "who-we-are"), ("Rooms", "Rooms", None)]

NAV_ADMIN = NAV + [("Reservations", "Reservations", None)]

NAV_ACTIVE = {"Home": 0, "Rooms": 2, "Reservations": 3}


# Dibuja la barra superior fija: logo, botones del menú, nombre del usuario y botón Log out.
def render_header():
    user = st.session_state.user
    with st.container(key="topbar"):
        if user is None:
            st.markdown('<div class="brand">🌊 AZURE BAY <span>HOTEL</span></div>', unsafe_allow_html=True)
            return
        is_admin = user.get("role") == "admin"
        nav = NAV_ADMIN if is_admin else NAV
        cols = st.columns([2.6, 1, 1.4, 1] + ([1.5] if is_admin else []) + [1.9, 1.2])
        cols[0].markdown('<div class="brand">🌊 AZURE BAY <span>HOTEL</span></div>', unsafe_allow_html=True)
        for i, (label, page, anchor) in enumerate(nav):
            cols[1 + i].button(label, key=f"nav_{i}", on_click=go_to, args=(page, anchor))
        chip = "🛡️ Manager" if is_admin else f"👤 {html.escape(user['name'])}"
        cols[-2].markdown(f'<div class="user-chip">{chip}</div>', unsafe_allow_html=True)
        cols[-1].button("Log out", key="logout", on_click=logout)


# PARTE 10 - PÁGINAS (Home, Rooms y Reservations)

def page_home():
    # 1) HOME
    st.markdown(f"""
    <div class="hero" style="{hero_background()}">
        <div class="hero-title">AZURE BAY HOTEL</div>
        <div class="hero-text">Wake up to the sound of the waves, relax by the infinity pool and enjoy
        the sunset from your own balcony. Browse our rooms and book your stay in just a few clicks.</div>
    </div>""", unsafe_allow_html=True)

    # 2) WHO WE ARE
    st.markdown('<div class="section-title" id="who-we-are">WHO WE ARE</div>'
                '<div class="section-sub">Hospitality with a view of the bay</div>', unsafe_allow_html=True)
    col1, col2 = st.columns(2)
    col1.markdown("""<div class="info-card"><h3>Our mission</h3>
        <p>To provide an exceptional hotel experience built on comfort, personalized attention and
        genuine hospitality, making every guest feel valued from the moment they arrive.</p></div>""",
                  unsafe_allow_html=True)
    col2.markdown("""<div class="info-card"><h3>Our vision</h3>
        <p>To be recognized as the leading 5-star hotel on the coast, known for excellence in service,
        elegance and innovation, and for creating memories our guests carry with them.</p></div>""",
                  unsafe_allow_html=True)
    st.markdown("""<div class="chip-row">
        <span class="chip">🌊 Sea views and comfort</span><span class="chip">🤝 Personalized service</span>
        <span class="chip">🛏️ Single, Double and Suite</span><span class="chip">💲 Fair prices</span>
        <span class="chip">⚡ Easy booking</span></div>""", unsafe_allow_html=True)

    # 3) ROOMS
    st.markdown('<div class="section-title" id="rooms">ROOMS</div>'
                '<div class="section-sub">Choose the room that fits your stay</div>', unsafe_allow_html=True)
    rooms = fetch_rooms()
    cols = st.columns(len(ROOM_INFO))
    for col, (room_type, (icon, text)) in zip(cols, ROOM_INFO.items()):
        group = [r for r in rooms if r["type"] == room_type]
        if not group:
            continue
        col.markdown(f"""<div class="info-card" style="text-align:center">
            <div style="font-size:2.4rem">{icon}</div><h3>{room_type}</h3><p>{text}</p>
            <p style="margin-top:.8rem"><span class="room-price">from ${min(r['price'] for r in group):.0f}</span> / night</p>
            <p>{len(group)} room(s)</p></div>""", unsafe_allow_html=True)
    st.write("")
    _, mid, _ = st.columns([2, 1, 2])
    mid.button("BOOK NOW" if st.session_state.user.get("role") != "admin" else "VIEW ROOMS", key="home_book",
               on_click=go_to, args=("Rooms",), use_container_width=True)

    st.markdown('<div class="footer">© Azure Bay Hotel · All rights reserved</div>', unsafe_allow_html=True)


# Pop-up (Reservation canceling)
@st.dialog("Cancel reservation")
def cancel_dialog(res):
    st.markdown(f"Cancel the reservation of **{res['guest']}** for **Room {res['number']}** "
                f"({res['check_in'].isoformat()} → {res['check_out'].isoformat()})?")
    st.caption("The reservation will be deleted and those dates will be available again.")
    col1, col2 = st.columns(2)
    if col1.button("Yes, cancel it", key="confirm_cancel", use_container_width=True):
        if cancel_reservation(res["id"]):
            st.session_state.admin_flash = f"Reservation cancelled. Room {res['number']} is free again on those dates."
        st.rerun()
    if col2.button("Keep it", key="keep_reservation", use_container_width=True):
        st.rerun()


# Calendario general del manager: cada día muestra las habitaciones reservadas esa noche.
def render_calendar(reservations):
    """Calendario general del manager: todas las habitaciones reservadas cada día."""
    year, month = st.session_state.cal_month
    col1, col2, col3 = st.columns([1, 3, 1])
    col1.button("◀ Previous", key="cal_prev", on_click=shift_month, args=(-1,), use_container_width=True)
    col2.markdown(f'<div class="cal-title">{calendar.month_name[month]} {year}</div>', unsafe_allow_html=True)
    col3.button("Next ▶", key="cal_next", on_click=shift_month, args=(1,), use_container_width=True)

    # Noches ocupadas por día del mes (el día de check-out la habitación ya queda libre)
    busy = {}
    for r in reservations:
        day = r["check_in"]
        while day < r["check_out"]:
            if day.year == year and day.month == month:
                busy.setdefault(day.day, []).append(r)
            day += timedelta(days=1)

    today = date.today()
    head = "".join(f"<th>{d}</th>" for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"))
    body = ""
    for week in calendar.Calendar(firstweekday=0).monthdayscalendar(year, month):
        body += "<tr>"
        for d in week:
            if d == 0:
                body += '<td class="empty"></td>'
                continue
            classes = ("busy " if d in busy else "") + ("today" if date(year, month, d) == today else "")
            chips = "".join(
                f'<span class="cal-chip" title="{html.escape(r["guest"] + " · " + r["email"], quote=True)}">{r["number"]}</span>'
                for r in busy.get(d, []))
            body += f'<td class="{classes}"><div class="cal-num">{d}</div>{chips}</td>'
        body += "</tr>"
    st.markdown(f'<table class="cal"><tr>{head}</tr>{body}</table>'
                '<div class="cal-legend">Each blue tag is a reserved room for that night. '
                'Hover over it to see the guest.</div>', unsafe_allow_html=True)


# Panel del manager: cifras, tabla de reservas, cancelar una reserva y calendario general.
def page_admin():
    flash = st.session_state.pop("admin_flash", None)
    if flash:
        st.success(flash)
    st.markdown('<div class="section-title" style="margin-top:0">MANAGER PANEL</div>'
                '<div class="section-sub">Room occupancy and reservations</div>', unsafe_allow_html=True)
    rooms = fetch_rooms()
    reservations = fetch_reservations()
    today = date.today()

    # Habitaciones ocupadas esta noche (un conjunto: no se repiten)
    occupied = {r["number"] for r in reservations if r["check_in"] <= today < r["check_out"]}
    col1, col2, col3 = st.columns(3)
    col1.metric("Total rooms", len(rooms))
    col2.metric("Occupied tonight", len(occupied))
    col3.metric("Free tonight", len(rooms) - len(occupied))

    st.markdown('<div class="section-title" style="margin-top:2rem;font-size:1.5rem">RESERVED ROOMS</div>'
                '<div class="section-sub">Who reserved each room</div>', unsafe_allow_html=True)
    # Casilla para mostrar u ocultar las reservas que ya terminaron
    show_finished = st.checkbox("Show finished reservations", key="show_finished")
    # rows = filas de la tabla | shown = reservas visibles (para poder elegir cuál cancelar)
    rows, shown = [], []
    for r in reservations:
        if r["check_out"] <= today and not show_finished:
            continue
        shown.append(r)
        status = "Upcoming" if today < r["check_in"] else ("Current" if today < r["check_out"] else "Finished")
        rows.append({"Room": r["number"], "Type": r["type"], "Guest": r["guest"], "Email": r["email"],
                     "Check-in": r["check_in"], "Check-out": r["check_out"],
                     "Nights": (r["check_out"] - r["check_in"]).days, "Total": f"${r['total']:.2f}",
                     "Status": status, "Booked on": r["created_at"]})
    if rows:
        st.dataframe(rows, hide_index=True, use_container_width=True)
        by_id = {r["id"]: r for r in shown}
        choice = st.selectbox(
            "Select a reservation to cancel", options=list(by_id),
            format_func=lambda i: (f"Room {by_id[i]['number']} · {by_id[i]['guest']} · "
                                   f"{by_id[i]['check_in'].isoformat()} → {by_id[i]['check_out'].isoformat()}"))
        if st.button("CANCEL RESERVATION", key="cancel_btn"):
            cancel_dialog(by_id[choice])
    else:
        st.info("There are no active reservations yet.")

    st.markdown('<div class="section-title" style="margin-top:2.5rem;font-size:1.5rem">RESERVATION CALENDAR</div>'
                '<div class="section-sub">Reserved dates by room</div>', unsafe_allow_html=True)
    render_calendar(reservations)


# Página Rooms: el usuario elige las fechas y solo ve las habitaciones libres en ese rango.
# Aquí está la idea clave: la disponibilidad se calcula con las fechas, no con un estado fijo.
def page_rooms():
    is_admin = st.session_state.user.get("role") == "admin"
    flash = st.session_state.pop("flash", None)
    if flash:
        st.success(flash)
        st.balloons()

    st.markdown("""
    <div class="hero">
        <div class="hero-title">YOUR STAY BY THE BAY</div>
        <div class="hero-text">Sea views, an infinity pool and a balcony made for sunsets.
        Choose your dates and we will show you the rooms available.</div>
    </div>
    <div class="chip-row">
        <span class="chip">🌊 Sea views</span><span class="chip">🏊 Infinity pool</span>
        <span class="chip">🌇 Sunset balconies</span><span class="chip">🛎️ Personalized service</span>
    </div>""", unsafe_allow_html=True)

    # ----- 1) El usuario elige las fechas -----
    st.markdown('<div class="section-title" style="margin-top:2rem">YOUR DATES</div>'
                '<div class="section-sub">Pick your check-in and check-out</div>', unsafe_allow_html=True)
    today = date.today()
    st.session_state.setdefault("search_in", today)
    if st.session_state["search_in"] < today:
        st.session_state["search_in"] = today
    min_out = st.session_state["search_in"] + timedelta(days=1)
    st.session_state.setdefault("search_out", min_out)
    if st.session_state["search_out"] < min_out:
        st.session_state["search_out"] = min_out

    col1, col2 = st.columns(2)
    check_in = col1.date_input("Check-in", min_value=today, key="search_in")
    check_out = col2.date_input("Check-out", min_value=min_out, key="search_out")
    nights = (check_out - check_in).days

    # ----- 2) Solo salen las habitaciones libres en esas fechas -----
    rooms = fetch_available_rooms(check_in, check_out)
    total_rooms = len(fetch_rooms())
    st.markdown(f'<div class="section-title" id="rooms-list" style="margin-top:2rem">AVAILABLE ROOMS</div>'
                f'<div class="section-sub">{len(rooms)} of {total_rooms} rooms free for {nights} night(s)</div>',
                unsafe_allow_html=True)
    if not rooms:
        st.warning("No rooms are available on those dates. Try different dates.")
        return

    for start in range(0, len(rooms), 3):
        cols = st.columns(3)
        for col, room in zip(cols, rooms[start:start + 3]):
            icon, text = ROOM_INFO.get(room["type"], ("🛏️", ""))
            with col.container(key=f"room_{room['id']}"):
                st.markdown(f"""
                <div class="room-banner">{icon}</div>
                <div class="room-body">
                    <h4>Room {room['number']} · {room['type']}</h4>
                    <p>{text}</p>
                    <p><span class="room-price">${room['price']:.2f}</span> per night</p>
                </div>""", unsafe_allow_html=True)
                if not is_admin and st.button(f"Reserve · ${room['price'] * nights:.2f}",
                                              key=f"book_{room['id']}", use_container_width=True):
                    reserve_dialog(room, check_in, check_out)
                if st.button("📅 View calendar", key=f"cal_{room['id']}", use_container_width=True):
                    room_calendar_dialog(room)


# ---------------------------------------------------------------
# PARTE 11 · ARRANQUE (el código que se ejecuta en cada clic)
# ---------------------------------------------------------------
# Primero se prepara la base de datos. Si falla, se muestra el error y se detiene la app (st.stop).
try:
    init_db(BACKEND)
except Exception as e:
    inject_css()
    st.error(f"No se pudo preparar la base de datos ({BACKEND}): {e}")
    st.stop()

# Streamlit ejecuta este archivo de arriba abajo cada vez que el usuario hace clic.
# Aquí leemos la página actual, cargamos el CSS y dibujamos el menú.
page = st.session_state.page
inject_css(NAV_ACTIVE.get(page) if st.session_state.user else None)
render_header()

# Solo el manager ve de dónde salen los datos (pequeño, en una esquina)
user = st.session_state.user
if user and user.get("role") == "admin":
    label = "● Local mode (hotel_demo.db)" if BACKEND == "sqlite" else "● Cloud · MySQL"
    st.markdown(f'<div class="db-badge">{label}</div>', unsafe_allow_html=True)

# Sin sesión iniciada: pantalla de bienvenida + pop-up de login / sign up
if st.session_state.user is None:
    st.markdown(f"""
    <div class="hero" style="{hero_background()}">
        <div class="hero-title">AZURE BAY HOTEL</div>
        <div class="hero-text">Log in or create an account to explore our rooms and book your stay.</div>
    </div>""", unsafe_allow_html=True)
    st.write("")
    _, mid, _ = st.columns([2, 1, 2])
    if mid.button("Log in / Sign up", key="open_auth", use_container_width=True):
        auth_dialog()
    elif not st.session_state.auth_shown:
        st.session_state.auth_shown = True
        auth_dialog()
    st.stop()

# Con sesión iniciada
if page == "Home":
    page_home()
elif page == "Rooms":
    page_rooms()
elif page == "Reservations" and st.session_state.user.get("role") == "admin":
    page_admin()

# Si algún botón pidió bajar a una sección (por ejemplo 'Who we are'), se hace al final y se borra la petición
if st.session_state.scroll_to:
    scroll_to(st.session_state.scroll_to)
    st.session_state.scroll_to = None
