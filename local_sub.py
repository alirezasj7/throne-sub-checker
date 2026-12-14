from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import secrets

folder = Path(__file__).resolve().parent / "private"
token = folder / "local-token"
if not token.exists():
    token.write_text(secrets.token_urlsafe(24))
route = "/" + token.read_text().strip() + "/sub.json"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if (
            self.headers.get("Host") != "127.0.0.1:38641"
            or self.path != route
            or self.headers.get("Origin")
        ):
            self.send_error(404)
            return
        data = (folder / "hiddify.json").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(data)

    do_HEAD = do_GET


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 38641), Handler) as server:
        (folder / "local-url.txt").write_text("http://127.0.0.1:38641" + route)
        server.serve_forever()
