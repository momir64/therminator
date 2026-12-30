from sanic.response import empty, file as file_response, json as json_response
from sanic.exceptions import Unauthorized, WebsocketClosed
from sanic import Sanic, Request, Websocket
from files import safe_path, valid_tracks
from battery import BatterySensor
from sanic.request import File
import mimetypes
import asyncio
import hashlib
import secrets
import base64
import files
import httpx
import hmac
import json
import time
import os

WORKING_DIR = "/opt/therminator/server"
SOUND_TEST_FILE = f"{WORKING_DIR}/test.json"
ALARMS_FILE = f"{WORKING_DIR}/alarms.json"
CONFIG_FILE = f"{WORKING_DIR}/config.json"
SECRET_FILE = f"{WORKING_DIR}/session.key"
HEARTBEAT_FILE = "/tmp/therminator.heartbeat"
HEARTBEAT_TIMEOUT = 30
CAMERA_TIMEOUT = 10
SPEAKER_TIMEOUT = 10
WEB_DIR = f"{WORKING_DIR}/web"
PAGE_HOST = "clock.moma.rs"
ALLOWED_ORIGIN = f"https://{PAGE_HOST}"
SESSION_SECONDS = 30 * 24 * 60 * 60
SESSION_COOKIE = "session"
FAILURE_SECONDS = 5 * 60
MAX_FAILURES = 10

app = Sanic("Therminator")
mimetypes.add_type("text/javascript", ".mjs")


@app.exception(Exception)
async def handle_all(request, exception):
    return json_response({"error": "Something went wrong"}, status=getattr(exception, "status_code", 500))


@app.middleware("request")
async def cors_preflight(request: Request):
    if request.method == "OPTIONS":
        return empty()


@app.middleware("response")
async def cors_headers(request: Request, response):
    if request.headers.get("origin") == ALLOWED_ORIGIN:
        response.headers["Access-Control-Allow-Origin"] = ALLOWED_ORIGIN
        response.headers["Access-Control-Allow-Headers"] = "auth, content-type"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Credentials"] = "true"
    response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.host == PAGE_HOST:
        response.headers["Cache-Control"] = "no-cache"


def load_secret() -> bytes:
    if not os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as file:
            file.write(secrets.token_bytes(32))
    with open(SECRET_FILE, "rb") as file:
        return file.read()


@app.listener("before_server_start")
async def config(server: Sanic):
    server.ctx.battery = BatterySensor()
    with open(CONFIG_FILE) as file:
        data = json.load(file)
        server.ctx.password = data["password"]
        server.ctx.session_key = hmac.new(load_secret(), server.ctx.password.encode(), hashlib.sha256).digest()
        server.ctx.failures = {}
        server.ctx.google_key = data["key"]
        server.ctx.config = data["config"]
        server.ctx.files_root = data["config"]["files"]["root"]
        server.ctx.camera_socket = data["config"]["camera"]["socket"]
        server.ctx.camera_writer = None
    with open(ALARMS_FILE) as file:
        server.ctx.alarms = json.load(file)


def _password_ok(encoded) -> bool:
    try:
        return hmac.compare_digest(base64.b64decode(encoded), app.ctx.password.encode())
    except Exception:
        return False


def sign_session(expires: str) -> str:
    return hmac.new(app.ctx.session_key, expires.encode(), hashlib.sha256).hexdigest()


def create_session() -> str:
    expires = str(int(time.time()) + SESSION_SECONDS)
    return f"{expires}.{sign_session(expires)}"


def _session_ok(request: Request) -> bool:
    expires, _, signature = request.cookies.get(SESSION_COOKIE, "").partition(".")
    return hmac.compare_digest(signature.encode(), sign_session(expires).encode()) and int(expires) > time.time()


def client_address(request: Request) -> str:
    return request.headers.get("cf-connecting-ip") or request.ip


def is_blocked(request: Request) -> bool:
    address = client_address(request)
    oldest = time.monotonic() - FAILURE_SECONDS
    guesses = {guess: moment for guess, moment in app.ctx.failures.pop(address, {}).items() if moment > oldest}
    if guesses:
        app.ctx.failures[address] = guesses
    return len(guesses) >= MAX_FAILURES


def record_failure(request: Request, guess):
    address = client_address(request)
    guesses = app.ctx.failures.setdefault(address, {})
    if guess not in guesses:
        print(f"Login failed from {address}", flush=True)
    guesses.setdefault(guess, time.monotonic())


def _cookie_ok(request: Request) -> bool:
    return request.headers.get("origin") == ALLOWED_ORIGIN and _session_ok(request)


@app.middleware("request")
async def auth_middleware(request: Request):
    if request.path in ("/camera", "/battery", "/health"):
        return
    if request.host == PAGE_HOST and request.route and request.route.name.endswith((".web", ".ping")):
        return
    header = request.headers.get("auth")
    if not header and _cookie_ok(request):
        return
    if is_blocked(request):
        return json_response({"error": "Too many attempts"}, status=429)
    if header:
        if _password_ok(header):
            return
        record_failure(request, header)
    raise Unauthorized("Forbidden")


async def authenticate_ws(request: Request, ws: Websocket, timeout: float = 5) -> bool:
    if _cookie_ok(request):
        return True
    if not is_blocked(request):
        try:
            token = await asyncio.wait_for(ws.recv(), timeout=timeout)
            if _password_ok(token):
                return True
            record_failure(request, token)
        except Exception:
            pass
    await ws.close()
    return False


@app.get("/")
async def ping(request: Request):
    if request.host == PAGE_HOST:
        return await file_response(f"{WEB_DIR}/index.html")
    response = empty()
    if request.headers.get("origin") == ALLOWED_ORIGIN and _password_ok(request.headers.get("auth", "")):
        response.add_cookie(SESSION_COOKIE, create_session(), max_age=SESSION_SECONDS,
                            httponly=True, secure=True, samesite="Strict")
    return response


def display_alive():
    try:
        return time.time() - os.path.getmtime(HEARTBEAT_FILE) < HEARTBEAT_TIMEOUT
    except OSError:
        return False


async def camera_alive():
    writer = None
    try:
        reader, writer = await asyncio.open_unix_connection(app.ctx.camera_socket)
        return bool(await asyncio.wait_for(reader.readline(), timeout=CAMERA_TIMEOUT))
    except (OSError, asyncio.TimeoutError):
        return False
    finally:
        if writer is not None: writer.close()


async def speaker_connected():
    process = None
    try:
        process = await asyncio.create_subprocess_exec("bluetoothctl", "info", app.ctx.config["speaker"]["mac"],
                                                       stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        output, _ = await asyncio.wait_for(process.communicate(), timeout=SPEAKER_TIMEOUT)
        return b"Connected: yes" in output
    except (OSError, asyncio.TimeoutError):
        if process is not None and process.returncode is None: process.kill()
        return False


def health_response(checks):
    failed = [name for name, passed in checks.items() if not passed]
    return json_response({"failed": failed}, status=503 if failed else 200)


@app.route("/health", methods=["GET", "HEAD"])
async def health(request: Request):
    return health_response({
        "display": display_alive(),
        "camera": await camera_alive(),
        "power": bool(app.ctx.battery.is_charging()),
        "speaker": await speaker_connected(),
    })


@app.post("/logout")
async def logout(request: Request):
    response = empty()
    response.delete_cookie(SESSION_COOKIE)
    return response


@app.get("/settings/camera")
async def get_camera_settings(request: Request):
    return json_response({
        "resolution": app.ctx.config["camera"]["resolution"],
        "framerate": app.ctx.config["camera"]["framerate"],
        "threshold": app.ctx.config["camera"]["threshold"]
    })


@app.post("/settings/camera")
async def update_camera_settings(request: Request):
    body = request.json
    resolution, framerate = int(body["resolution"]), int(body["framerate"])

    if not app.ctx.camera_writer:
        try:
            app.ctx.camera_writer = (await asyncio.open_unix_connection(app.ctx.camera_socket))[1]
        except OSError:
            pass

    if app.ctx.camera_writer:
        command = json.dumps({"type": "settings", "resolution": resolution, "framerate": framerate}) + "\n"
        app.ctx.camera_writer.write(command.encode())
        await app.ctx.camera_writer.drain()

    app.ctx.config["camera"]["resolution"] = resolution
    app.ctx.config["camera"]["framerate"] = framerate
    app.ctx.config["camera"]["threshold"] = body["threshold"]

    with open(CONFIG_FILE, "w") as file:
        json.dump({
            "password": app.ctx.password,
            "key": app.ctx.google_key,
            "config": app.ctx.config,
        }, file, indent=4)

    return empty()


@app.websocket("/camera")
async def camera_ws(request: Request, ws: Websocket):
    if not await authenticate_ws(request, ws): return
    writer = None
    try:
        reader, writer = await asyncio.open_unix_connection(app.ctx.camera_socket)
        while True:
            line = await reader.readline()
            if not line: break
            await ws.send(line.decode().strip())
    except (WebsocketClosed, OSError):
        pass
    finally:
        if writer is not None:
            writer.close()


@app.websocket("/battery")
async def battery_ws(request: Request, ws: Websocket):
    if not await authenticate_ws(request, ws): return
    try:
        while True:
            is_charging = app.ctx.battery.is_charging()
            percentage = app.ctx.battery.get_percentage()
            await ws.send(f"{is_charging},{percentage}".lower())
            await asyncio.sleep(3)
    except WebsocketClosed:
        pass


@app.get("/files")
async def list_files(request: Request):
    return json_response(files.scan(app.ctx.files_root))


@app.post("/files/folder")
async def create_folder(request: Request):
    dir_path = safe_path(app.ctx.files_root, request.json.get("path", ""))
    try:
        os.mkdir(dir_path)
    except FileExistsError:
        return json_response({"error": "Directory already exists"}, status=400)
    except FileNotFoundError:
        return json_response({"error": "Parent folder does not exist"}, status=400)
    except Exception as e:
        return json_response({"error": str(e)}, status=400)
    return empty()


@app.post("/files/track")
async def upload_tracks(request: Request):
    if not request.files or "tracks" not in request.files:
        return json_response({"error": "No tracks uploaded"}, status=400)
    target_dir = safe_path(app.ctx.files_root, request.form.get("path", ""))
    for track in request.files.getlist("tracks"):
        if not isinstance(track, File): continue
        try:
            name, ext = os.path.splitext(os.path.basename(track.name))
            filepath, counter = os.path.join(target_dir, name + ext), 2
            while os.path.exists(filepath):
                filepath = os.path.join(target_dir, f"{name}_{counter}{ext}")
                counter += 1
            with open(filepath, "wb") as file:
                file.write(track.body)
        except Exception as e:
            return json_response({"error": f"Failed to save {track.name}: {e}"}, status=400)
    return empty()


@app.delete("/files")
async def delete_files(request: Request):
    paths = request.json
    if not paths: return json_response({"error": "No paths provided"}, status=400)
    for path in paths:
        target = safe_path(app.ctx.files_root, path)
        if target == app.ctx.files_root: continue
        try:
            if os.path.isfile(target):
                os.remove(target)
            elif os.path.isdir(target):
                import shutil
                shutil.rmtree(target)
        except FileNotFoundError:
            return json_response({"error": f"Path not found: {path}"}, status=400)
        except Exception as e:
            return json_response({"error": f"Failed to delete {path}: {e}"}, status=400)
    return empty()


@app.get("/alarms")
async def get_alarms(request: Request):
    return json_response(app.ctx.alarms)


@app.post("/alarms")
async def update_alarms(request: Request):
    new_alarm = request.json
    new_alarm["tracks"] = valid_tracks(app.ctx.files_root, new_alarm.get("tracks", []))
    idx = next((index for index, alarm in enumerate(app.ctx.alarms) if alarm["id"] == new_alarm.get("id")), None)
    if idx is not None:
        app.ctx.alarms[idx] = new_alarm
    else:
        new_alarm["id"] = max((alarm["id"] + 1 for alarm in app.ctx.alarms), default=0)
        app.ctx.alarms.append(new_alarm)
    with open(ALARMS_FILE, "w") as file:
        json.dump(app.ctx.alarms, file, indent=4)
    return empty()


@app.delete("/alarms")
async def delete_alarms(request: Request):
    alarm_id = request.json["id"]
    app.ctx.alarms = [alarm for alarm in app.ctx.alarms if alarm["id"] != alarm_id]
    with open(ALARMS_FILE, "w") as file:
        json.dump(app.ctx.alarms, file, indent=4)
    return empty()


@app.get("/alarms/test")
async def get_test_alarm(request: Request):
    with open(SOUND_TEST_FILE) as file:
        return json_response(json.load(file) is not None)


@app.post("/alarms/test")
async def test_alarm(request: Request):
    with open(SOUND_TEST_FILE, "w") as file:
        json.dump(request.json, file, indent=4)
    return empty()


@app.delete("/alarms/test")
async def stop_test_alarm(request: Request):
    with open(SOUND_TEST_FILE, "w") as file:
        json.dump(None, file)
    return empty()


@app.get("/weather/geocode", name="geocode_no_param")
@app.get("/weather/geocode/<location>", name="geocode_with_param")
async def geocode_location(request: Request, location: str = None):
    if location is None: return json_response({"location": ""})
    url = f"https://maps.googleapis.com/maps/api/geocode/json?address={location}&key={app.ctx.google_key}"
    async with httpx.AsyncClient() as client:
        response = (await client.get(url)).json()
    return json_response({
        "location": response["results"][0]["formatted_address"],
        "latitude": response["results"][0]["geometry"]["location"]["lat"],
        "longitude": response["results"][0]["geometry"]["location"]["lng"],
    })


@app.get("/weather")
async def get_location(request: Request):
    return json_response(app.ctx.config["weather"])


@app.post("/weather")
async def update_location(request: Request):
    body = request.json
    app.ctx.config["weather"]["location"] = body["location"] if "location" in body else ""
    for key in ["latitude", "longitude"]:
        if key in body:
            app.ctx.config["weather"][key] = body[key]
        else:
            app.ctx.config["weather"].pop(key, None)
    with open(CONFIG_FILE, "w") as file:
        json.dump({
            "password": app.ctx.password,
            "key": app.ctx.google_key,
            "config": app.ctx.config,
        }, file, indent=4)
    return empty()


@app.get("/display")
async def get_display(request: Request):
    return json_response(app.ctx.config["display"])


@app.post("/display")
async def update_display(request: Request):
    body = request.json
    app.ctx.config["display"]["brightness"] = body["brightness"]
    with open(CONFIG_FILE, "w") as file:
        json.dump({
            "password": app.ctx.password,
            "key": app.ctx.google_key,
            "config": app.ctx.config,
        }, file, indent=4)
    return empty()


app.static("/", WEB_DIR, host=PAGE_HOST, name="web")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=200)
