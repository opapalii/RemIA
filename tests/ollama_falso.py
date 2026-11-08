"""Servidor Ollama FALSO para las pruebas automáticas.

Imita lo justo de la API de Ollama (/api/version, /api/tags, /api/generate, /api/chat) y
responde según un 'guion'. Sirve para probar el código de Rem sin Ollama ni modelos, pero
NO sustituye a probar con el Ollama real.

Cada elemento del guion describe una respuesta de /api/chat:
    {"texto": "...", "llamadas": [{"name": "...", "arguments": {...}}],
     "pausa": 0.0 (entre palabras), "retardo": 0.0 (antes de empezar),
     "error": (codigo, "mensaje"), "cuelga": True}
"""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class _Servidor(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # Un cliente que corta la conexión (cancelar, tiempo agotado) no es un fallo del servidor.
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


class OllamaFalso:
    def __init__(self, guion=None, instalados=("modelo-falso:1b",), rechaza_think=False,
                 rechaza_tools=False):
        self.guion = list(guion or [])
        self.instalados = list(instalados)
        self.rechaza_think = rechaza_think
        self.rechaza_tools = rechaza_tools
        self.peticiones = []     # cuerpos recibidos en /api/chat
        self.generate = []       # cuerpos recibidos en /api/generate
        self._srv = None
        self._hilo = None

    @property
    def url(self):
        return f"http://127.0.0.1:{self._srv.server_address[1]}"

    def __enter__(self):
        falso = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"  # como Ollama: respuesta en trozos (chunked)

            def log_message(self, *a):
                pass

            def _json(self, obj, codigo=200):
                b = json.dumps(obj).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                if self.path == "/api/version":
                    self._json({"version": "0.0-falso"})
                elif self.path == "/api/tags":
                    self._json({"models": [{"name": n} for n in falso.instalados]})
                else:
                    self._json({"error": "no existe"}, 404)

            def do_POST(self):
                cuerpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                try:
                    if self.path == "/api/generate":
                        falso.generate.append(cuerpo)
                        self._json({"model": cuerpo.get("model"), "done": True})
                    elif self.path == "/api/chat":
                        self._chat(cuerpo)
                    else:
                        self._json({"error": "no existe"}, 404)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass  # el cliente cortó la conexión (p. ej. al cancelar)

            def _chat(self, cuerpo):
                falso.peticiones.append(cuerpo)
                modelo = cuerpo.get("model")
                if modelo not in falso.instalados:
                    return self._json({"error": f"model '{modelo}' not found"}, 404)
                if "think" in cuerpo and falso.rechaza_think:
                    return self._json({"error": f'"{modelo}" does not support thinking'}, 400)
                if cuerpo.get("tools") and falso.rechaza_tools:
                    return self._json({"error": f'registry.ollama.ai/library/{modelo} does not support tools'}, 400)
                paso = falso.guion.pop(0) if falso.guion else {"texto": "Vale."}
                if paso.get("error"):
                    return self._json({"error": paso["error"][1]}, paso["error"][0])
                if paso.get("cuelga"):
                    time.sleep(30)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()

                def linea(obj):
                    b = (json.dumps(obj) + "\n").encode("utf-8")
                    self.wfile.write(f"{len(b):x}\r\n".encode("ascii") + b + b"\r\n")
                    self.wfile.flush()

                time.sleep(paso.get("retardo", 0))
                if paso.get("llamadas"):
                    linea({"model": modelo, "done": False, "message": {
                        "role": "assistant", "content": "", "tool_calls": [
                            {"id": f"call_{i}", "function": {"index": i, "name": ll["name"],
                                                             "arguments": ll.get("arguments", {})}}
                            for i, ll in enumerate(paso["llamadas"])]}})
                for palabra in (paso.get("texto") or "").split(" "):
                    if palabra:
                        linea({"model": modelo, "done": False,
                               "message": {"role": "assistant", "content": palabra + " "}})
                        time.sleep(paso.get("pausa", 0))
                linea({"model": modelo, "done": True, "done_reason": "stop",
                       "message": {"role": "assistant", "content": ""},
                       "eval_count": 20, "eval_duration": 500_000_000,
                       "prompt_eval_count": 50, "prompt_eval_duration": 100_000_000})
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()

        self._srv = _Servidor(("127.0.0.1", 0), H)
        self._hilo = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._hilo.start()
        return self

    def __exit__(self, *a):
        self._srv.shutdown()
        self._srv.server_close()
