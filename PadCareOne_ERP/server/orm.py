"""A small Odoo-inspired ORM on SQLite.

Mirrors the Odoo ORM concepts used by PadCareOne ERP:
  * models declared as Python classes with ``_name``, ``_inherit``, ``_rec_name``, ``_order``
  * typed fields: Char, Text, Integer, Float, Monetary, Boolean, Date, Datetime,
    Selection, Many2one, One2many, Many2many, JsonList
  * recordsets with search / search_count / create / write / unlink / read /
    search_read / fields_get
  * Odoo-style domains (``&``, ``|``, ``!`` prefix operators and ``(field, op, value)`` leaves)
  * automatic audit columns (create_uid, create_date, write_uid, write_date)
  * model-level ACL (ir.model.access) and record rules (ir.rule) enforced here
  * field tracking (``_track``) producing mail.tracking.value rows via the mail module hook
"""
import copy
import datetime
import functools
import json
import re

from . import db as _db
from .errors import AccessError, MissingError, UserError, ValidationError

table_exists = _db.table_exists
table_columns = _db.table_columns

SUPERUSER_ID = 1
registry = {}          # model name -> model class
HOOKS = {"tracking": None}


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)


def now_str():
    return utcnow().strftime("%Y-%m-%d %H:%M:%S")


def api_model(fn):
    """Marks a model method as record-less (Odoo's @api.model)."""
    fn._api_model = True
    return fn


# ---------------------------------------------------------------------------
# Fields
# ---------------------------------------------------------------------------
class Field:
    type = "char"
    column_type = "TEXT"

    def __init__(self, string=None, required=False, readonly=False, default=None, help=None, private=False, **kw):
        self.name = None
        self.string = string
        self.required = required
        self.readonly = readonly
        self.default = default
        self.help = help
        self.private = private
        for k, v in kw.items():
            setattr(self, k, v)

    @property
    def label(self):
        return self.string or (self.name or "").replace("_", " ").title()

    def default_value(self):
        d = self.default
        if callable(d):
            return d()
        if d is None:
            return False if self.type in ("boolean", "selection", "many2one", "date", "datetime") else ("" if self.type in ("char", "text") else (0 if self.type == "integer" else (0.0 if self.type in ("float", "monetary") else ([] if self.type == "jsonlist" else False))))
        return copy.deepcopy(d)

    def is_empty(self, value):
        if isinstance(value, (list, tuple)):
            return len(value) == 0
        return value is None or value is False or value == ""

    def to_python(self, value):
        return value

    def to_db(self, value):
        return value

    def to_json(self, value, env=None):
        return value

    def describe(self):
        d = {"type": self.type, "string": self.label, "required": bool(self.required), "readonly": bool(self.readonly)}
        if self.help:
            d["help"] = self.help
        return d


class Char(Field):
    type = "char"

    def to_python(self, value):
        return "" if value is None else str(value)

    def to_db(self, value):
        if value is None or value is False:
            return None
        s = str(value)
        return s if s != "" else None

    def is_empty(self, value):
        return value is None or value is False or value == ""

    def to_json(self, value, env=None):
        return "" if value is None else str(value)


class Text(Char):
    type = "text"


class Integer(Field):
    type = "integer"
    column_type = "INTEGER"

    def to_python(self, value):
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    def to_db(self, value):
        if value is None or value is False or value == "":
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            raise UserError("Invalid integer value: %r" % (value,))

    def to_json(self, value, env=None):
        return int(value or 0)


class Float(Field):
    type = "float"
    column_type = "REAL"

    def to_python(self, value):
        try:
            return float(value or 0.0)
        except (TypeError, ValueError):
            return 0.0

    def to_db(self, value):
        if value is None or value is False or value == "":
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            raise UserError("Invalid number: %r" % (value,))

    def to_json(self, value, env=None):
        return float(value or 0.0)


class Monetary(Float):
    type = "monetary"


class Boolean(Field):
    type = "boolean"
    column_type = "INTEGER"

    def to_python(self, value):
        return bool(value)

    def to_db(self, value):
        if isinstance(value, str):
            return 1 if value.strip().lower() in ("1", "true", "yes", "on") else 0
        return 1 if value else 0

    def to_json(self, value, env=None):
        return bool(value)


class Date(Field):
    type = "date"

    def to_python(self, value):
        if not value:
            return False
        if isinstance(value, datetime.datetime):
            return value.date()
        if isinstance(value, datetime.date):
            return value
        try:
            return datetime.date.fromisoformat(str(value)[:10])
        except ValueError:
            return False

    def to_db(self, value):
        if not value:
            return None
        if isinstance(value, datetime.datetime):
            return value.date().isoformat()
        if isinstance(value, datetime.date):
            return value.isoformat()
        s = str(value).strip()
        if not s:
            return None
        try:
            return datetime.date.fromisoformat(s[:10]).isoformat()
        except ValueError:
            raise UserError("Invalid date value: %r (expected YYYY-MM-DD)" % (value,))

    def to_json(self, value, env=None):
        if isinstance(value, (datetime.date, datetime.datetime)):
            return value.strftime("%Y-%m-%d")
        if not value:
            return False
        return str(value)[:10]


class Datetime(Field):
    type = "datetime"

    def to_python(self, value):
        if not value:
            return False
        if isinstance(value, datetime.datetime):
            return value.replace(tzinfo=None, microsecond=0)
        s = str(value).strip().replace("T", " ").rstrip("Z")
        for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.datetime.strptime(s[:26], fmt).replace(microsecond=0)
            except ValueError:
                continue
        return False

    def to_db(self, value):
        if not value:
            return None
        dt = self.to_python(value)
        if not dt:
            raise UserError("Invalid datetime value: %r" % (value,))
        return dt.strftime("%Y-%m-%d %H:%M:%S")

    def to_json(self, value, env=None):
        if isinstance(value, datetime.datetime):
            return value.strftime("%Y-%m-%dT%H:%M:%S")
        if not value:
            return False
        return str(value).replace(" ", "T")[:19]


class Selection(Field):
    type = "selection"

    def __init__(self, selection=None, **kw):
        super().__init__(**kw)
        self.selection = list(selection or [])

    def keys(self):
        return [s[0] for s in self.selection]

    def label_for(self, key):
        for k, v in self.selection:
            if k == key:
                return v
        return key or ""

    def to_python(self, value):
        return value if value not in (None, False) else False

    def to_db(self, value, validate=True):
        if value is None or value is False or value == "":
            return None
        if validate and value not in self.keys():
            raise ValidationError("Wrong value for '%s': %r" % (self.label, value))
        return value

    def to_json(self, value, env=None):
        return value if value not in (None, False) else False

    def describe(self):
        d = super().describe()
        d["selection"] = [[k, v] for k, v in self.selection]
        return d


class JsonList(Field):
    type = "json"

    def to_python(self, value):
        if value is None or value is False or value == "":
            return []
        if isinstance(value, list):
            return value
        try:
            return json.loads(value)
        except Exception:
            return []

    def to_db(self, value):
        if value is None or value is False:
            return "[]"
        if isinstance(value, str):
            # already JSON or a plain scalar list?
            try:
                value = json.loads(value)
            except Exception:
                value = [value]
        if not isinstance(value, (list, tuple)):
            raise UserError("Expected a list of values")
        return json.dumps(list(value))

    def to_json(self, value, env=None):
        return self.to_python(value)


class Many2one(Field):
    type = "many2one"
    column_type = "INTEGER"

    def __init__(self, comodel_name=None, **kw):
        super().__init__(**kw)
        self.comodel_name = comodel_name

    def _target_id(self, value):
        if value is None or value is False or value == "":
            return None
        if isinstance(value, (list, tuple)):
            value = value[0] if value else None
            if not value:
                return None
        try:
            return int(value)
        except (TypeError, ValueError):
            raise UserError("Invalid record id for '%s': %r" % (self.label, value))

    def to_python(self, value):
        return value

    def to_db(self, value):
        return self._target_id(value)

    def to_json(self, value, env=None):
        return value

    def describe(self):
        d = super().describe()
        d["relation"] = self.comodel_name
        return d


class _X2Many(Field):
    def __init__(self, comodel_name=None, relation=None, column1=None, column2=None, **kw):
        super().__init__(**kw)
        self.comodel_name = comodel_name
        self.relation = relation
        self.column1 = column1
        self.column2 = column2

    def describe(self):
        d = super().describe()
        d["relation"] = self.comodel_name
        return d


class One2many(_X2Many):
    type = "one2many"

    def __init__(self, comodel_name=None, inverse_name=None, **kw):
        super().__init__(comodel_name, **kw)
        self.inverse_name = inverse_name

    def describe(self):
        d = super().describe()
        d["relation_field"] = self.inverse_name
        return d


class Many2many(_X2Many):
    type = "many2many"


class VirtualField:
    """Read-only computed value exposed through fields_get/read but not stored."""

    def __init__(self, string=None, ftype="json", fn=None, help=None):
        self.name = None
        self.string = string
        self.type = ftype
        self.fn = fn
        self.help = help

    def describe(self):
        d = {"type": self.type, "string": self.string or self.name, "readonly": True}
        if self.help:
            d["help"] = self.help
        return d


# ---------------------------------------------------------------------------
# Model metaclass & base model
# ---------------------------------------------------------------------------
class MetaModel(type):
    def __new__(mcs, name, bases, attrs):
        fields = {}
        vfields = {}
        for b in bases:
            fields.update(getattr(b, "_fields", {}) or {})
            vfields.update(getattr(b, "_virtual_fields", {}) or {})
        for k, v in list(attrs.items()):
            if isinstance(v, Field):
                v.name = k
                fields[k] = v
                attrs.pop(k)
            elif isinstance(v, VirtualField):
                v.name = k
                vfields[k] = v
                attrs.pop(k)
        attrs["_fields"] = fields
        attrs["_virtual_fields"] = vfields
        inherit = attrs.get("_inherit") or []
        if isinstance(inherit, str):
            inherit = [inherit]
        cls = super().__new__(mcs, name, bases, attrs)
        cls._inherit = list(inherit)
        mail = "_mail_thread" in attrs and attrs.get("_mail_thread") is not None
        cls._mail_thread = bool(("mail.thread" in inherit) or (mail and attrs.get("_mail_thread")) or any(getattr(b, "_mail_thread", False) for b in bases))
        if not attrs.get("_abstract") and cls.__name__ not in ("BaseModel", "MailThread"):
            if "_table" not in attrs or not attrs.get("_table"):
                cls._table = (cls._name or name).replace(".", "_")
            for fname, f in cls._fields.items():
                if isinstance(f, Many2many) and not f.relation:
                    f.relation = "%s_%s_rel" % (cls._table, fname)
                    f.column1 = f.column1 or "%s_id" % cls._table
                    f.column2 = f.column2 or "%s_id" % (f.comodel_name or "x").replace(".", "_")
            if cls._name:
                registry[cls._name] = cls
        return cls


class BaseModel(metaclass=MetaModel):
    _abstract = True
    _name = None
    _description = ""
    _table = None
    _rec_name = "name"
    _order = "id"
    _inherit = []
    _mail_thread = False
    _auto_table = True
    _log_access = True
    _track = []
    _unique_fields = []
    _virtual_fields = {}
    _fields = {}

    # ---- hooks overridden by models -------------------------------------
    def _prepare_create_vals(self, vals):
        return vals

    def _after_create(self, vals):
        pass

    def _check_write(self, vals):
        pass

    def _prepare_vals(self, vals):
        return vals

    def _after_write(self, vals):
        pass

    def _check_unlink(self):
        pass

    def _display_name(self):
        rec_name = self._model_cls._rec_name
        if rec_name is False or not rec_name:
            return "%s,%s" % (self._name, self.id)
        val = getattr(self, rec_name)
        if isinstance(val, RecordSet):
            return val.display_name if val else ""
        if val is False or val is None:
            return ""
        return str(val)

    # ---- mail.thread mixin methods (see mail module hook) ----------------
    def message_post(self, body="", message_type="note", recipient=None, subtype=None):
        raise UserError("This record does not support chatter.")


# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------
class Env:
    def __init__(self, cr, uid, su=False, context=None):
        self.cr = cr
        self.uid = uid or SUPERUSER_ID
        self.su = su
        self.context = dict(context or {})
        self._groups = None

    def __getitem__(self, model_name):
        cls = registry.get(model_name)
        if cls is None:
            raise ValueError("Unknown model: %s" % model_name)
        return RecordSet(self, cls, [])

    def sudo(self):
        return Env(self.cr, self.uid, True, self.context)

    def with_user(self, uid):
        return Env(self.cr, uid, self.su, self.context)

    def user_groups(self):
        """Actual group ids of the current user (direct + implied, transitive)."""
        if self._groups is not None:
            return self._groups
        gids = set()
        rows = self.cr.execute("SELECT gid FROM res_groups_users_rel WHERE user_id=?", (self.uid,)).fetchall()
        frontier = [r[0] for r in rows]
        while frontier:
            gid = frontier.pop()
            if gid in gids:
                continue
            gids.add(gid)
            for r in self.cr.execute("SELECT hid FROM res_groups_implied_rel WHERE gid=?", (gid,)).fetchall():
                if r[0] not in gids:
                    frontier.append(r[0])
        self._groups = gids
        return gids

    @property
    def user(self):
        return self["res.users"].browse([self.uid])


# ---------------------------------------------------------------------------
# Domain -> SQL
# ---------------------------------------------------------------------------
def _leaf_sql(env, model_cls, path, op, value, alias):
    parts = path.split(".")
    if len(parts) > 1:
        field = model_cls._fields.get(parts[0])
        if not isinstance(field, Many2one):
            raise ValueError("Invalid field path %r on %s" % (path, model_cls._name))
        comodel = registry[field.comodel_name]
        inner_sql, inner_params = _leaf_sql(env, comodel, ".".join(parts[1:]), op, value, "s")
        return ('"%s"."%s" IN (SELECT "id" FROM "%s" AS "s" WHERE %s)' % (
            alias, field.name, comodel._table, inner_sql), list(inner_params))
    name = parts[0]
    if name == "id":
        field = Integer()
        field.name = "id"
        col = '"%s"."id"' % alias
    else:
        field = model_cls._fields.get(name)
        if field is None or isinstance(field, (One2many, Many2many)):
            raise ValueError("Invalid field %r on model %s" % (name, model_cls._name))
        col = '"%s"."%s"' % (alias, field.name)

    op_l = (op or "=").lower()
    if op_l in ("=", "=="):
        dbv = field.to_db(value)
        if dbv is None or dbv == "":
            return "(%s IS NULL)" % col, []
        if isinstance(field, (Char, Text)) and dbv == "":
            return "(%s IS NULL)" % col, []
        return "(%s = ?)" % col, [dbv]
    if op_l in ("!=", "<>"):
        dbv = field.to_db(value)
        if dbv is None or dbv == "":
            return "(%s IS NOT NULL)" % col, []
        return "(%s IS NULL OR %s != ?)" % (col, col), [dbv]
    if op_l in (">", ">=", "<", "<="):
        dbv = field.to_db(value)
        if dbv is None:
            return ("(%s IS NULL)" % col) if op_l in ("<", "<=") else "1=0", []
        return "(%s %s ?)" % (col, op_l), [dbv]
    if op_l in ("like", "ilike", "not like", "not ilike", "=like", "=ilike"):
        pattern = "" if value is None or value is False else str(value)
        if not op_l.startswith("="):
            pattern = "%" + pattern + "%"
        neg = op_l.startswith("not")
        sql_op = "NOT LIKE" if neg else "LIKE"
        return "(%s %s ?)" % (col, sql_op), [pattern]
    if op_l in ("in", "not in"):
        vals_in = list(value or [])
        if not vals_in:
            return ("1=1" if op_l == "not in" else "1=0"), []
        dbvals = []
        has_null = False
        for v in vals_in:
            dv = field.to_db(v, False) if isinstance(field, Selection) else field.to_db(v)
            if dv is None or dv == "":
                has_null = True
            else:
                dbvals.append(dv)
        parts_sql = []
        params = []
        if dbvals:
            parts_sql.append("%s %s (%s)" % (col, "IN" if op_l == "in" else "NOT IN", ",".join("?" * len(dbvals))))
            params += dbvals
        if has_null:
            parts_sql.append("%s IS %s" % (col, "NULL" if op_l == "in" else "NOT NULL"))
        if not parts_sql:
            return ("1=0" if op_l == "in" else "1=1"), []
        joiner = " OR " if op_l == "in" else " AND "
        return "(" + joiner.join(parts_sql) + ")", params
    raise ValueError("Unsupported operator %r" % op)


def domain_to_sql(env, model_cls, domain, alias="t"):
    """Convert an Odoo-style domain into (sql_where, params)."""
    if not domain:
        return "1=1", []
    tokens = list(domain)
    pos = {"i": 0}

    def parse_one():
        i = pos["i"]
        if i >= len(tokens):
            return "1=1", []
        tok = tokens[i]
        pos["i"] = i + 1
        if isinstance(tok, str):
            t = tok.strip().lower()
            if t == "&":
                a = parse_one()
                b = parse_one()
                return "(%s AND %s)" % (a[0], b[0]), a[1] + b[1]
            if t == "|":
                a = parse_one()
                b = parse_one()
                return "(%s OR %s)" % (a[0], b[0]), a[1] + b[1]
            if t == "!":
                a = parse_one()
                return "(NOT (%s))" % a[0], a[1]
            raise ValueError("Invalid domain token %r" % tok)
        if not isinstance(tok, (list, tuple)) or len(tok) < 2:
            raise ValueError("Invalid domain leaf %r" % (tok,))
        field_path = tok[0]
        op = tok[1]
        value = tok[2] if len(tok) > 2 else None
        return _leaf_sql(env, model_cls, field_path, op, value, alias)

    cond = parse_one()
    while pos["i"] < len(tokens):
        nxt = parse_one()
        cond = ("(%s AND %s)" % (cond[0], nxt[0]), cond[1] + nxt[1])
    return cond


def _domain_mentions(domain, field_name):
    for tok in domain or []:
        if isinstance(tok, (list, tuple)) and tok and str(tok[0]).split(".")[0] == field_name:
            return True
    return False


def _subst_uid(dom, uid):
    """Replace the '__uid__' placeholder in stored record-rule domains with the current user id."""
    if isinstance(dom, (list, tuple)):
        if len(dom) == 3 and isinstance(dom[0], str) and dom[2] == "__uid__":
            return [dom[0], dom[1], uid]
        return [_subst_uid(x, uid) for x in dom]
    return dom


def apply_record_rules(env, model_cls, domain, mode, alias="t"):
    """Return the SQL for the user domain AND active filter AND ir.rule domains."""
    parts = []
    params = []
    base_sql, base_params = domain_to_sql(env, model_cls, domain or [], alias)
    parts.append(base_sql)
    params += base_params
    if "active" in model_cls._fields and env.context.get("active_test", True) and not _domain_mentions(domain or [], "active"):
        parts.append('"%s"."active" = 1' % alias)
    if not env.su and env.uid != SUPERUSER_ID:
        parts.append("1=1")
        agents = []
        conn = env.cr
        rows = conn.execute("SELECT id, domain_force, is_global FROM ir_rule WHERE model=? AND active=1 AND perm_%s=1" % mode, (model_cls._name,)).fetchall()
        ugroups = env.user_groups()
        for r in rows:
            gids = [x[0] for x in conn.execute("SELECT gid FROM rule_group_rel WHERE rule_id=?", (r["id"],)).fetchall()]
            try:
                dom = json.loads(r["domain_force"] or "[]")
            except Exception:
                dom = []
            dom = _subst_uid(list(dom), env.uid)
            if not gids or r["is_global"]:
                sql, prm = domain_to_sql(env, model_cls, list(dom), alias)
                parts.append(sql)
                params += prm
            elif set(gids) & ugroups:
                sql, prm = domain_to_sql(env, model_cls, list(dom), alias)
                agents.append((sql, prm))
        if agents:
            or_sql = " OR ".join("(%s)" % a[0] for a in agents)
            for a in agents:
                params += a[1]
            parts.append("(" + or_sql + ")")
    return "(" + " AND ".join(parts) + ")", params


# ---------------------------------------------------------------------------
# ACL
# ---------------------------------------------------------------------------
_ACL_VERB = {"read": "access", "write": "modify", "create": "create", "unlink": "delete"}


def check_access(env, model_name, mode):
    if env.su or env.uid == SUPERUSER_ID:
        return
    col = {"read": "perm_read", "write": "perm_write", "create": "perm_create", "unlink": "perm_unlink"}[mode]
    groups = list(env.user_groups())
    allowed = False
    if groups:
        q = "SELECT 1 FROM ir_model_access WHERE model=? AND %s=1 AND group_id IN (%s) LIMIT 1" % (col, ",".join("?" * len(groups)))
        allowed = env.cr.execute(q, [model_name] + groups).fetchone() is not None
    if not allowed:
        cls = registry.get(model_name)
        desc = (cls._description if cls and cls._description else model_name)
        raise AccessError("You are not allowed to %s '%s' records." % (_ACL_VERB[mode], desc))


# ---------------------------------------------------------------------------
# Recordset
# ---------------------------------------------------------------------------
class RecordSet:
    def __init__(self, env, model_cls, ids):
        object.__setattr__(self, "env", env)
        object.__setattr__(self, "_model_cls", model_cls)
        object.__setattr__(self, "_ids", [int(i) for i in (ids or [])])
        object.__setattr__(self, "_cache", {})

    # ---- identity / container -------------------------------------------
    @property
    def ids(self):
        return list(self._ids)

    @property
    def _name(self):
        return self._model_cls._name

    def __len__(self):
        return len(self._ids)

    def __bool__(self):
        return bool(self._ids)

    def __iter__(self):
        for i in self._ids:
            yield RecordSet(self.env, self._model_cls, [i])

    def __getitem__(self, idx):
        if isinstance(idx, slice):
            return RecordSet(self.env, self._model_cls, self._ids[idx])
        return RecordSet(self.env, self._model_cls, [self._ids[idx]])

    def __contains__(self, item):
        return getattr(item, "id", item) in self._ids

    def __repr__(self):
        return "%s(%s,)" % (self._name, ", ".join(str(i) for i in self._ids))

    def __eq__(self, other):
        return isinstance(other, RecordSet) and other._model_cls is self._model_cls and other._ids == self._ids

    def __hash__(self):
        return hash((self._name, tuple(self._ids)))

    def ensure_one(self):
        if len(self._ids) != 1:
            raise ValueError("Expected singleton: %s(%s)" % (self._name, ", ".join(str(i) for i in self._ids)))
        return self

    def exists(self):
        if not self._ids:
            return self
        rows = self.env.cr.execute('SELECT id FROM "%s" WHERE id IN (%s)' % (self._model_cls._table, ",".join("?" * len(self._ids))), self._ids).fetchall()
        found = {r[0] for r in rows}
        return RecordSet(self.env, self._model_cls, [i for i in self._ids if i in found])

    def sudo(self, flag=True):
        if not flag:
            return self
        # Share the row cache so a write performed through the sudo recordset
        # also invalidates the caller's cached values (as in Odoo's env cache).
        rs = RecordSet(self.env.sudo(), self._model_cls, self._ids)
        object.__setattr__(rs, "_cache", self._cache)
        return rs

    def with_context(self, *args, **kwargs):
        ctx = dict(self.env.context)
        for a in args:
            if isinstance(a, dict):
                ctx.update(a)
        ctx.update(kwargs)
        return RecordSet(Env(self.env.cr, self.env.uid, self.env.su, ctx), self._model_cls, self._ids)

    def with_user(self, uid):
        return RecordSet(Env(self.env.cr, uid, self.env.su, dict(self.env.context)), self._model_cls, self._ids)

    def browse(self, ids):
        if isinstance(ids, (int,)):
            ids = [ids]
        return RecordSet(self.env, self._model_cls, list(ids or []))

    # ---- field access -----------------------------------------------------
    def _row(self):
        self.ensure_one()
        if not self._ids:
            return {}
        if "row" not in self._cache:
            if not self.id:
                self._cache["row"] = {}
            else:
                r = self.env.cr.execute('SELECT * FROM "%s" WHERE id=?' % self._model_cls._table, (self.id,)).fetchone()
                if r is None:
                    raise MissingError("%s(%s,) was not found." % (self._name, self.id))
                self._cache["row"] = dict(r)
        return self._cache["row"]

    @property
    def id(self):
        return self._ids[0] if self._ids else False

    @property
    def display_name(self):
        self.ensure_one()
        return self._display_name()

    def _get_field(self, name):
        self.ensure_one()
        cls = self._model_cls
        if name in cls._virtual_fields:
            vf = cls._virtual_fields[name]
            return vf.fn(self)
        field = cls._fields[name]
        if isinstance(field, One2many):
            if not self.id:
                return RecordSet(self.env, registry[field.comodel_name], [])
            comodel = registry[field.comodel_name]
            return self.env[field.comodel_name].search([(field.inverse_name, "=", self.id)], order=comodel._order)
        if isinstance(field, Many2many):
            if not self.id:
                return RecordSet(self.env, registry[field.comodel_name], [])
            rows = self.env.cr.execute('SELECT "%s" FROM "%s" WHERE "%s"=?' % (field.column2, field.relation, field.column1), (self.id,)).fetchall()
            return RecordSet(self.env, registry[field.comodel_name], [r[0] for r in rows])
        raw = self._row().get(name)
        if isinstance(field, Many2one):
            if not raw:
                return RecordSet(self.env, registry[field.comodel_name], [])
            return RecordSet(self.env, registry[field.comodel_name], [raw])
        if isinstance(field, JsonList):
            return field.to_python(raw)
        return field.to_python(raw)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        cls = object.__getattribute__(self, "_model_cls")
        fields = cls._fields
        if name in fields or name in cls._virtual_fields:
            return self._get_field(name)
        # fall through to model class methods / attributes
        attr = getattr(cls, name, None)
        if attr is None:
            raise AttributeError("'%s' object has no attribute '%s'" % (cls._name, name))
        if callable(attr):
            return functools.partial(attr, self)
        return attr

    def __setattr__(self, name, value):
        if name in ("env", "_model_cls", "_ids", "_cache"):
            object.__setattr__(self, name, value)
            return
        cls = object.__getattribute__(self, "_model_cls")
        if name in cls._fields:
            self.write({name: value})
            return
        object.__setattr__(self, name, value)

    # ---- search -----------------------------------------------------------
    def search(self, domain=None, offset=0, limit=None, order=None):
        cls = self._model_cls
        env = self.env
        check_access(env, cls._name, "read")
        where, params = apply_record_rules(env, cls, domain or [], "read")
        order_sql = self._order_sql(order)
        sql = 'SELECT "t"."id" FROM "%s" AS "t" WHERE %s ORDER BY %s' % (cls._table, where, order_sql)
        if limit is not None and limit is not False:
            sql += " LIMIT ?"
            params = list(params) + [int(limit)]
            if offset:
                sql += " OFFSET ?"
                params.append(int(offset))
        elif offset:
            sql += " LIMIT -1 OFFSET ?"
            params = list(params) + [int(offset)]
        rows = env.cr.execute(sql, params).fetchall()
        return RecordSet(env, cls, [r[0] for r in rows])

    def search_count(self, domain=None):
        cls = self._model_cls
        env = self.env
        check_access(env, cls._name, "read")
        where, params = apply_record_rules(env, cls, domain or [], "read")
        row = env.cr.execute('SELECT COUNT(*) FROM "%s" AS "t" WHERE %s' % (cls._table, where), params).fetchone()
        return int(row[0])

    def _order_sql(self, order=None):
        cls = self._model_cls
        order = order or cls._order or "id"
        if isinstance(order, (list, tuple)):
            order = ", ".join(str(o) for o in order)
        out = []
        for part in str(order).split(","):
            bits = part.strip().split()
            if not bits:
                continue
            fname = bits[0]
            if fname in ("id", "create_date", "write_date", "create_uid", "write_uid"):
                col = '"t"."%s"' % fname
            elif fname in cls._fields and not isinstance(cls._fields[fname], (One2many, Many2many)):
                col = '"t"."%s"' % fname
            else:
                continue
            direction = "DESC" if len(bits) > 1 and bits[1].lower() == "desc" else "ASC"
            out.append("%s %s" % (col, direction))
        if not out:
            out.append('"t"."id" ASC')
        return ", ".join(out)

    # ---- read / serialization ---------------------------------------------
    def _read_raw_rows(self):
        cls = self._model_cls
        if not self._ids:
            return {}
        rows = self.env.cr.execute(
            'SELECT * FROM "%s" WHERE id IN (%s)' % (cls._table, ",".join("?" * len(self._ids))), self._ids
        ).fetchall()
        return {r["id"]: dict(r) for r in rows}

    def _serialize_field(self, field, raw, web, depth, rid=None):
        env = self.env
        if rid is None:
            rid = self.id
        if isinstance(field, Many2one):
            if not raw:
                return False
            rec = RecordSet(env, registry[field.comodel_name], [raw])
            try:
                name = rec.sudo().display_name
            except Exception:
                name = ""
            return [raw, name]
        if isinstance(field, Many2many):
            if not rid:
                return []
            rows = env.cr.execute('SELECT "%s" FROM "%s" WHERE "%s"=?' % (field.column2, field.relation, field.column1), (rid,)).fetchall()
            ids = [r[0] for r in rows]
            if web:
                out = []
                for i in ids:
                    try:
                        out.append([i, RecordSet(env, registry[field.comodel_name], [i]).sudo().display_name])
                    except Exception:
                        out.append([i, ""])
                return out
            return ids
        if isinstance(field, One2many):
            if not rid:
                return []
            comodel = registry[field.comodel_name]
            rs = env[field.comodel_name].sudo().search([(field.inverse_name, "=", rid)], order=comodel._order)
            if web and depth > 0:
                return rs._web_dicts(depth=depth - 1)
            return rs.ids
        if isinstance(field, JsonList):
            return field.to_python(raw)
        return field.to_json(field.to_python(raw), env)

    def _row_dict(self, raw, fields, web, depth):
        cls = self._model_cls
        rid = raw.get("id")
        out = {"id": rid}
        names = fields if fields else [f for f in cls._fields.keys() if not cls._fields[f].private]
        for fname in names:
            field = cls._fields.get(fname)
            if field is None or field.private:
                continue
            out[fname] = self._serialize_field(field, raw.get(fname), web, depth, rid)
        # audit columns
        if cls._log_access:
            for a in ("create_uid", "create_date", "write_uid", "write_date"):
                if a in raw:
                    if a.endswith("_uid"):
                        out[a] = self._serialize_field(Many2one("res.users"), raw.get(a), web, depth, rid)
                    else:
                        out[a] = (raw.get(a) or "").replace(" ", "T") if raw.get(a) else False
        # virtual fields
        for vname, vf in cls._virtual_fields.items():
            if fields and vname not in fields:
                continue
            rec = RecordSet(self.env, cls, [raw["id"]])
            try:
                out[vname] = vf.fn(rec)
            except Exception as exc:  # keep forms robust if a computed helper fails
                out[vname] = [] if vf.type == "json" else False
        return out

    def _web_dicts(self, fields=None, depth=2):
        rows = self._read_raw_rows()
        out = []
        for rid in self._ids:
            raw = rows.get(rid)
            if raw is None:
                continue
            out.append(self._row_dict(raw, fields, True, depth))
        return out

    def read(self, fields=None):
        cls = self._model_cls
        env = self.env
        check_access(env, cls._name, "read")
        if self._ids and not env.su:
            allowed = set(RecordSet(env, cls, []).search([("id", "in", self._ids)], order="id").ids)
            missing_rule = [i for i in self._ids if i not in allowed]
            if missing_rule:
                raise AccessError("You are not allowed to access '%s' records (record rule)." % (cls._description or cls._name))
        rows = self._read_raw_rows()
        out = []
        for rid in self._ids:
            raw = rows.get(rid)
            if raw is None:
                raise MissingError("%s(%s,) was not found." % (cls._name, rid))
            out.append(self._row_dict(raw, fields, False, 0))
        return out

    def web_read(self, fields=None):
        cls = self._model_cls
        env = self.env
        check_access(env, cls._name, "read")
        if self._ids and not env.su:
            allowed = set(RecordSet(env, cls, []).search([("id", "in", self._ids)], order="id").ids)
            if any(i not in allowed for i in self._ids):
                raise AccessError("You are not allowed to access '%s' records (record rule)." % (cls._description or cls._name))
        rows = self._read_raw_rows()
        out = []
        for rid in self._ids:
            raw = rows.get(rid)
            if raw is None:
                raise MissingError("%s(%s,) was not found." % (cls._name, rid))
            out.append(self._row_dict(raw, fields, True, 2))
        return out

    def search_read(self, domain=None, fields=None, offset=0, limit=None, order=None):
        return self.search(domain, offset=offset, limit=limit, order=order).read(fields)

    def web_search_read(self, domain=None, fields=None, limit=None, offset=0, order=None):
        total = self.search_count(domain)
        if limit:
            recs = self.search(domain, offset=offset or 0, limit=limit, order=order).web_read(fields)
        else:
            recs = self.search(domain, offset=offset or 0, order=order).web_read(fields)
        return {"length": total, "records": recs}

    @api_model
    def web_new(self):
        cls = self._model_cls
        env = self.env
        check_access(env, cls._name, "create")
        vals = {}
        for fname, field in cls._fields.items():
            if isinstance(field, (One2many, Many2many)):
                continue
            vals[fname] = field.default_value()
        rec = {"id": False}
        for fname, field in cls._fields.items():
            if isinstance(field, One2many):
                rec[fname] = []
            elif isinstance(field, Many2many):
                rec[fname] = []
            elif isinstance(field, Many2one):
                v = field.to_db(vals.get(fname)) if vals.get(fname) else None
                rec[fname] = self._serialize_field(field, v, True, 1) if v else False
            else:
                raw = field.to_db(vals.get(fname))
                rec[fname] = self._serialize_field(field, raw, True, 1)
        empty = RecordSet(env, cls, [])
        for vname, vf in cls._virtual_fields.items():
            try:
                rec[vname] = vf.fn(empty)
            except Exception:
                rec[vname] = [] if vf.type == "json" else False
        return rec

    @api_model
    def fields_get(self, attributes=None):
        cls = self._model_cls
        out = {}
        for fname, field in cls._fields.items():
            if field.private:
                continue
            out[fname] = field.describe()
        for vname, vf in cls._virtual_fields.items():
            out[vname] = vf.describe()
        return out

    @api_model
    def default_get(self, fields_list=None):
        cls = self._model_cls
        check_access(self.env, cls._name, "create")
        out = {}
        for fname in (fields_list or cls._fields.keys()):
            field = cls._fields.get(fname)
            if field is None or isinstance(field, (One2many, Many2many)):
                continue
            v = field.default_value()
            out[fname] = field.to_json(field.to_python(field.to_db(v) if not isinstance(field, Boolean) else v), self.env)
        return out

    @api_model
    def name_search(self, name="", domain=None, limit=20):
        cls = self._model_cls
        dom = list(domain or [])
        if name:
            fname = cls._rec_name if cls._rec_name and cls._rec_name in cls._fields else "name"
            if fname in cls._fields:
                dom = ["|", (fname, "ilike", name), ("name", "ilike", name)] + dom
        recs = self.search(dom, limit=limit or 20)
        out = []
        for r in recs:
            try:
                out.append([r.id, r.sudo().display_name])
            except Exception:
                pass
        return out

    # ---- create -------------------------------------------------------------
    def _convert_vals(self, vals, for_create=False):
        cls = self._model_cls
        clean = {}
        m2m = {}
        errors = []
        for k, v in (vals or {}).items():
            if k == "id":
                continue
            field = cls._fields.get(k)
            if field is None:
                raise UserError("Unknown field %r on model %s" % (k, cls._name))
            if isinstance(field, One2many):
                raise UserError("Cannot write one2many field '%s' directly; use the record's own methods." % field.label)
            if isinstance(field, Many2many):
                m2m[k] = v
                continue
            if isinstance(field, Many2one):
                clean[k] = field.to_db(v)
                continue
            if isinstance(field, Boolean):
                clean[k] = field.to_db(v)
                continue
            if isinstance(field, Selection):
                clean[k] = field.to_db(v, validate=True)
                continue
            try:
                clean[k] = field.to_db(v)
            except UserError as e:
                errors.append("%s: %s" % (field.label, e.message))
        if errors:
            raise UserError("\n".join(errors))
        return clean, m2m

    @api_model
    def create(self, vals):
        if isinstance(vals, list):
            return [self.create(v) for v in vals]
        env = self.env
        cls = self._model_cls
        check_access(env, cls._name, "create")
        vals = dict(vals or {})
        vals.pop("id", None)
        # defaults for missing fields
        for fname, field in cls._fields.items():
            if fname not in vals and not isinstance(field, (One2many, Many2many)):
                v = field.default_value()
                if isinstance(field, Boolean):
                    v = bool(v)
                elif isinstance(field, (Char, Text)) and v in (None, False):
                    v = ""
                elif isinstance(field, Integer) and v in (None, False):
                    v = 0
                elif isinstance(field, Float) and v in (None, False):
                    v = 0.0
                elif isinstance(field, Selection) and v is None:
                    v = False
                vals[fname] = v
        vals = self._prepare_create_vals(vals) or vals
        clean, m2m = self._convert_vals(vals, for_create=True)
        # required validation
        missing = []
        for fname, field in cls._fields.items():
            if field.required and not isinstance(field, (One2many, Many2many)):
                v = clean.get(fname)
                if v is None or v is False or v == "":
                    missing.append(field.label)
        if missing:
            raise ValidationError("The following fields are required: " + ", ".join(missing))
        now = now_str()
        cols = list(clean.keys())
        params = [clean[c] for c in cols]
        if cls._log_access:
            cols += ["create_uid", "create_date", "write_uid", "write_date"]
            params += [env.uid, now, env.uid, now]
        try:
            if cols:
                sql = 'INSERT INTO "%s" (%s) VALUES (%s)' % (cls._table, ",".join('"%s"' % c for c in cols), ",".join("?" * len(cols)))
                cur = env.cr.execute(sql, params)
            else:
                cur = env.cr.execute('INSERT INTO "%s" DEFAULT VALUES' % cls._table)
        except Exception as exc:
            msg = str(exc)
            if "UNIQUE" in msg.upper():
                raise UserError("A record with the same unique value already exists (%s)." % (cls._description or cls._name))
            raise
        new_id = cur.lastrowid
        rec = RecordSet(env, cls, [new_id])
        for fname, value in m2m.items():
            rec._write_m2m(cls._fields[fname], value)
        rec._after_create(vals)
        # record rules for create
        if not env.su and env.uid != SUPERUSER_ID:
            allowed = RecordSet(env, cls, []).search([("id", "=", new_id)])
            if new_id not in allowed.ids:
                env.cr.execute('DELETE FROM "%s" WHERE id=?' % cls._table, (new_id,))
                raise AccessError("You are not allowed to create '%s' records (record rule)." % (cls._description or cls._name))
        return rec

    def _write_m2m(self, field, value):
        env = self.env
        table, c1, c2 = field.relation, field.column1, field.column2
        comodel = registry[field.comodel_name]
        for rid in self._ids:
            cur = env.cr
            if isinstance(value, (list, tuple)) and value and isinstance(value[0], (list, tuple)):
                for cmd in value:
                    code = cmd[0]
                    if code == 6:
                        cur.execute('DELETE FROM "%s" WHERE "%s"=?' % (table, c1), (rid,))
                        for tid in cmd[2] or []:
                            cur.execute('INSERT OR IGNORE INTO "%s" ("%s","%s") VALUES (?,?)' % (table, c1, c2), (rid, int(tid)))
                    elif code == 4:
                        cur.execute('INSERT OR IGNORE INTO "%s" ("%s","%s") VALUES (?,?)' % (table, c1, c2), (rid, int(cmd[1])))
                    elif code == 3:
                        cur.execute('DELETE FROM "%s" WHERE "%s"=? AND "%s"=?' % (table, c1, c2), (rid, int(cmd[1])))
                    elif code == 5:
                        cur.execute('DELETE FROM "%s" WHERE "%s"=?' % (table, c1), (rid,))
                    elif code == 0:
                        new = env[field.comodel_name].create(cmd[2])
                        cur.execute('INSERT OR IGNORE INTO "%s" ("%s","%s") VALUES (?,?)' % (table, c1, c2), (rid, new.id))
                    elif code == 1:
                        cur.execute('DELETE FROM "%s" WHERE "%s"=?' % (table, c1), (rid,))
                        cur.execute('INSERT OR IGNORE INTO "%s" ("%s","%s") VALUES (?,?)' % (table, c1, c2), (rid, int(cmd[1])))
            else:
                cur.execute('DELETE FROM "%s" WHERE "%s"=?' % (table, c1), (rid,))
                for tid in value or []:
                    cur.execute('INSERT OR IGNORE INTO "%s" ("%s","%s") VALUES (?,?)' % (table, c1, c2), (rid, int(tid)))

    # ---- write ----------------------------------------------------------------
    def _check_write_allowed(self, mode):
        env = self.env
        if env.su or env.uid == SUPERUSER_ID or not self._ids:
            return
        allowed = set(RecordSet(env, self._model_cls, []).search([("id", "in", self._ids)]).ids)
        missing = [i for i in self._ids if i not in allowed]
        if missing:
            raise AccessError("You are not allowed to %s '%s' records (record rule)." % (
                _ACL_VERB[mode], self._model_cls._description or self._model_cls._name))

    def write(self, vals):
        env = self.env
        cls = self._model_cls
        if not self._ids:
            return True
        check_access(env, cls._name, "write")
        if not vals:
            return True
        if not env.su:
            self._check_write(dict(vals))
            self._check_write_allowed("write")
        vals = self._prepare_vals(dict(vals)) or {}
        clean, m2m = self._convert_vals(vals)
        if not clean and not m2m:
            return True
        # required validation on written fields
        missing = []
        for fname in clean:
            field = cls._fields[fname]
            if field.required and (clean[fname] is None or clean[fname] is False or clean[fname] == ""):
                missing.append(field.label)
        if missing:
            raise ValidationError("The following fields are required: " + ", ".join(missing))
        # capture old tracked values before update
        tracked = [t for t in (cls._track or []) if t in clean]
        old_display = {t: {} for t in tracked}
        if tracked:
            rows = self._read_raw_rows()
            for rid in self._ids:
                raw = rows.get(rid, {})
                for t in tracked:
                    old_display[t][rid] = _format_track_value(env, cls._fields[t], raw.get(t))
        now = now_str()
        sets = []
        params = []
        for c, v in clean.items():
            sets.append('"%s"=?' % c)
            params.append(v)
        if cls._log_access:
            sets += ['"write_uid"=?', '"write_date"=?']
            params += [env.uid, now]
        if sets:
            # record-rule compliance was already verified in _check_write_allowed() with reads
            where = '"id" IN (%s)' % ",".join("?" * len(self._ids))
            params_all = params + self._ids
            try:
                env.cr.execute('UPDATE "%s" SET %s WHERE %s' % (cls._table, ", ".join(sets), where), params_all)
            except Exception as exc:
                if "UNIQUE" in str(exc).upper():
                    raise UserError("A record with the same unique value already exists (%s)." % (cls._description or cls._name))
                raise
        # invalidate caches
        self._cache.clear()
        for r in self:
            r._cache.clear()
        for fname, value in m2m.items():
            self._write_m2m(cls._fields[fname], value)
        self._after_write(vals)
        # tracking
        if tracked and cls._mail_thread:
            rows = self._read_raw_rows()
            for rid in self._ids:
                raw = rows.get(rid, {})
                changes = []
                for t in tracked:
                    new_d = _format_track_value(env, cls._fields[t], raw.get(t))
                    if new_d != old_display[t][rid]:
                        changes.append((t, cls._fields[t].label, old_display[t][rid], new_d))
                if changes:
                    post_tracking(env, cls._name, rid, changes)
        return True

    def unlink(self):
        env = self.env
        cls = self._model_cls
        if not self._ids:
            return True
        check_access(env, cls._name, "unlink")
        if not env.su:
            self._check_unlink()
            self._check_write_allowed("unlink")
        where = '"id" IN (%s)' % ",".join("?" * len(self._ids))
        params = list(self._ids)
        env.cr.execute('DELETE FROM "%s" WHERE %s' % (cls._table, where), params)
        self._cache.clear()
        return True

    # ---- helpers for business methods ----------------------------------------
    def _track_changes(self, changes):
        """Post a tracking message on this record with custom change rows.

        ``changes`` is a list of (field_name, field_desc, old_display, new_display).
        """
        self.ensure_one()
        cls = self._model_cls
        if not cls._mail_thread or not changes:
            return
        post_tracking(self.env, cls._name, self.id, changes)

    def action_archive(self):
        self.write({"active": False})
        return True

    def action_unarchive(self):
        self.write({"active": True})
        return True


def _format_track_value(env, field, raw):
    if isinstance(field, Many2one):
        if not raw:
            return "(empty)"
        try:
            return RecordSet(env, registry[field.comodel_name], [raw]).sudo().display_name
        except Exception:
            return str(raw)
    if isinstance(field, Selection):
        if raw in (None, False, ""):
            return "(empty)"
        return field.label_for(raw)
    if isinstance(field, Boolean):
        return "Yes" if raw else "No"
    if isinstance(field, Date):
        return field.to_json(field.to_python(raw), env) or "(empty)"
    if isinstance(field, Datetime):
        return field.to_json(field.to_python(raw), env) or "(empty)"
    if isinstance(field, JsonList):
        v = field.to_python(raw)
        return ", ".join(str(x) for x in v) if v else "(empty)"
    if isinstance(field, (Float, Monetary)):
        if raw is None:
            return "(empty)"
        f = float(raw)
        return ("%d" % f) if f == int(f) else ("%.2f" % f)
    if raw is None or raw is False or raw == "":
        return "(empty)"
    return str(raw)


def _sql_col_type(field):
    if isinstance(field, Many2one):
        return "INTEGER"
    if isinstance(field, Boolean):
        return "INTEGER"
    if isinstance(field, Integer):
        return "INTEGER"
    if isinstance(field, (Float, Monetary)):
        return "REAL"
    return "TEXT"


def init_schema(conn):
    """Create / upgrade SQLite tables for every registered model (like Odoo's _auto_init)."""
    for name, cls in registry.items():
        if not cls.__dict__.get("_auto_table", True) or getattr(cls, "_auto_table", True) is False:
            continue
        table = cls._table
        cols_def = ['"id" INTEGER PRIMARY KEY AUTOINCREMENT']
        expected = ["id"]
        for fname, field in cls._fields.items():
            if isinstance(field, (One2many, Many2many)):
                continue
            cols_def.append('"%s" %s' % (fname, _sql_col_type(field)))
            expected.append(fname)
        if cls._log_access:
            cols_def += ['"create_uid" INTEGER', '"create_date" TEXT', '"write_uid" INTEGER', '"write_date" TEXT']
            expected += ["create_uid", "create_date", "write_uid", "write_date"]
        if not table_exists(conn, table):
            conn.execute('CREATE TABLE "%s" (%s)' % (table, ", ".join(cols_def)))
        else:
            existing = table_columns(conn, table)
            for col in cols_def[1:]:
                cname = col.split('"')[1]
                if cname not in existing:
                    conn.execute('ALTER TABLE "%s" ADD COLUMN %s' % (table, col))
        for idx, uniq in enumerate(cls._unique_fields or []):
            fields = uniq if isinstance(uniq, (list, tuple)) else [uniq]
            try:
                conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS "uq_%s_%d" ON "%s" (%s)' % (table, idx, table, ", ".join('"%s"' % f for f in fields)))
            except Exception:
                pass
        # many2many relation tables
        for fname, field in cls._fields.items():
            if isinstance(field, Many2many) and field.relation:
                conn.execute(
                    'CREATE TABLE IF NOT EXISTS "%s" ("id" INTEGER PRIMARY KEY AUTOINCREMENT, "%s" INTEGER, "%s" INTEGER, UNIQUE("%s","%s"))'
                    % (field.relation, field.column1, field.column2, field.column1, field.column2)
                )
    conn.commit()


def user_has_group(env, code, allow_admin=True):
    """True if the current user belongs to the group with the given xml-id style code.

    With allow_admin=True (default) members of padcareone.group_admin pass every check,
    mirroring Odoo's superuser-like administrator. Record rules ignore this helper and
    only use the user's real group memberships.
    """
    if env.su or env.uid == SUPERUSER_ID:
        return True
    gids = env.user_groups()
    row = env.cr.execute("SELECT id FROM res_groups WHERE code=?", (code,)).fetchone()
    if row and row[0] in gids:
        return True
    if allow_admin:
        adm = env.cr.execute("SELECT id FROM res_groups WHERE code='padcareone.group_admin'").fetchone()
        if adm and adm[0] in gids:
            return True
    return False


def post_tracking(env, model_name, res_id, changes):
    fn = HOOKS.get("tracking")
    if fn:
        fn(env, model_name, res_id, changes)
