"""Serve a page saved with Chrome's "Webpage, Complete" without touching the saved files.

    python3 docs/clone-blind-test/serve_ctrl_s.py <folder> <port>

Chrome saves a font stylesheet as a file with no extension ("css", "css(1)"). A plain static server sends it as
binary data, the browser refuses it and the saved page loses its fonts. Here those files go out as CSS, and the one
.html file of the folder is served at "/".
"""
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class SavedPage(SimpleHTTPRequestHandler):
    def guess_type(self, path):
        if re.fullmatch(r"css(\(\d+\))?", Path(path).name):
            return "text/css; charset=utf-8"
        return super().guess_type(path)

    def translate_path(self, path):
        if path.split("?")[0] == "/":
            pages = sorted(Path(self.directory).glob("*.html"))
            if len(pages) == 1:
                return str(pages[0])
        return super().translate_path(path)

    def log_message(self, format, *args):  # keep the terminal quiet
        pass


def server(folder: Path, port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), partial(SavedPage, directory=str(folder)))


if __name__ == "__main__":
    folder, port = Path(sys.argv[1]), int(sys.argv[2])
    if len(list(folder.glob("*.html"))) != 1:
        sys.exit(f"{folder} must hold exactly one .html file")
    print(f"http://127.0.0.1:{port}/", flush=True)
    server(folder, port).serve_forever()
