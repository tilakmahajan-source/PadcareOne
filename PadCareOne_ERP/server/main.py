"""PadCareOne ERP web server (FastAPI + SQLite).

Exposes Odoo-style endpoints:
  * session/login + SPA web client at /odoo
  * /web/dataset/call_kw (JSON-RPC), /web/action/load, /web/content/<id>, /web/version
  * external JSON-2 API: POST /json/2/<model>/<method> with Authorization: bearer <api_key>
"""
import json
import os
import secrets
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import db, rpc
from . import seed as seeder
from .errors import OdooError, SessionExpired, Unauthorized, UserError
from .orm import Env, now_str
from .addons import base, padcare_data, security_data

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"
STATIC_DIR = WEB_DIR / "static"
VERSION_PAYLOAD = {
    "version_info": [20, 0, 0, "final", 0, 1, 0, "PadCareOne ERP"],
    "version": "20.0-padcareone",
}
COOKIE_NAME = "session_id"
COOKIE_MAX_AGE = 7 * 24 * 3600


@asynccontextmanager
async def lifespan(app):
    seeder.bootstrap(seed=os.environ.get("PADCARE_NO_DEMO") != "1")
    yield


app = FastAPI(title="PadCareOne ERP", version="20.0-padcareone", docs_url=None, redoc_url=None,
              openapi_url=None, lifespan=lifespan)
if STATIC_DIR.exists():
    app.mount("/web/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _conn():
    return db.connect()


async def _body(request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    return data if isinstance(data, dict) else {}


def _open_env(conn, request):
    """Return (Env, sid) for the logged-in cookie session, else (None, None)."""
    sid = request.cookies.get(COOKIE_NAME)
    if not sid:
        return None, None
    row = conn.execute(
        "SELECT s.uid, s.sid FROM web_sessions s JOIN res_users u ON u.id=s.uid WHERE s.sid=? AND u.active=1",
        (sid,),
    ).fetchone()
    if not row:
        return None, None
    conn.execute("UPDATE web_sessions SET last_seen=? WHERE sid=?", (now_str(), sid))
    return Env(conn, row["uid"]), sid


def _session_payload(env):
    info = env["res.users"].sudo().get_session_info()
    if not info:
        return None
    info["apps"] = padcare_data.apps_for(env)
    info["actions"] = padcare_data.action_ids_for(env)
    info["access"] = security_data.acl_map_for_uid(env.cr, env.uid)
    return info


def _jrpc_error(exc, debug="", req_id=None, code=None):
    data = rpc.error_payload(exc, debug)
    is_auth = isinstance(exc, (Unauthorized, SessionExpired))
    status = 401 if is_auth else 200
    if code is None:
        code = 100 if is_auth else 200
    return JSONResponse(status_code=status, content={
        "jsonrpc": "2.0", "id": req_id,
        "error": {"code": code, "message": data["message"] or "Odoo Server Error", "data": data},
    })


def _rpc_result(result, req_id):
    return JSONResponse({"jsonrpc": "2.0", "id": req_id, "result": result})


# ---------------------------------------------------------------------------
# Pages & session
# ---------------------------------------------------------------------------
@app.get("/")
async def root(request: Request):
    conn = _conn()
    try:
        env, _ = _open_env(conn, request)
        return RedirectResponse("/odoo" if env else "/web/login")
    finally:
        conn.close()


@app.get("/odoo")
async def webclient(request: Request):
    conn = _conn()
    try:
        env, _ = _open_env(conn, request)
        if env is None:
            return RedirectResponse("/web/login")
        conn.commit()
    finally:
        conn.close()
    return FileResponse(str(WEB_DIR / "index.html"), media_type="text/html", headers={"Cache-Control": "no-store"})


@app.get("/web/login")
async def login_page(request: Request):
    conn = _conn()
    try:
        env, _ = _open_env(conn, request)
        if env is not None:
            return RedirectResponse("/odoo")
    finally:
        conn.close()
    return FileResponse(str(WEB_DIR / "login.html"), media_type="text/html", headers={"Cache-Control": "no-store"})


@app.get("/favicon.ico")
async def favicon():
    return Response(status_code=204)


@app.get("/web/version")
@app.post("/web/version")
async def web_version():
    return JSONResponse(VERSION_PAYLOAD)


@app.post("/web/webclient/version_info")
async def version_info(request: Request):
    body = await _body(request)
    return _rpc_result(VERSION_PAYLOAD, body.get("id"))


@app.post("/web/session/authenticate")
async def authenticate(request: Request):
    body = await _body(request)
    req_id = body.get("id")
    params = body.get("params") if isinstance(body.get("params"), dict) else body
    login = str(params.get("login") or params.get("username") or "").strip()
    password = str(params.get("password") or "")
    conn = _conn()
    try:
        row = conn.execute("SELECT id, password, active FROM res_users WHERE lower(login)=lower(?)", (login,)).fetchone()
        if not row or not row["active"] or not base.verify_password(password, row["password"] or ""):
            raise Unauthorized("Invalid username or password. Please try again.")
        sid = secrets.token_urlsafe(32)
        now = now_str()
        conn.execute("INSERT INTO web_sessions (sid, uid, created_at, last_seen) VALUES (?,?,?,?)", (sid, row["id"], now, now))
        conn.execute("UPDATE res_users SET last_login=? WHERE id=?", (now, row["id"]))
        env = Env(conn, row["id"])
        info = _session_payload(env)
        conn.commit()
    except OdooError as e:
        conn.rollback()
        return _jrpc_error(e, req_id=req_id)
    except Exception as e:
        conn.rollback()
        return _jrpc_error(e, traceback.format_exc(), req_id=req_id)
    finally:
        conn.close()
    resp = _rpc_result(info, req_id)
    resp.set_cookie(COOKIE_NAME, sid, httponly=True, samesite="lax", max_age=COOKIE_MAX_AGE, path="/")
    return resp


@app.post("/web/session/logout")
async def logout(request: Request):
    body = await _body(request)
    conn = _conn()
    try:
        sid = request.cookies.get(COOKIE_NAME)
        if sid:
            conn.execute("DELETE FROM web_sessions WHERE sid=?", (sid,))
            conn.commit()
    finally:
        conn.close()
    resp = _rpc_result(True, body.get("id"))
    resp.delete_cookie(COOKIE_NAME, path="/")
    return resp


@app.post("/web/session/get_session_info")
async def session_info(request: Request):
    body = await _body(request)
    req_id = body.get("id")
    conn = _conn()
    try:
        env, _sid = _open_env(conn, request)
        if env is None:
            raise SessionExpired("Your session has expired. Please log in again.")
        info = _session_payload(env)
        conn.commit()
        return _rpc_result(info, req_id)
    except OdooError as e:
        conn.rollback()
        return _jrpc_error(e, req_id=req_id, code=100)
    except Exception as e:
        conn.rollback()
        return _jrpc_error(e, traceback.format_exc(), req_id=req_id)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# ORM RPC
# ---------------------------------------------------------------------------
@app.post("/web/dataset/call_kw")
async def call_kw_endpoint(request: Request):
    body = await _body(request)
    req_id = body.get("id")
    params = body.get("params") if isinstance(body.get("params"), dict) else {}
    model, method = params.get("model"), params.get("method")
    args = params.get("args") if isinstance(params.get("args"), list) else []
    kwargs = dict(params.get("kwargs") or {}) if isinstance(params.get("kwargs"), dict) else {}
    conn = _conn()
    try:
        env, _sid = _open_env(conn, request)
        if env is None:
            raise SessionExpired("Your session has expired. Please log in again.")
        ctx = kwargs.pop("context", None)
        if isinstance(ctx, dict):
            env = Env(conn, env.uid, env.su, {**env.context, **ctx})
        result = rpc.call_kw(env, model, method, args, kwargs)
        conn.commit()
        return _rpc_result(result, req_id)
    except OdooError as e:
        conn.rollback()
        return _jrpc_error(e, req_id=req_id, code=100 if isinstance(e, SessionExpired) else None)
    except Exception as e:
        conn.rollback()
        return _jrpc_error(e, traceback.format_exc(), req_id=req_id)
    finally:
        conn.close()


@app.post("/web/action/load")
async def action_load(request: Request):
    body = await _body(request)
    req_id = body.get("id")
    params = body.get("params") if isinstance(body.get("params"), dict) else {}
    xmlid = params.get("action_id") or params.get("action") or ""
    conn = _conn()
    try:
        env, _sid = _open_env(conn, request)
        if env is None:
            raise SessionExpired("Your session has expired. Please log in again.")
        result = padcare_data.get_action(xmlid, env)
        conn.commit()
        return _rpc_result(result, req_id)
    except OdooError as e:
        conn.rollback()
        return _jrpc_error(e, req_id=req_id, code=100 if isinstance(e, SessionExpired) else None)
    except Exception as e:
        conn.rollback()
        return _jrpc_error(e, traceback.format_exc(), req_id=req_id)
    finally:
        conn.close()


@app.get("/web/content/{att_id}")
async def web_content(att_id: int, request: Request, download: bool = False):
    conn = _conn()
    try:
        env, _sid = _open_env(conn, request)
        if env is None:
            return JSONResponse({"error": "Session expired"}, status_code=401)
        env["ir.attachment"].browse([att_id]).read(["id"])
        meta = base.attachment_content(env, att_id)
        if not meta:
            return JSONResponse({"error": "Attachment not found"}, status_code=404)
        if meta["res_model"] and meta["res_id"] and meta["res_model"] in __import__("server.orm", fromlist=["registry"]).registry:
            env[meta["res_model"]].browse([int(meta["res_id"])]).read(["id"])
        conn.commit()
    except OdooError as e:
        conn.rollback()
        return JSONResponse({"error": e.message, "name": e.rpc_name}, status_code=e.http_status)
    except Exception as e:
        conn.rollback()
        return JSONResponse({"error": str(e)}, status_code=500)
    finally:
        conn.close()
    name = (meta["name"] or "document.pdf").replace('"', "").replace("\r", " ").replace("\n", " ")
    ascii_name = name.encode("ascii", "ignore").decode() or "document.pdf"
    from urllib.parse import quote
    disp = "attachment"
    return Response(content=meta["content"], media_type=meta["mimetype"] or "application/octet-stream",
                    headers={"Content-Disposition": 'attachment; filename="%s"; filename*=UTF-8\'\'%s' % (
                        ascii_name, quote(name))})


# ---------------------------------------------------------------------------
# External JSON-2 API
# ---------------------------------------------------------------------------
def _json2_error(exc, status, debug=""):
    return JSONResponse(status_code=status, content=rpc.error_payload(exc, debug))


@app.post("/json/2/{model}/{method}")
async def json2(model: str, method: str, request: Request):
    auth = request.headers.get("authorization") or ""
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    conn = _conn()
    try:
        if not token:
            raise Unauthorized("Missing API key. Send 'Authorization: bearer <api_key>'.")
        uid = base.resolve_api_key(Env(conn, 1, True), token)
        if not uid:
            raise Unauthorized("Invalid or expired API key.")
        env = Env(conn, uid)
        body = await _body(request)
        ctx = body.get("context")
        if isinstance(ctx, dict):
            env = Env(conn, uid, False, dict(ctx))
        result = rpc.json2_call(env, model, method, body)
        conn.commit()
        return JSONResponse(content=result)
    except OdooError as e:
        conn.rollback()
        return _json2_error(e, e.http_status, traceback.format_exc())
    except Exception as e:
        conn.rollback()
        return _json2_error(e, 500, traceback.format_exc())
    finally:
        conn.close()


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PADCARE_PORT", "8069"))
    print("PadCareOne ERP starting on http://127.0.0.1:%d (login: admin / onboarding / legal / cs / finance / ceo, password padcare@123)" % port)
    uvicorn.run("server.main:app", host="127.0.0.1", port=port, log_level="info")
