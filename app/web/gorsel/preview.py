"""Read-only preview with repository fixtures. No live application imports."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
from pathlib import Path
from urllib.parse import urlsplit

web = Path(__file__).resolve().parents[1]
mock = web.parents[1] / "data/mock"
files = {"/"+name:web/name for name in (
    "vendor/maplibre-gl.js","vendor/maplibre-gl.css","vendor/gsap.min.js",
    "gorsel/terrain.js","stil.css","harita.js","gorsel.css","gorsel/video/dist/player.js")}
files["/"] = web/"gorsel/preview.html"
files["/gorsel/video/"] = web/"gorsel/video/index.html"
for name in ("harita.geojson","binalar.json","mahalleler.json","merkezler.json",
             "merkez_doluluk.json","atamalar.json"):
    files["/demo/"+name] = mock/name

class Preview(BaseHTTPRequestHandler):
    def do_GET(self):
        path = files.get(urlsplit(self.path).path)
        if not path or not path.is_file():
            self.send_error(404)
            return
        content = path.read_bytes()
        self.send_response(200)
        mime = {".html":"text/html",".css":"text/css",".js":"text/javascript"}
        self.send_header("Content-Type",mime.get(path.suffix,"application/json")+"; charset=utf-8")
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(content)

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv)>1 else 8618
    server = ThreadingHTTPServer(("127.0.0.1",port),Preview)
    print(f"http://127.0.0.1:{port}/",flush=True)
    if "--open" in sys.argv:
        import webbrowser
        webbrowser.open(f"http://127.0.0.1:{port}/#arazi")
    server.serve_forever()
