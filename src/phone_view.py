import json
import queue
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from urllib.parse import urlsplit


PORT = 8765
WARNING_TITLE = "Korábban beolvasott termék"
WARNING_TEXT = "Ezt a terméket korábban már beolvastad, azóta másik terméket is szkenneltél."


class PhoneState:
    def __init__(self) -> None:
        self._lock = Lock()
        self._last_scan: dict[str, str] | None = None
        self._warning_id: int | None = None
        self._next_warning_id = 0
        self._ack_pending = False
        self._acknowledgements: queue.SimpleQueue[int] = queue.SimpleQueue()

    def set_scan(self, code: str, quantity: str, name: str, result: str) -> None:
        with self._lock:
            self._last_scan = {
                "code": code, "quantity": quantity, "name": name, "result": result,
            }

    def clear_scan(self) -> None:
        with self._lock:
            self._last_scan = None

    def open_warning(self) -> int:
        with self._lock:
            self._next_warning_id += 1
            self._warning_id = self._next_warning_id
            self._ack_pending = False
            return self._next_warning_id

    def close_warning(self, warning_id: int) -> None:
        with self._lock:
            if self._warning_id == warning_id:
                self._warning_id = None
                self._ack_pending = False

    def acknowledge(self, warning_id: int) -> bool:
        with self._lock:
            if self._warning_id != warning_id or self._ack_pending:
                return False
            self._ack_pending = True
            self._acknowledgements.put(warning_id)
            return True

    def next_acknowledgement(self) -> int | None:
        try:
            return self._acknowledgements.get_nowait()
        except queue.Empty:
            return None

    def snapshot(self) -> dict:
        with self._lock:
            warning = None
            if self._warning_id is not None:
                warning = {
                    "id": self._warning_id,
                    "title": WARNING_TITLE,
                    "text": WARNING_TEXT,
                    "pending": self._ack_pending,
                }
            return {"scan": self._last_scan, "warning": warning}


PAGE = """<!doctype html>
<html lang="hu"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Naturasoft Leltár</title>
<style>
* { box-sizing: border-box; }
body {
  font: clamp(1rem, 0.94rem + 0.3vw, 1.125rem)/1.5 system-ui, sans-serif;
  background: #f2f5f7; color: #17212b; max-width: 42rem; margin: 0 auto;
  padding: max(1rem, env(safe-area-inset-top)) max(1rem, env(safe-area-inset-right))
           max(1rem, env(safe-area-inset-bottom)) max(1rem, env(safe-area-inset-left));
}
h1 { font-size: clamp(1.5rem, 5vw, 2rem); line-height: 1.2; margin: 0 0 1rem; }
h2 { font-size: 1.25rem; line-height: 1.3; margin: 0 0 .75rem; }
section { background: white; border-radius: .75rem; padding: 1rem; margin: 1rem 0; }
dl { margin: 0; }
dt { font-weight: bold; margin-top: .75rem; }
dt:first-child { margin-top: 0; }
dd { margin: .15rem 0 0; overflow-wrap: anywhere; }
button {
  width: 100%; min-height: 56px; padding: .75rem 1rem; border: 0; border-radius: .5rem;
  font: inherit; font-weight: 700; color: white; background: #155e9b; cursor: pointer;
}
button:disabled { background: #667887; cursor: default; }
button:focus-visible { outline: 3px solid #17212b; outline-offset: 3px; }
#connection { color: #a12020; overflow-wrap: anywhere; }
#connection:empty { display: none; }
#warning { border: 2px solid #d88a00; background: #fff9eb; }
#warning p { margin: 0 0 1rem; }
</style></head><body>
<h1>Naturasoft Leltár</h1>
<p id="connection" role="status"></p>
<section id="warning" hidden><h2 id="warning-title"></h2>
<p id="warning-text"></p><button id="ok" type="button">OK</button></section>
<section><h2>Utolsó beolvasás</h2><p id="empty">Még nem történt beolvasás.</p>
<dl id="scan" hidden><dt>Vonalkód</dt><dd id="code"></dd>
<dt>Mennyiség</dt><dd id="quantity"></dd><dt>Termék</dt><dd id="name"></dd>
<dt>Eredmény</dt><dd id="result"></dd></dl></section>
<script>
let warningId = null;
let sending = false;
async function update() {
  try {
    const response = await fetch('/api/state', {cache: 'no-store'});
    if (!response.ok) throw new Error('HTTP ' + response.status);
    const state = await response.json();
    document.getElementById('connection').textContent = '';
    document.getElementById('empty').hidden = !!state.scan;
    document.getElementById('scan').hidden = !state.scan;
    if (state.scan) for (const key of ['code', 'quantity', 'name', 'result'])
      document.getElementById(key).textContent = state.scan[key] || '–';
    const warning = state.warning;
    warningId = warning ? warning.id : null;
    document.getElementById('warning').hidden = !warning;
    if (warning) {
      document.getElementById('warning-title').textContent = warning.title;
      document.getElementById('warning-text').textContent = warning.text;
    }
    document.getElementById('ok').disabled = sending || !!(warning && warning.pending);
  } catch (error) {
    document.getElementById('connection').textContent = 'A kapcsolat megszakadt. Újracsatlakozás…';
    document.getElementById('ok').disabled = true;
  }
}
document.getElementById('ok').addEventListener('click', async () => {
  if (warningId === null || sending) return;
  sending = true;
  document.getElementById('ok').disabled = true;
  try {
    const response = await fetch('/api/acknowledge', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id: warningId})
    });
    if (!response.ok && response.status !== 409) throw new Error('HTTP ' + response.status);
    await update();
  } catch (error) {
    document.getElementById('connection').textContent = 'A jóváhagyás sikertelen. Próbáld újra.';
  } finally {
    sending = false;
  }
});
update();
setInterval(update, 1000);
</script></body></html>"""


class _PhoneHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class PhoneServer:
    def __init__(self, state: PhoneState, port: int = PORT, host: str = "0.0.0.0") -> None:
        class Handler(BaseHTTPRequestHandler):
            def respond(self, status: int, body: bytes, content_type: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                if self.path == "/":
                    self.respond(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
                elif self.path == "/api/state":
                    body = json.dumps(state.snapshot(), ensure_ascii=False).encode("utf-8")
                    self.respond(200, body, "application/json; charset=utf-8")
                else:
                    self.respond(404, b"Not found", "text/plain")

            def do_POST(self) -> None:
                if self.path != "/api/acknowledge":
                    self.respond(404, b"Not found", "text/plain")
                    return
                origin = urlsplit(self.headers.get("Origin", ""))
                if (
                    origin.scheme != "http"
                    or origin.netloc != self.headers.get("Host")
                    or origin.path not in ("", "/")
                    or origin.query or origin.fragment
                    or self.headers.get_content_type() != "application/json"
                ):
                    self.respond(403, b"Forbidden", "text/plain")
                    return
                try:
                    length = int(self.headers.get("Content-Length", ""))
                    if not 0 < length <= 128:
                        raise ValueError("Invalid content length")
                    data = json.loads(self.rfile.read(length))
                    if not isinstance(data, dict) or type(data.get("id")) is not int:
                        raise ValueError("Invalid warning ID")
                except (ValueError, UnicodeDecodeError):
                    self.respond(400, b"Bad request", "text/plain")
                    return
                if state.acknowledge(data["id"]):
                    self.respond(202, b"Accepted", "text/plain")
                else:
                    self.respond(409, b"Warning no longer available", "text/plain")

            def log_message(self, format: str, *args: object) -> None:
                pass

        self._server = _PhoneHTTPServer((host, port), Handler)
        self._thread = Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    def start(self) -> None:
        self._thread.start()

    def close(self) -> None:
        self._server.server_close()

    def stop(self) -> None:
        self._server.shutdown()
        self.close()
        self._thread.join()


def phone_addresses(port: int = PORT) -> list[str]:
    try:
        addresses = set()
        for entry in socket.getaddrinfo(socket.gethostname(), port, socket.AF_INET):
            address = entry[4][0]
            if isinstance(address, str) and not address.startswith("127."):
                addresses.add(address)
    except OSError:
        return []
    return [f"http://{address}:{port}/" for address in sorted(addresses)]
