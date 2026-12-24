"""Shows the dial in a browser window. The real app runs behind it, only screen, finger and knob are pretended.

    python3 preview/preview.py HOST CAST ...
"""

import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).with_name("index.html")
PICTURE = 360 * 360 * 2
LONGEST = 8000


class Dial:
    def __init__(self, command):
        self.lock = threading.Lock()
        self.app = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def step(self, lines, finger):
        """Passes the lines on, lets time go by and returns what the dial reports and shows."""
        with self.lock:
            self.app.stdin.write("".join(f"{line}\n" for line in [*lines, finger, "EVENTS"]).encode())
            self.app.stdin.flush()
            picture = self.app.stdout.read(PICTURE)
            return self.app.stdout.readline().decode().strip(), picture


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, code, kind="text/plain", data=b"", **headers):
        self.send_response(code)
        for key, value in {"Content-Type": kind, "Content-Length": len(data), "Cache-Control": "no-store", **headers}.items():
            self.send_header(key, str(value))
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        """Other web pages must not reach the preview."""
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin", f"http://{host}") == f"http://{host}"

    def do_GET(self):
        if self.path != "/" or not self.local():
            return self.reply(404)
        names = ",".join(self.server.names)
        self.reply(200, "text/html; charset=utf-8", PAGE.read_bytes().replace(b"{{names}}", names.encode()))

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        if self.path != "/step" or not self.local() or not 0 < size <= LONGEST:
            return self.reply(404)
        *lines, finger = self.rfile.read(size).decode().split("\n")
        numbers = finger.split()
        allowed = all(line.startswith(("A1 ", "TXT ")) for line in lines)
        if not allowed or len(numbers) != 5 or not all(n.lstrip("-").isdigit() for n in numbers):
            return self.reply(400)
        events, picture = self.server.dial.step(lines, finger)
        self.reply(200, "application/octet-stream", picture, **{"X-Events": events})


def serve(host, casts, port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.names = [Path(c).stem for c in casts]
    server.dial = Dial([str(host), *map(str, casts)])
    return server


def main():
    server = serve(sys.argv[1], sys.argv[2:])
    address = f"http://127.0.0.1:{server.server_port}/"
    print("Preview at", address, "(Control-C ends it)")
    webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.dial.app.terminate()


if __name__ == "__main__":
    main()
