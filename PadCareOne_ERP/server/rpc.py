"""RPC dispatch: Odoo-style call_kw (JSON-RPC) and external JSON-2 API calls."""
import datetime

from .errors import AccessError, NotFoundError, OdooError, UserError
from .orm import RecordSet, registry

# Class attributes that must never be callable through RPC.
_BLOCKED = {"init_schema", "sudo", "with_context", "with_user", "ensure_one"}

# Built-in RecordSet methods that may be called through RPC (Odoo ORM generics).
_GENERIC = {
    "search", "search_count", "search_read", "web_search_read", "web_read", "web_new", "read",
    "fields_get", "default_get", "name_search", "create", "write", "unlink", "exists", "browse",
}


def _jsonable(value):
    if isinstance(value, RecordSet):
        ids = list(value.ids)
        return ids[0] if len(ids) == 1 else ids
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    return value


def _resolve(env, model, method):
    """Return ('class', func) for model methods or ('generic', bound) for ORM generics."""
    cls = registry.get(model or "")
    if cls is None:
        raise UserError("Unknown model: %r" % (model,))
    if not method or str(method).startswith("_") or method in _BLOCKED:
        raise AccessError("Private or non-callable method %r cannot be called remotely." % (method,))
    func = getattr(cls, method, None)
    if callable(func):
        return "class", func
    generic = getattr(RecordSet, method, None)
    if method in _GENERIC and callable(generic):
        return "generic", generic
    raise NotFoundError("The method %r does not exist on model %r." % (method, model))


def _is_api_model(func):
    return bool(getattr(func, "_api_model", False))


def _coerce_ids(value):
    if value in (None, False):
        return []
    if isinstance(value, bool):
        raise UserError("Record ids must be a list of integers.")
    if isinstance(value, (int, str)):
        value = [value]
    if not isinstance(value, (list, tuple)):
        raise UserError("Record ids must be a list of integers.")
    out = []
    for v in value:
        if isinstance(v, bool) or v is None:
            continue
        try:
            out.append(int(v))
        except (TypeError, ValueError):
            raise UserError("Invalid record id: %r" % (v,))
    return out


def _generic_call(env, model, method, args, kwargs):
    rs = env[model]
    args = list(args or [])
    kwargs = dict(kwargs or {})
    if method in ("read", "write", "unlink", "web_read"):
        ids = _coerce_ids(args.pop(0)) if args else []
        return getattr(rs.browse(ids), method)(*args, **kwargs)
    if method == "create":
        if not args:
            raise UserError("create() requires a vals dict or list of vals dicts.")
        vals = args[0]
        return rs.create(vals)
    if method == "fields_get" and args and args[0] in ([], None):
        args.pop(0)
    if method in ("search", "search_count", "search_read", "web_search_read") and args and args[0] == []:
        args.pop(0)
    return getattr(rs, method)(*args, **kwargs)


def _generic_call_json2(env, model, method, params):
    rs = env[model]
    if method in ("read", "web_read", "write", "unlink"):
        ids = _coerce_ids(params.pop("ids", None))
        return getattr(rs.browse(ids), method)(**params)
    if method == "create":
        vals = params.get("vals_list", params.get("vals"))
        if vals is None:
            raise UserError("create() requires 'vals_list'.")
        if isinstance(vals, dict):
            vals = [vals]
        return rs.create(vals)
    return getattr(rs, method)(**params)


def call_kw(env, model, method, args=None, kwargs=None):
    """Odoo /web/dataset/call_kw dispatch."""
    kind, func = _resolve(env, model, method)
    args = list(args or [])
    kwargs = dict(kwargs or {})
    if kind == "generic":
        return _jsonable(_generic_call(env, model, method, args, kwargs))
    if _is_api_model(func):
        if args and args[0] == []:
            args = args[1:]
        return _jsonable(getattr(env[model], method)(*args, **kwargs))
    ids = []
    if args:
        first = args[0]
        if isinstance(first, (list, tuple)):
            ids = _coerce_ids(first)
            args = args[1:]
        elif isinstance(first, int) and not isinstance(first, bool):
            ids = [first]
            args = args[1:]
    recs = env[model].browse(ids)
    return _jsonable(getattr(recs, method)(*args, **kwargs))


def json2_call(env, model, method, body=None):
    """External JSON-2 API: named parameters + optional 'ids' for record methods."""
    kind, func = _resolve(env, model, method)
    params = dict(body or {})
    params.pop("context", None)
    if kind == "generic":
        return _jsonable(_generic_call_json2(env, model, method, params))
    ids = _coerce_ids(params.pop("ids", None))
    if _is_api_model(func):
        return _jsonable(getattr(env[model], method)(**params))
    recs = env[model].browse(ids)
    return _jsonable(getattr(recs, method)(**params))


def error_payload(exc, debug=""):
    """Odoo JSON-2 / JSON-RPC error data."""
    return {
        "name": getattr(exc, "rpc_name", "builtins.Exception"),
        "message": str(getattr(exc, "message", "") or exc),
        "arguments": list(getattr(exc, "args_list", [str(exc)])),
        "context": {},
        "debug": debug,
    }
