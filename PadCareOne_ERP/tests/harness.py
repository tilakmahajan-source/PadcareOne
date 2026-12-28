"""Shared test harness for the PadCareOne ERP test-suite (stdlib only: urllib, subprocess).

If PADCARE_TEST_URL is set the tests run against that server; otherwise a throw-away server
is started on a free port with a temporary SQLite database seeded with the demo data.
"""
import atexit
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "padcare@123"
_server = None


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def start_server():
    port = _free_port()
    tmp = tempfile.mkdtemp(prefix="padcare_test_")
    db = os.path.join(tmp, "test.db")
    env = dict(os.environ, PADCARE_DB=db, PADCARE_PORT=str(port), PYTHONIOENCODING="utf-8")
    log_path = os.path.join(tmp, "server.log")
    log = open(log_path, "wb")
    proc = subprocess.Popen([sys.executable, "-m", "server.main"], cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    url = "http://127.0.0.1:%d" % port
    deadline = time.time() + 40
    ok = False
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        try:
            urllib.request.urlopen(url + "/web/version", timeout=1).read()
            ok = True
            break
        except Exception:
            time.sleep(0.25)
    if not ok:
        proc.kill()
        raise RuntimeError("Test server failed to start:\n" + open(log_path, errors="replace").read()[-2000:])

    def stop():
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            log.close()
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)

    atexit.register(stop)
    return {"url": url, "proc": proc, "db": db, "tmp": tmp, "log": log_path}


def base_url():
    global _server
    if os.environ.get("PADCARE_TEST_URL"):
        return os.environ["PADCARE_TEST_URL"].rstrip("/")
    if _server is None:
        _server = start_server()
    return _server["url"]


def server_info():
    base_url()
    return _server


class Client:
    """One browser session (own cookie jar) talking JSON-RPC to the server."""

    def __init__(self, base=None):
        self.base = (base or base_url()).rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method, path, payload=None, headers=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            r = self.opener.open(req)
            raw = r.read()
            ctype = r.headers.get("Content-Type", "")
            return r.status, (json.loads(raw) if raw and "json" in ctype else raw)
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw[:400]

    def rpc(self, path, params):
        return self.call("POST", path, {"jsonrpc": "2.0", "id": 1, "params": params})

    def login(self, login, password=PASSWORD):
        st, out = self.rpc("/web/session/authenticate", {"login": login, "password": password})
        return st, out

    def login_ok(self, login, password=PASSWORD):
        st, out = self.login(login, password)
        if st != 200 or "result" not in out:
            raise AssertionError("login failed for %s: %s %s" % (login, st, str(out)[:400]))
        return out["result"]

    def logout(self):
        return self.call("POST", "/web/session/logout", {})

    def action(self, xmlid):
        return self.rpc("/web/action/load", {"action_id": xmlid})

    def kw(self, model, method, args=None, kwargs=None):
        return self.rpc("/web/dataset/call_kw", {"model": model, "method": method, "args": args or [], "kwargs": kwargs or {}})

    def ok(self, model, method, args=None, kwargs=None):
        """Call and return the result, failing the test on any RPC error."""
        st, out = self.kw(model, method, args, kwargs)
        if st != 200 or "result" not in out:
            raise AssertionError("%s.%s failed: %s %s" % (model, method, st, str(out)[:700]))
        return out["result"]

    def err(self, model, method, args=None, kwargs=None):
        """Call and return the JSON-RPC error data, failing if the call succeeded."""
        st, out = self.kw(model, method, args, kwargs)
        if "error" not in out:
            raise AssertionError("%s.%s should have failed but returned: %s" % (model, method, str(out)[:500]))
        return out["error"]["data"]

    def search_read(self, model, domain=None, fields=None, **kw):
        k = {"domain": domain or []}
        if fields:
            k["fields"] = fields
        k.update(kw)
        return self.ok(model, "search_read", [[]], k)


def json2(base, key, model, method, payload=None):
    """Anonymous external JSON-2 call: POST /json/2/<model>/<method> with bearer API key."""
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(base.rstrip("/") + "/json/2/%s/%s" % (model, method), data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if key is not None:
        req.add_header("Authorization", "bearer " + key)
    try:
        r = urllib.request.urlopen(req, timeout=30)
        raw = r.read()
        return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw[:400]


def dashboard_url():
    return base_url()
