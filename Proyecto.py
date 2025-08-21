import streamlit as st
import gspread
from datetime import datetime
import pydeck as pdk

st.set_page_config(page_title="ReUse App", layout="wide")

@st.cache_resource
def get_gspread():
    client = gspread.service_account(filename="credenciales.json")
    sh = client.open("ReUseApp_DB")
    return sh

sh = get_gspread()

@st.cache_data(ttl=30)
def read_all_records(sheet_name):
    ws = sh.worksheet(sheet_name)
    return ws.get_all_records()

def invalidate_cache():
    st.cache_data.clear()

def ensure_column(ws_name, col_name):
    ws = sh.worksheet(ws_name)
    headers = ws.row_values(1)
    if col_name not in headers:
        ws.update_cell(1, len(headers) + 1, col_name)
        headers.append(col_name)
    return headers.index(col_name) + 1

def get_users():
    return read_all_records("usuarios")

def get_swaps(limit=30):
    rows = read_all_records("intercambios")
    rows.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return rows[:limit]

def get_store_items():
    return read_all_records("tienda")

def get_chats_for(chat_id, user, partner):
    rows = read_all_records("chats")
    mensajes = []
    for m in rows:
        if m.get("id_intercambio") == chat_id and m.get("usuario") in [user, partner] and m.get("destinatario") in [user, partner]:
            mensajes.append(m)
    return mensajes

def get_points(usuario):
    users = get_users()
    for u in users:
        if u.get("usuario") == usuario:
            try:
                return int(u.get("puntos") or 0)
            except Exception:
                return 0
    return 0

def update_points(usuario, puntos):
    ws = sh.worksheet("usuarios")
    data = ws.get_all_records()
    col_puntos = ensure_column("usuarios", "puntos")
    for i, row in enumerate(data, start=2):
        if row.get("usuario") == usuario:
            actual = row.get("puntos") or 0
            try:
                actual = int(actual)
            except Exception:
                actual = 0
            ws.update_cell(i, col_puntos, actual + puntos)
            break
    invalidate_cache()

def is_user_valid(usuario, contrasena):
    for r in get_users():
        if r.get("usuario") == usuario and r.get("contrasena") == contrasena:
            return True
    return False

def user_exists(usuario):
    return any(r.get("usuario") == usuario for r in get_users())

def is_logged_in(usuario):
    users = get_users()
    for u in users:
        if u.get("usuario") == usuario:
            return str(u.get("activo", "")).lower() == "si"
    return False

def set_logged_in(usuario):
    ws = sh.worksheet("usuarios")
    data = ws.get_all_records()
    col_activo = ensure_column("usuarios", "activo")
    for i, row in enumerate(data, start=2):
        if row.get("usuario") == usuario:
            ws.update_cell(i, col_activo, "si")
            break
    invalidate_cache()

def clear_logged_in(usuario):
    ws = sh.worksheet("usuarios")
    data = ws.get_all_records()
    headers = ws.row_values(1)
    if "activo" not in headers:
        return
    col_activo = headers.index("activo") + 1
    for i, row in enumerate(data, start=2):
        if row.get("usuario") == usuario:
            ws.update_cell(i, col_activo, "no")
            break
    invalidate_cache()

def categorize_item(nombre):
    n = (nombre or "").strip().lower()
    if "celular" in n or "iphone" in n or "teléfono" in n or "telefono" in n or "smartphone" in n:
        return "Celular", 30
    if "ropa" in n or "camiseta" in n or "pantalón" in n or "pantalon" in n or "chaqueta" in n:
        return "Ropa", 10
    if "libro" in n or "novela" in n or "texto" in n:
        return "Libro", 5
    if "computador" in n or "laptop" in n or "portátil" in n or "portatil" in n:
        return "Computador", 40
    if "botella" in n or "termo" in n:
        return "Botella", 5
    return "Otro", 5

def render_chat():
    if st.session_state.chat_id and st.session_state.chat_partner:
        with st.expander(f"Chat privado con {st.session_state.chat_partner}", expanded=True):
            mensajes = get_chats_for(st.session_state.chat_id, st.session_state.user, st.session_state.chat_partner)
            if not mensajes:
                st.write("Aún no hay mensajes.")
            else:
                for m in mensajes:
                    st.markdown(f"**{m.get('usuario')}:** {m.get('mensaje')}")
            nuevo_mensaje = st.text_input("Escribe tu mensaje", key=f"msg_input_{st.session_state.chat_id}")
            if st.button("Enviar", key=f"send_msg_{st.session_state.chat_id}"):
                if nuevo_mensaje.strip():
                    ws = sh.worksheet("chats")
                    ws.append_row([st.session_state.chat_id, st.session_state.user, nuevo_mensaje.strip(), datetime.utcnow().isoformat(), st.session_state.chat_partner])
                    invalidate_cache()
                    st.rerun()

if "user" not in st.session_state:
    st.session_state.user = None
if "chat_id" not in st.session_state:
    st.session_state.chat_id = None
if "chat_partner" not in st.session_state:
    st.session_state.chat_partner = None

with st.sidebar:
    st.title("ReUse App")
    if st.session_state.user:
        st.write("Sesión:", st.session_state.user)
        st.write("Puntos:", get_points(st.session_state.user))

if st.session_state.user is None:
    menu = st.sidebar.radio("Menu", ["Inicio", "Registro", "Login"], index=0)
    if menu == "Inicio":
        st.header("Bienvenido a ReUse")
        st.write("Intercambia objetos, gana puntos y encuentra puntos de reciclaje.")
    elif menu == "Registro":
        st.header("Registro")
        new_user = st.text_input("Crea tu usuario")
        new_pass = st.text_input("Crea tu contraseña", type="password")
        email = st.text_input("Correo electrónico")
        if st.button("Registrarse"):
            if not new_user or not new_pass or not email:
                st.error("Completa todos los campos.")
            elif user_exists(new_user):
                st.error("El usuario ya existe.")
            else:
                ws = sh.worksheet("usuarios")
                ensure_column("usuarios", "puntos")
                ensure_column("usuarios", "activo")
                ws.append_row([new_user, new_pass, email, 0, "no"])
                invalidate_cache()
                st.success("Registro exitoso. Ahora puedes iniciar sesión.")
    elif menu == "Login":
        st.header("Inicio de sesión")
        usuario = st.text_input("Usuario")
        contrasena = st.text_input("Contraseña", type="password")
        if st.button("Iniciar sesión"):
            if is_user_valid(usuario, contrasena):
                if is_logged_in(usuario):
                    st.error("Este usuario ya tiene una sesión activa en otro dispositivo.")
                else:
                    st.session_state.user = usuario
                    set_logged_in(usuario)
                    st.success(f"Bienvenido, {usuario}!")
                    st.rerun()
            else:
                st.error("Usuario o contraseña incorrectos.")
else:
    options = ["Panel", "Intercambios", "Mis Chats", "Tienda", "Puntos de reciclaje", "Salir"]
    opcion = st.sidebar.radio("Opciones", options, index=0)
    if opcion == "Panel":
        st.header(f"Panel de {st.session_state.user}")
        st.write("Accede a Intercambios, Mis Chats, Tienda y Puntos de reciclaje desde el menú.")
        st.write(f"Tus puntos actuales: {get_points(st.session_state.user)}")
    elif opcion == "Intercambios":
        st.header("Zona de Intercambio")
        ofrece = st.text_input("Objeto que ofreces (incluye especificaciones)")
        desea = st.text_input("Objeto que deseas")
        if st.button("Publicar intercambio"):
            if not ofrece or not desea:
                st.error("Completa ambos campos.")
            else:
                new_id = str(int(datetime.utcnow().timestamp() * 1000))
                ws = sh.worksheet("intercambios")
                ensure_column("intercambios", "confirm_user1")
                ensure_column("intercambios", "confirm_user2")
                ws.append_row([new_id, st.session_state.user, ofrece, desea, datetime.utcnow().isoformat(), "", ""])
                invalidate_cache()
                st.success("Intercambio publicado.")
                st.rerun()
        st.subheader("Publicaciones recientes")
        swaps = get_swaps(limit=30)
        if not swaps:
            st.write("Aún no hay publicaciones.")
        else:
            for r in swaps:
                rid = r.get("id")
                owner = r.get("usuario")
                ofrece_i = r.get("ofrece")
                desea_i = r.get("desea")
                st.markdown(f"**{owner} publicó:** ofrece *{ofrece_i}* y busca *{desea_i}*.")
                if owner != st.session_state.user:
                    if st.button(f"Chatear con {owner}", key=f"chat_{rid}"):
                        st.session_state.chat_id = rid
                        st.session_state.chat_partner = owner
                        st.sidebar.radio("Opciones", options, index=2)
                        st.rerun()
                else:
                    st.caption("Es tu publicación.")
                if st.session_state.user == owner or st.session_state.chat_partner == owner:
                    if st.button("Confirmar intercambio realizado", key=f"done_{rid}_{st.session_state.user}"):
                        ws = sh.worksheet("intercambios")
                        data = ws.get_all_records()
                        headers = ws.row_values(1)
                        c1_idx = headers.index("confirm_user1") + 1 if "confirm_user1" in headers else ensure_column("intercambios", "confirm_user1")
                        c2_idx = headers.index("confirm_user2") + 1 if "confirm_user2" in headers else ensure_column("intercambios", "confirm_user2")
                        for i, row in enumerate(data, start=2):
                            if row.get("id") == rid:
                                if not row.get("confirm_user1"):
                                    ws.update_cell(i, c1_idx, st.session_state.user)
                                elif not row.get("confirm_user2") and row.get("confirm_user1") != st.session_state.user:
                                    ws.update_cell(i, c2_idx, st.session_state.user)
                                    cat, pts = categorize_item(ofrece_i)
                                    user_a = row.get("confirm_user1")
                                    user_b = st.session_state.user
                                    update_points(user_a, pts)
                                    update_points(user_b, pts)
                                break
                        invalidate_cache()
                        st.success("Confirmación registrada.")
                        st.rerun()
    elif opcion == "Mis Chats":
        st.header("Tus conversaciones privadas")
        chats = read_all_records("chats")
        intercambios = read_all_records("intercambios")
        hilos = {}
        for c in chats:
            if c.get("usuario") == st.session_state.user or c.get("destinatario") == st.session_state.user:
                chat_id = c.get("id_intercambio")
                if chat_id not in hilos:
                    intercambio = next((i for i in intercambios if i.get("id") == chat_id), {})
                    hilos[chat_id] = intercambio
        if not hilos:
            st.write("No tienes conversaciones activas.")
        else:
            for hid, inter in hilos.items():
                owner = inter.get("usuario", "?")
                ofrece_i = inter.get("ofrece", "?")
                desea_i = inter.get("desea", "?")
                if st.button(f"Reabrir chat sobre {ofrece_i} ↔ {desea_i}", key=f"rechat_{hid}"):
                    partner = owner if owner != st.session_state.user else None
                    if partner is None:
                        for c in chats:
                            if c.get("id_intercambio") == hid and c.get("usuario") != st.session_state.user:
                                partner = c.get("usuario")
                                break
                    st.session_state.chat_id = hid
                    st.session_state.chat_partner = partner
                    st.rerun()
        render_chat()
    elif opcion == "Tienda":
        st.header("Tienda (canje por puntos)")
        puntos_actuales = get_points(st.session_state.user)
        st.write(f"Tus puntos: {puntos_actuales}")
        items = get_store_items()
        if not items:
            st.write("No hay productos configurados.")
        else:
            for it in items:
                producto = it.get("producto", "")
                costo = int(it.get("puntos", 0) or 0)
                cols = st.columns([3,1])
                cols[0].write(f"{producto} - {costo} puntos")
                if cols[1].button(f"Canjear {producto}", key=f"buy_{producto}"):
                    if puntos_actuales >= costo:
                        update_points(st.session_state.user, -costo)
                        st.success(f"Has canjeado {producto} por {costo} puntos.")
                        st.rerun()
                    else:
                        st.error("No tienes suficientes puntos.")
    elif opcion == "Puntos de reciclaje":
        st.header("Puntos de reciclaje en Copacabana, Antioquia")
        data = [
            {"name": "Corporación de Reciclaje de Copacabana", "lat": 6.3350, "lon": -75.4470},
            {"name": "Ecociudades (Asociación de Reciclaje)", "lat": 6.3335, "lon": -75.4485},
            {"name": "Proremet S.A.S. (Recuperación de materiales)", "lat": 6.3340, "lon": -75.4450},
            {"name": "La Recicladora Copacabana S.A.S.", "lat": 6.3325, "lon": -75.4460}
        ]
        layer = pdk.Layer("ScatterplotLayer", data, get_position="[lon, lat]", get_radius=80, pickable=True)
        view = pdk.ViewState(latitude=6.3340, longitude=-75.4470, zoom=15)
        deck = pdk.Deck(layers=[layer], initial_view_state=view, tooltip={"text": "{name}"})
        st.pydeck_chart(deck)
    elif opcion == "Salir":
        clear_logged_in(st.session_state.user)
        st.session_state.user = None
        st.session_state.chat_id = None
        st.session_state.chat_partner = None
        st.success("Sesión cerrada")
        st.rerun()
