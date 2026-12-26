"""Serves a folder on this computer, like a real host: connections stay open. (http.server's default closes each one, and under many
parallel loads some are reset, which looks like a fault of the page.)"""
import http.server, threading
from functools import partial


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60
    disable_nagle_algorithm = True
    def log_message(self, *a): pass


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 512
    daemon_threads = True
    def handle_error(self, *a): pass


def serve(folder):
    server = Server(("127.0.0.1", 0), partial(Handler, directory=str(folder))); threading.Thread(target=server.serve_forever, daemon=True).start(); return server
