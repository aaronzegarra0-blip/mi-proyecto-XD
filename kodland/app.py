from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import argparse
import json
import mimetypes
import os
import re
import threading
import unicodedata
import uuid
import webbrowser


ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
DATA_DIR = ROOT / "data"
PROGRESS_FILE = DATA_DIR / "progress.json"

ROOMS = [
    {
        "id": "vestibulo",
        "name": "Vestibulo del Reloj",
        "short": "Reloj",
        "asset": "/static/assets/vestibulo.svg",
        "mood": "El anden esta quieto, pero el reloj de bronce respira como si guardara una hora secreta.",
        "puzzle": "Tres agujas estan marcadas con simbolos: amanecer = 2, tarde = 4, luna = 3. La cerradura pide el orden del dia.",
        "prompt": "Codigo del reloj",
        "answer": ["243", "2 4 3", "dos cuatro tres"],
        "reward": "Fragmento A",
        "next": "biblioteca",
        "hints": [
            "No hay que sumar los numeros.",
            "Ordena los simbolos desde la manana hasta la noche.",
            "El codigo junta amanecer, tarde y luna: 2-4-3.",
        ],
        "success": "El reloj suelta una chispa dorada. Una puerta lateral se abre hacia la biblioteca.",
    },
    {
        "id": "biblioteca",
        "name": "Biblioteca de Sombras",
        "short": "Biblioteca",
        "asset": "/static/assets/biblioteca.svg",
        "mood": "Los libros no tienen polvo: tienen ceniza brillante. Cuatro lomos laten con luz propia.",
        "puzzle": "Los libros marcados son Rubi pagina 1, Amanecer pagina 2, Yunque pagina 3 y Origen pagina 4. Lee sus iniciales en orden.",
        "prompt": "Palabra escondida",
        "answer": ["rayo"],
        "reward": "Fragmento R",
        "next": "observatorio",
        "hints": [
            "Usa los numeros de pagina para ordenar los libros.",
            "Luego toma la primera letra de cada titulo.",
            "Rubi, Amanecer, Yunque, Origen forman RAYO.",
        ],
        "success": "Una linea de luz cruza la biblioteca y dibuja una escalera hasta el observatorio.",
    },
    {
        "id": "observatorio",
        "name": "Observatorio Hundido",
        "short": "Observatorio",
        "asset": "/static/assets/observatorio.svg",
        "mood": "El techo abierto muestra estrellas imposibles, como si el cielo estuviera debajo del suelo.",
        "puzzle": "El telescopio marca la coordenada 3-1-18-9-14-1. La nota dice: A = 1.",
        "prompt": "Nombre de la constelacion",
        "answer": ["carina"],
        "reward": "Fragmento C",
        "next": "laboratorio",
        "hints": [
            "Convierte cada numero a una letra del alfabeto.",
            "3 es C, 1 es A y 18 es R.",
            "La coordenada completa dice CARINA.",
        ],
        "success": "El telescopio enfoca una puerta bajo el suelo. Huele a metal caliente.",
    },
    {
        "id": "laboratorio",
        "name": "Laboratorio Violeta",
        "short": "Laboratorio",
        "asset": "/static/assets/laboratorio.svg",
        "mood": "Frascos suspendidos giran sobre la mesa. El aire vibra con electricidad azul y rojo intenso.",
        "puzzle": "La caja final solo acepta el color que nace al mezclar rubi con cobalto.",
        "prompt": "Color de la mezcla",
        "answer": ["violeta", "morado", "purpura", "purpura"],
        "reward": "Fragmento O",
        "next": "portal",
        "hints": [
            "Rubi representa rojo.",
            "Cobalto representa azul.",
            "Rojo y azul forman violeta.",
        ],
        "success": "La mezcla enciende un fusible. El portal central despierta al fondo de la estacion.",
    },
    {
        "id": "portal",
        "name": "Portal de Medianoche",
        "short": "Portal",
        "asset": "/static/assets/portal.svg",
        "mood": "Cuatro fragmentos flotan alrededor del arco. La salida existe, pero aun no recuerda su nombre.",
        "puzzle": "Lee las letras de tus fragmentos en el orden en que los ganaste.",
        "prompt": "Palabra final",
        "answer": ["arco"],
        "reward": "Salida abierta",
        "next": None,
        "hints": [
            "Mira el inventario, no las respuestas anteriores.",
            "Los fragmentos tienen letras.",
            "Fragmento A, R, C y O forman ARCO.",
        ],
        "success": "El portal se abre. La estacion deja de ser una trampa y se vuelve una salida.",
    },
]

ROOM_BY_ID = {room["id"]: room for room in ROOMS}
ROOM_ORDER = [room["id"] for room in ROOMS]
STORE_LOCK = threading.Lock()


def default_state():
    return {
        "current_room": "vestibulo",
        "unlocked": ["vestibulo"],
        "completed": [],
        "inventory": [],
        "hints": {},
        "escaped": False,
        "log": ["Despertaste en la Estacion de Medianoche."],
    }


def normalize(text):
    text = unicodedata.normalize("NFD", str(text).strip().lower())
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = re.sub(r"\s+", " ", text)
    return text


def load_store():
    DATA_DIR.mkdir(exist_ok=True)
    if not PROGRESS_FILE.exists():
        return {}
    try:
        return json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def save_store(store):
    DATA_DIR.mkdir(exist_ok=True)
    temp_file = PROGRESS_FILE.with_suffix(".tmp")
    temp_file.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_file.replace(PROGRESS_FILE)


def public_room(room):
    return {
        "id": room["id"],
        "name": room["name"],
        "short": room["short"],
        "asset": room["asset"],
        "mood": room["mood"],
        "puzzle": room["puzzle"],
        "prompt": room["prompt"],
        "reward": room["reward"],
        "next": room["next"],
        "hints": room["hints"],
    }


def public_state(state):
    state = dict(state)
    state["room_order"] = ROOM_ORDER
    return state


def get_session_id(headers):
    cookie_header = headers.get("Cookie", "")
    for cookie in cookie_header.split(";"):
        if "=" not in cookie:
            continue
        key, value = cookie.strip().split("=", 1)
        if key == "midnight_escape":
            return value
    return None


def json_body(handler):
    length = int(handler.headers.get("Content-Length", 0))
    if length == 0:
        return {}
    raw = handler.rfile.read(length).decode("utf-8")
    return json.loads(raw or "{}")


class EscapeRoomHandler(SimpleHTTPRequestHandler):
    server_version = "MidnightEscape/1.0"

    def log_message(self, format, *args):
        print("%s - - %s" % (self.address_string(), format % args))

    def ensure_session(self):
        session_id = get_session_id(self.headers)
        new_session = False
        with STORE_LOCK:
            store = load_store()
            if not session_id or session_id not in store:
                session_id = uuid.uuid4().hex
                store[session_id] = default_state()
                save_store(store)
                new_session = True
            state = store[session_id]
        return session_id, state, new_session

    def write_json(self, payload, status=HTTPStatus.OK, cookie=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if cookie:
            self.send_header("Set-Cookie", f"midnight_escape={cookie}; Path=/; SameSite=Lax")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/state":
            session_id, state, new_session = self.ensure_session()
            payload = {
                "state": public_state(state),
                "rooms": [public_room(room) for room in ROOMS],
            }
            self.write_json(payload, cookie=session_id if new_session else None)
            return

        if path == "/":
            self.serve_file(ROOT / "templates" / "index.html")
            return

        if path.startswith("/static/"):
            requested = (ROOT / path.lstrip("/")).resolve()
            if not str(requested).startswith(str(STATIC_DIR.resolve())):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self.serve_file(requested)
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        parsed = urlparse(self.path)
        route = parsed.path
        try:
            body = json_body(self)
        except json.JSONDecodeError:
            self.write_json({"error": "JSON invalido."}, HTTPStatus.BAD_REQUEST)
            return

        session_id, state, new_session = self.ensure_session()

        if route == "/api/current":
            self.handle_current(session_id, state, body, new_session)
            return
        if route == "/api/hint":
            self.handle_hint(session_id, state, body, new_session)
            return
        if route == "/api/answer":
            self.handle_answer(session_id, state, body, new_session)
            return
        if route == "/api/reset":
            self.handle_reset(session_id)
            return

        self.write_json({"error": "Ruta no encontrada."}, HTTPStatus.NOT_FOUND)

    def handle_current(self, session_id, state, body, new_session):
        room_id = body.get("roomId")
        if room_id not in state["unlocked"]:
            self.write_json({"error": "Esa sala aun esta cerrada."}, HTTPStatus.FORBIDDEN)
            return
        state["current_room"] = room_id
        self.persist_and_reply(session_id, state, {"state": public_state(state)}, new_session)

    def handle_hint(self, session_id, state, body, new_session):
        room_id = body.get("roomId")
        room = ROOM_BY_ID.get(room_id)
        if not room or room_id not in state["unlocked"]:
            self.write_json({"error": "No hay pistas para esa sala."}, HTTPStatus.BAD_REQUEST)
            return
        used = int(state["hints"].get(room_id, 0))
        if used < len(room["hints"]):
            used += 1
            state["hints"][room_id] = used
        payload = {
            "hint": room["hints"][used - 1],
            "used": used,
            "state": public_state(state),
        }
        self.persist_and_reply(session_id, state, payload, new_session)

    def handle_answer(self, session_id, state, body, new_session):
        room_id = body.get("roomId")
        room = ROOM_BY_ID.get(room_id)
        if not room or room_id not in state["unlocked"]:
            self.write_json({"error": "Esa sala no esta disponible."}, HTTPStatus.BAD_REQUEST)
            return

        attempt = normalize(body.get("answer", ""))
        accepted = [normalize(answer) for answer in room["answer"]]
        if attempt not in accepted:
            payload = {
                "correct": False,
                "message": "La cerradura no responde. Algo no encaja todavia.",
                "state": public_state(state),
            }
            self.write_json(payload, cookie=session_id if new_session else None)
            return

        if room_id not in state["completed"]:
            state["completed"].append(room_id)
            if room["reward"] not in state["inventory"]:
                state["inventory"].append(room["reward"])
            if room["next"] and room["next"] not in state["unlocked"]:
                state["unlocked"].append(room["next"])
                state["current_room"] = room["next"]
            if not room["next"]:
                state["escaped"] = True
            state["log"].append(room["success"])
            state["log"] = state["log"][-6:]

        payload = {
            "correct": True,
            "message": room["success"],
            "state": public_state(state),
        }
        self.persist_and_reply(session_id, state, payload, new_session)

    def handle_reset(self, session_id):
        state = default_state()
        with STORE_LOCK:
            store = load_store()
            store[session_id] = state
            save_store(store)
        self.write_json({"state": public_state(state)}, cookie=session_id)

    def persist_and_reply(self, session_id, state, payload, new_session):
        with STORE_LOCK:
            store = load_store()
            store[session_id] = state
            save_store(store)
        self.write_json(payload, cookie=session_id if new_session else None)

    def serve_file(self, path):
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content_type, _ = mimetypes.guess_type(path)
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description="Servidor del escape room web.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--open", action="store_true", help="Abre la pagina en el navegador.")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), EscapeRoomHandler)
    url = f"http://{args.host}:{args.port}"
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    print(f"Escape room listo en {url}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")


if __name__ == "__main__":
    main()
