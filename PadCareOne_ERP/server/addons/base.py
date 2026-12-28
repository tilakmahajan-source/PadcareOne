"""Base addon: users, groups, ACL, record rules, sequences, attachments and API keys."""
import base64
import binascii
import datetime
import hashlib
import hmac
import json
import secrets

from .. import orm
from ..errors import AccessError, UserError, ValidationError
from ..orm import (
    BaseModel, Boolean, Char, Date, Datetime, Integer, JsonList, Many2many, Many2one,
    Monetary, One2many, Selection, Text, VirtualField, api_model, now_str, user_has_group,
)

# ---------------------------------------------------------------------------
# Passwords & helpers
# ---------------------------------------------------------------------------
PBKDF2_ITERATIONS = 120000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return "pbkdf2_sha256$%d$%s$%s" % (PBKDF2_ITERATIONS, salt, dk.hex())


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt, digest = (stored or "").split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", (password or "").encode("utf-8"), salt.encode("utf-8"), int(iters))
        return hmac.compare_digest(dk.hex(), digest)
    except Exception:
        return False


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _hash_password_vals(vals, partial=False):
    """Hash a plain 'password' value written through the ORM (create / write)."""
    vals = dict(vals)
    if "password" in vals:
        pw = vals.get("password")
        if pw is None or pw is False or str(pw) == "":
            if partial:
                vals.pop("password", None)
        elif not str(pw).startswith("pbkdf2_sha256$"):
            vals["password"] = hash_password(str(pw))
    return vals


def user_group_ids(cr, uid):
    gids = set()
    rows = cr.execute("SELECT gid FROM res_groups_users_rel WHERE user_id=?", (uid,)).fetchall()
    frontier = [r[0] for r in rows]
    while frontier:
        gid = frontier.pop()
        if gid in gids:
            continue
        gids.add(gid)
        for r in cr.execute("SELECT hid FROM res_groups_implied_rel WHERE gid=?", (gid,)).fetchall():
            if r[0] not in gids:
                frontier.append(r[0])
    return gids


def user_group_codes(cr, uid):
    gids = user_group_ids(cr, uid)
    if not gids:
        return []
    rows = cr.execute(
        "SELECT code FROM res_groups WHERE id IN (%s) ORDER BY id" % ",".join("?" * len(gids)), list(gids)
    ).fetchall()
    return [r[0] for r in rows]


def _role_summary(self):
    if not self:
        return ""
    if not self.id:
        return ""
    uid = self.id
    rows = self.env.cr.execute(
        "SELECT g.name FROM res_groups g JOIN res_groups_users_rel r ON r.gid=g.id WHERE r.user_id=? ORDER BY g.id", (uid,)
    ).fetchall()
    names = [r[0] for r in rows]
    if names:
        return ", ".join(names)
    return getattr(self, "job_title", "") or ""


def _group_member_pairs(self):
    if not self.id:
        return []
    rows = self.env.cr.execute(
        "SELECT u.id, u.name FROM res_users u JOIN res_groups_users_rel r ON r.user_id=u.id WHERE r.gid=? ORDER BY u.name", (self.id,)
    ).fetchall()
    return [[r[0], r[1]] for r in rows]


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class ResUsers(BaseModel):
    _name = "res.users"
    _description = "User"
    _rec_name = "name"
    _order = "name, id"
    _inherit = ["mail.thread"]
    _track = ["name", "login", "email", "job_title", "phone", "active"]
    _unique_fields = ["login"]

    login = Char("Login", required=True)
    password = Char("Password", required=True, private=True)
    name = Char("Name", required=True)
    email = Char("Email")
    job_title = Char("Job Position")
    phone = Char("Phone")
    active = Boolean("Active", default=True)
    last_login = Datetime("Last Login", readonly=True)
    group_ids = Many2many("res.groups", relation="res_groups_users_rel", column1="user_id", column2="gid", string="Groups")
    role_summary = VirtualField("Effective Roles", "char", _role_summary)

    def _check_password(self, password):
        self.ensure_one()
        return verify_password(password or "", self.password)

    def _prepare_create_vals(self, vals):
        return _hash_password_vals(vals, partial=False)

    def _prepare_vals(self, vals):
        return _hash_password_vals(vals, partial=True)

    def _after_create(self, vals):
        self._log_event("User created", "%s (%s) was added to PadCareOne." % (self.name, self.login), "good")

    def has_group(self, code):
        if not self:
            return False
        uid = self.id or self.env.uid
        return user_has_group(self.env.with_user(uid), code, allow_admin=False)

    @api_model
    def get_session_info(self):
        env = self.env
        user = env["res.users"].sudo().browse([env.uid])
        row = env.cr.execute("SELECT login, name, email, job_title, active FROM res_users WHERE id=?", (env.uid,)).fetchone()
        if not row or not row["active"]:
            return None
        codes = user_group_codes(env.cr, env.uid)
        is_admin = "padcareone.group_admin" in codes
        primary = ""
        for c in codes:
            if c != "base.group_user":
                g = env.cr.execute("SELECT name FROM res_groups WHERE code=?", (c,)).fetchone()
                if g:
                    primary = g[0]
                    break
        return {
            "uid": env.uid,
            "login": row["login"],
            "name": row["name"],
            "email": row["email"] or "",
            "job_title": row["job_title"] or "",
            "groups": codes,
            "is_admin": is_admin,
            "role_label": primary or ("Administrator" if is_admin else "User"),
            "user_context": {"lang": "en_US", "tz": "Asia/Kolkata", "uid": env.uid},
            "server_version": "20.0-padcareone",
            "db": "padcareone",
        }

    def action_update_profile(self, vals):
        self.ensure_one()
        env = self.env
        if self.id != env.uid and not user_has_group(env, "padcareone.group_admin"):
            raise AccessError("You can only edit your own profile.")
        allowed = {}
        for k in ("name", "email", "job_title", "phone"):
            if k in (vals or {}):
                allowed[k] = str(vals[k] or "").strip()
        if "name" in allowed and not allowed["name"]:
            raise UserError("Name cannot be empty.")
        if allowed:
            self.sudo().write(allowed)
        return self.sudo().get_session_info()

    def action_change_password(self, old_password, new_password):
        self.ensure_one()
        env = self.env
        if self.id != env.uid:
            raise AccessError("You can only change your own password.")
        if not self._check_password(old_password):
            raise UserError("The current password is incorrect.")
        if len(new_password or "") < 6:
            raise UserError("The new password must be at least 6 characters long.")
        self.sudo().write({"password": hash_password(new_password)})
        return True

    def action_generate_api_key(self, name="API key", duration_days=30):
        self.ensure_one()
        env = self.env
        if self.id != env.uid and not user_has_group(env, "padcareone.group_admin"):
            raise AccessError("You can only generate API keys for your own account.")
        name = (name or "").strip()
        if not name:
            raise UserError("Give the API key a description (e.g. 'Zoho sync').")
        try:
            days = int(duration_days or 30)
        except (TypeError, ValueError):
            raise UserError("Duration must be a number of days.")
        if days < 1 or days > 90:
            raise UserError("API key duration must be between 1 and 90 days (short-lived keys are safer).")
        token = "pc_" + secrets.token_urlsafe(24)
        exp = (datetime.date.today() + datetime.timedelta(days=days)).isoformat()
        env["res.api.key"].sudo().create({
            "name": name, "user_id": self.id, "key_hash": _sha256(token),
            "key_prefix": token[:10] + "…", "scope": "rpc", "expiration_date": exp, "created_at": now_str(),
        })
        return {"key": token, "name": name, "expiration_date": exp}

    def get_my_api_keys(self):
        self.ensure_one()
        env = self.env
        if self.id != env.uid and not user_has_group(env, "padcareone.group_admin"):
            raise AccessError("You can only list your own API keys.")
        rows = env.cr.execute(
            "SELECT id, name, key_prefix, scope, expiration_date, created_at FROM res_api_key WHERE user_id=? ORDER BY id DESC",
            (self.id,),
        ).fetchall()
        today = datetime.date.today().isoformat()
        return [{
            "id": r["id"], "name": r["name"], "key_prefix": r["key_prefix"], "scope": r["scope"],
            "expiration_date": r["expiration_date"], "created_at": r["created_at"],
            "expired": bool(r["expiration_date"] and r["expiration_date"] < today),
        } for r in rows]

    def action_revoke_api_key(self, key_id):
        self.ensure_one()
        env = self.env
        if self.id != env.uid and not user_has_group(env, "padcareone.group_admin"):
            raise AccessError("You can only revoke your own API keys.")
        row = env.cr.execute("SELECT id, user_id FROM res_api_key WHERE id=?", (int(key_id),)).fetchone()
        if not row or row["user_id"] != self.id:
            raise UserError("API key not found.")
        env.cr.execute("DELETE FROM res_api_key WHERE id=?", (row["id"],))
        return True


class ResGroups(BaseModel):
    _name = "res.groups"
    _description = "Access Group"
    _rec_name = "name"
    _order = "category, id"
    _unique_fields = ["code"]

    name = Char("Name", required=True)
    code = Char("External ID", required=True, help="XML-id style code, e.g. padcareone.group_legal")
    category = Char("Category", default="PadCareOne")
    description = Text("Description")
    active = Boolean("Active", default=True)
    implied_ids = Many2many("res.groups", relation="res_groups_implied_rel", column1="gid", column2="hid", string="Implied Groups")
    member_ids = VirtualField("Members", "json", _group_member_pairs)

    def _prepare_create_vals(self, vals):
        if vals.get("code") and not vals.get("name"):
            vals["name"] = vals["code"].split(".")[-1]
        return vals


class IrModelAccess(BaseModel):
    _name = "ir.model.access"
    _description = "Model Access"
    _rec_name = "name"
    _order = "model, id"

    name = Char("Name", required=True)
    model = Char("Model", required=True, help="Technical model name, e.g. padcare.customer")
    group_id = Many2one("res.groups", string="Group", required=True)
    perm_read = Boolean("Read", default=True)
    perm_write = Boolean("Write", default=True)
    perm_create = Boolean("Create", default=False)
    perm_unlink = Boolean("Delete", default=False)

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        if not vals.get("name") and vals.get("model"):
            vals["name"] = "%s (%s)" % (vals.get("model"), vals.get("group_id") or "")
        if vals.get("model") and vals["model"] not in orm.registry:
            raise UserError("Unknown model %r" % vals["model"])
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        if "model" in vals and vals["model"] not in orm.registry:
            raise UserError("Unknown model %r" % vals["model"])
        return vals


def normalize_domain_text(text):
    if isinstance(text, (list, tuple)):
        value = list(text)
    else:
        s = (text or "").strip()
        if not s:
            return "[]"
        try:
            value = json.loads(s)
        except Exception:
            try:
                import ast
                value = ast.literal_eval(s)
            except Exception:
                raise UserError('Domain must be a JSON list like [["state", "=", "legal"]]')
    if not isinstance(value, (list, tuple)):
        raise UserError("Domain must be a list of conditions.")

    def conv(v):
        if isinstance(v, (list, tuple)):
            return [conv(x) for x in v]
        if isinstance(v, (datetime.date, datetime.datetime)):
            return v.isoformat()
        return v

    return json.dumps(conv(value))


def validate_rule_domain(model, domain_json):
    cls = orm.registry.get(model)
    if not cls:
        raise UserError("Unknown model %r" % model)
    try:
        dom = json.loads(domain_json or "[]")
    except Exception:
        raise UserError("Invalid domain JSON.")
    if not isinstance(dom, list):
        raise UserError("Domain must be a JSON list.")

    def walk(tokens):
        for tok in tokens:
            if isinstance(tok, str):
                if tok not in ("&", "|", "!"):
                    raise UserError("Invalid domain operator %r" % tok)
                continue
            if not isinstance(tok, list) or len(tok) < 2:
                raise UserError("Invalid domain condition %r" % (tok,))
            parts = str(tok[0]).split(".")
            cur = cls
            for i, p in enumerate(parts):
                if p == "id":
                    if i != len(parts) - 1:
                        raise UserError("Invalid field path %r" % tok[0])
                    break
                f = cur._fields.get(p)
                if f is None:
                    raise UserError("Unknown field %r in domain for %s" % (p, cur._name))
                if isinstance(f, Many2one):
                    cur = orm.registry[f.comodel_name]
                elif isinstance(f, (One2many, Many2many)):
                    raise UserError("Field %r cannot be used in a record rule domain" % p)
                elif i != len(parts) - 1:
                    raise UserError("Invalid field path %r in domain" % tok[0])

    walk(dom)


class IrRule(BaseModel):
    _name = "ir.rule"
    _description = "Record Rule"
    _rec_name = "name"
    _order = "model, id"

    name = Char("Name", required=True)
    model = Char("Model", required=True, help="Technical model name, e.g. padcare.onboarding")
    domain_force = Text("Domain", required=True, help='JSON conditions, e.g. [["legal_approved", "=", true]]')
    group_ids = Many2many("res.groups", relation="rule_group_rel", column1="rule_id", column2="gid", string="Groups")
    perm_read = Boolean("Read", default=True)
    perm_write = Boolean("Write", default=True)
    perm_create = Boolean("Create", default=True)
    perm_unlink = Boolean("Delete", default=True)
    active = Boolean("Active", default=True)
    is_global = Boolean("Global (applies to everybody)", readonly=True)

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        if "domain_force" in vals:
            vals["domain_force"] = normalize_domain_text(vals["domain_force"])
            if vals.get("model"):
                validate_rule_domain(vals["model"], vals["domain_force"])
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        if "domain_force" in vals or "model" in vals:
            model = vals.get("model") or self.model
            if "model" in vals and vals["model"] not in orm.registry:
                raise UserError("Unknown model %r" % vals["model"])
            if "domain_force" in vals:
                vals["domain_force"] = normalize_domain_text(vals["domain_force"])
            validate_rule_domain(model, vals.get("domain_force") or self.domain_force)
        return vals

    def _refresh_global(self):
        self.env.cr.execute(
            "UPDATE ir_rule SET is_global = CASE WHEN EXISTS(SELECT 1 FROM rule_group_rel WHERE rule_id=?) THEN 0 ELSE 1 END WHERE id=?",
            (self.id, self.id),
        )

    def _after_create(self, vals):
        self._refresh_global()

    def _after_write(self, vals):
        self._refresh_global()


class IrSequence(BaseModel):
    _name = "ir.sequence"
    _description = "Sequence"
    _rec_name = "name"
    _order = "code"

    name = Char("Name", required=True)
    code = Char("Code", required=True)
    prefix = Char("Prefix")
    suffix = Char("Suffix")
    padding = Integer("Padding", default=4)
    next_number = Integer("Next Number", default=1)
    _unique_fields = ["code"]

    @api_model
    def next_by_code(self, code):
        env = self.env
        cr = env.cr
        row = cr.execute("SELECT id, prefix, suffix, padding, next_number FROM ir_sequence WHERE code=?", (code,)).fetchone()
        if not row:
            raise UserError("No sequence found for code %r" % code)
        number = row["next_number"] or 1
        cr.execute("UPDATE ir_sequence SET next_number=? WHERE id=?", (number + 1, row["id"]))
        pad = int(row["padding"] or 0)
        numtxt = str(number).zfill(pad) if pad else str(number)
        return "%s%s%s" % (row["prefix"] or "", numtxt, row["suffix"] or "")


class IrAttachment(BaseModel):
    _name = "ir.attachment"
    _description = "Attachment"
    _rec_name = "name"
    _order = "id desc"

    name = Char("Name", required=True)
    kind = Char("Document Type", default="Document")
    res_model = Char("Resource Model")
    res_id = Integer("Resource ID")
    res_field = Char("Resource Field")
    mimetype = Char("MIME Type", default="application/pdf")
    datas = Char("File Content", private=True)
    file_size = Integer("File Size", default=0)
    description = Char("Description")
    url = VirtualField("URL", "char", lambda self: "/web/content/%s?download=true" % self.id if self.id else "")
    size_label = VirtualField("Size", "char", lambda self: _size_label(self.file_size if self else 0))
    create_date = Datetime("Uploaded On", readonly=True) if False else None


def _size_label(size):
    size = int(size or 0)
    if size < 1024:
        return "%d B" % size
    if size < 1024 * 1024:
        return "%.1f KB" % (size / 1024.0)
    return "%.1f MB" % (size / (1024.0 * 1024.0))


_MIME_BY_EXT = {
    "pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
    "txt": "text/plain", "csv": "text/csv", "json": "application/json",
    "doc": "application/msword", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _guess_mimetype(name):
    ext = (name or "").rsplit(".", 1)[-1].lower() if "." in (name or "") else ""
    return _MIME_BY_EXT.get(ext, "application/pdf")


def create_attachment(env, res_model, res_id, res_field, kind, name, datas=None, mimetype=None):
    name = (name or "").strip() or ("%s.pdf" % (kind or "Document").replace(" ", "_"))
    if "/" in name or "\\" in name:
        name = name.replace("\\", "/").split("/")[-1]
    kind = (kind or "Document").strip() or "Document"
    if datas:
        b64 = str(datas)
        if b64.startswith("data:") and ";base64," in b64:
            b64 = b64.split(";base64,", 1)[1]
        b64 = "".join(b64.split())
        try:
            raw = base64.b64decode(b64, validate=True)
        except (binascii.Error, ValueError):
            raise UserError("The file could not be uploaded (invalid base64 content).")
        b64 = base64.b64encode(raw).decode("ascii")
        size = len(raw)
    else:
        raw = ("%%PDF-1.4\n%% PadCareOne ERP simulated document\n%% File: %s\n%% Type: %s\n%%%%EOF\n" % (name, kind)).encode("utf-8")
        b64 = base64.b64encode(raw).decode("ascii")
        size = len(raw)
    mt = mimetype or _guess_mimetype(name)
    rec = env["ir.attachment"].sudo().create({
        "name": name, "kind": kind, "res_model": res_model, "res_id": res_id, "res_field": res_field,
        "mimetype": mt, "datas": b64, "file_size": size,
    })
    return rec.id


def attachment_rows(env, res_model, res_id, res_field):
    rows = env.cr.execute(
        "SELECT a.id, a.name, a.kind, a.mimetype, a.file_size, a.res_field, COALESCE(u.name,'') AS uploader, a.create_date "
        "FROM ir_attachment a LEFT JOIN res_users u ON u.id=a.create_uid "
        "WHERE a.res_model=? AND a.res_id=? AND a.res_field=? ORDER BY a.id",
        (res_model, res_id, res_field),
    ).fetchall()
    out = []
    for r in rows:
        out.append({
            "id": r["id"], "name": r["name"], "kind": r["kind"], "mimetype": r["mimetype"],
            "file_size": r["file_size"], "size_label": _size_label(r["file_size"]), "res_field": r["res_field"],
            "uploaded_by": r["uploader"], "uploaded_on": (r["create_date"] or "").replace(" ", "T"),
            "url": "/web/content/%s?download=true" % r["id"],
        })
    return out


def attachment_content(env, att_id):
    row = env.cr.execute("SELECT id, name, mimetype, datas, res_model, res_id, res_field FROM ir_attachment WHERE id=?", (att_id,)).fetchone()
    if not row:
        return None
    try:
        raw = base64.b64decode(row["datas"] or "")
    except Exception:
        raw = b""
    return {"id": row["id"], "name": row["name"], "mimetype": row["mimetype"] or "application/octet-stream", "content": raw,
            "res_model": row["res_model"], "res_id": row["res_id"], "res_field": row["res_field"]}


class ResApiKey(BaseModel):
    _name = "res.api.key"
    _description = "API Key"
    _rec_name = "name"
    _order = "id desc"

    name = Char("Description", required=True)
    user_id = Many2one("res.users", string="User", required=True)
    key_hash = Char("Key Hash", required=True, private=True)
    key_prefix = Char("Key Prefix")
    scope = Char("Scope", default="rpc")
    expiration_date = Date("Expiration Date")
    created_at = Datetime("Created On")


def resolve_api_key(env, token):
    if not token:
        return None
    h = _sha256(token.strip())
    row = env.cr.execute("SELECT id, user_id, expiration_date FROM res_api_key WHERE key_hash=?", (h,)).fetchone()
    if not row:
        return None
    if row["expiration_date"] and row["expiration_date"] < datetime.date.today().isoformat():
        return None
    u = env.cr.execute("SELECT id, active FROM res_users WHERE id=?", (row["user_id"],)).fetchone()
    if not u or not u["active"]:
        return None
    return u["id"]


def ensure_aux_tables(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS web_sessions (sid TEXT PRIMARY KEY, uid INTEGER NOT NULL, created_at TEXT, last_seen TEXT)"
    )
    conn.commit()
