"""Import first: football-data.co.uk and api.football-data.org are answered from frozen files; all other network use fails.

FROZEN_CSV names the folder (default: data/csv). A file missing there answers 404.
As a script: python3 offline.py PROJECT_ROOT module [args]  runs `python -m module` that way.
"""
import email.message, io, os, runpy, socket, sys, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLDER = Path(os.environ.get("FROZEN_CSV") or HERE / "data" / "csv")


def fetch(url):
    if "api.football-data.org" in url:  # frozen answers: data/fd/CL_2026.json and so on
        code, year = url.split("/competitions/")[1].split("/")[0], url[-4:]
        f = Path(os.environ.get("FROZEN_FD") or HERE / "data" / "fd") / f"{code}_{year}.json"
        if not f.exists(): raise urllib.error.HTTPError(url, 503, "Unavailable", email.message.Message(), None)
        return f.read_bytes()
    if "football-data.co.uk" not in url: raise urllib.error.URLError("offline check, blocked: " + url.split("?")[0])
    parts = url.rstrip("/").split("/")
    f = FOLDER / f"{parts[-2]}_{parts[-1]}"
    if not f.exists(): raise urllib.error.HTTPError(url, 404, "Not Found", email.message.Message(), None)
    return f.read_bytes()


class Response(io.BytesIO):
    status = code = 200
    headers = email.message.Message()
    def info(self): return self.headers
    def getcode(self): return 200


urllib.request.urlopen = lambda req, *a, **k: Response(fetch(req if isinstance(req, str) else req.full_url))


def blocked(*a, **k): raise OSError("offline check, network blocked")
socket.create_connection = socket.getaddrinfo = blocked

if os.environ.get("NO_SLEEP"):
    import time; time.sleep = lambda s: None  # nothing real is being waited for

import pandas as pd  # noqa: E402
real_csv = pd.read_csv
def read_csv(src, *a, **k):
    return real_csv(io.BytesIO(fetch(src)) if isinstance(src, str) and src.startswith("http") else src, *a, **k)
pd.read_csv = read_csv

if __name__ == "__main__":
    sys.path[0] = sys.argv[1]
    sys.argv = sys.argv[2:]
    runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
