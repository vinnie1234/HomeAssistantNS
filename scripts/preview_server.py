"""Serve the card with a mocked Home Assistant: / -> scripts/preview, /ns_trains/ -> the integration's www folder."""

import http.server
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
WWW = ROOT / "custom_components/ns_trains/www"
PREVIEW = ROOT / "scripts/preview"


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path = path.split("?", 1)[0]
        if path.startswith("/ns_trains/"):
            return str(WWW / path[len("/ns_trains/") :])
        return str(PREVIEW / path.lstrip("/"))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
