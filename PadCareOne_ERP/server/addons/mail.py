"""Mail addon: chatter (mail.thread), field tracking and followers.

Mirrors the parts of Odoo's ``mail`` module that PadCareOne uses:
  * every business record inherits the ``mail.thread`` mixin (message_post, get_chatter, follow)
  * every write on tracked fields produces a ``mail.message`` of subtype tracking with
    ``mail.tracking.value`` rows
  * users can post internal log notes or send messages to internal/external stakeholders
"""
from .. import orm
from ..errors import AccessError, MissingError, UserError
from ..orm import (
    BaseModel, Boolean, Char, Datetime, Integer, Many2one, One2many, Selection, Text,
    api_model, now_str,
)

TEAM_STAKEHOLDERS = [
    ("int:onboarding", "Onboarding Team", "Internal · Onboarding"),
    ("int:legal", "Legal Team", "Internal · Legal"),
    ("int:cs", "CS Team", "Internal · Customer Success"),
    ("int:finance", "Finance Team", "Internal · Finance"),
    ("int:ceo", "CEO", "Internal · Executive"),
]


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class MailMessage(BaseModel):
    _name = "mail.message"
    _description = "Message"
    _rec_name = "id"
    _order = "id desc"
    _log_access = False
    _track = []

    model = Char("Related Document Model", required=True)
    res_id = Integer("Related Document ID", required=True)
    message_type = Selection(
        [("notification", "System Notification"), ("comment", "Comment"), ("tracking", "Field Tracking")],
        default="notification",
    )
    subtype = Selection(
        [("log", "Record Log"), ("note", "Log Note"), ("message", "Message"), ("tracking", "Field Change")],
        default="log",
    )
    title = Char("Title")
    body = Text("Message")
    detail = Text("Detail")
    kind = Char("Kind", default="info")
    date = Datetime("Date")
    audience = Selection([("internal", "Internal"), ("external", "External")], default="internal")
    author_id = Many2one("res.users", string="Author")
    author_role = Char("Author Role")
    recipient_type = Char("Recipient Type")
    recipient_key = Char("Recipient Key")
    recipient_name = Char("Recipient Name")
    recipient_role = Char("Recipient Role")
    recipient_email = Char("Recipient Email")
    tracking_ids = One2many("mail.tracking.value", "mail_message_id", string="Tracking Values")

    @api_model
    def get_activity(self, limit=80):
        """Global activity feed: newest chatter entries on records the user may read."""
        env = self.env
        self.read(["id"]) if self._ids else None  # ACL check on mail.message
        limit = max(1, min(int(limit or 80), 300))
        rows = env.cr.execute(
            "SELECT id, model, res_id FROM mail_message ORDER BY id DESC LIMIT ?", (limit * 3,)
        ).fetchall()
        allowed = {}
        out = []
        for r in rows:
            model, res_id = r["model"], r["res_id"]
            if model not in orm.registry:
                continue
            if model not in allowed:
                try:
                    allowed[model] = set(env[model].search([]).ids)
                except AccessError:
                    allowed[model] = set()
            if res_id not in allowed[model]:
                continue
            if len(out) >= limit:
                break
            out.append(r["id"])
        recs = env["mail.message"].sudo().browse(out)
        data = recs.web_read([
            "model", "res_id", "message_type", "subtype", "title", "body", "detail", "kind", "audience",
            "author_id", "author_role", "recipient_type", "recipient_key", "recipient_name",
            "recipient_role", "recipient_email", "tracking_ids", "date",
        ])
        by_id = {d["id"]: d for d in data}
        names = {}
        ordered = []
        for mid in out:
            d = by_id.get(mid)
            if not d:
                continue
            key = (d["model"], d["res_id"])
            if key not in names:
                try:
                    names[key] = env[d["model"]].browse([d["res_id"]]).sudo().display_name
                except Exception:
                    names[key] = "%s #%s" % (d["model"], d["res_id"])
            d["record_name"] = names[key]
            ordered.append(d)
        return ordered


class MailTrackingValue(BaseModel):
    _name = "mail.tracking.value"
    _description = "Tracking Value"
    _rec_name = "field_desc"
    _order = "id"
    _log_access = False
    _track = []

    mail_message_id = Many2one("mail.message", string="Message", required=True)
    field_name = Char("Field")
    field_desc = Char("Field Description")
    old_value_char = Char("Old Value")
    new_value_char = Char("New Value")


class MailFollowers(BaseModel):
    _name = "mail.followers"
    _description = "Followers"
    _rec_name = "res_model"
    _order = "id"
    _log_access = False
    _track = []
    _unique_fields = [("res_model", "res_id", "user_id")]

    res_model = Char("Document Model", required=True)
    res_id = Integer("Document ID", required=True)
    user_id = Many2one("res.users", string="User", required=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def actor_role_label(env, uid):
    row = env.cr.execute(
        "SELECT g.name FROM res_groups g JOIN res_groups_users_rel r ON r.gid=g.id "
        "WHERE r.user_id=? AND g.code != 'base.group_user' ORDER BY g.id LIMIT 1", (uid,)
    ).fetchone()
    if row:
        return row[0]
    u = env.cr.execute("SELECT job_title FROM res_users WHERE id=?", (uid,)).fetchone()
    return (u["job_title"] if u and u["job_title"] else "") or "User"


def _linked_customer(rec):
    model = rec._name
    try:
        if model in ("padcare.customer", "padcare.sale.order", "padcare.onboarding",
                     "padcare.renewal.order", "padcare.void.order", "padcare.short.close"):
            return rec.customer_id
        if model == "padcare.renewal.order":
            return rec.base_order_id.customer_id
        if model == "padcare.void.order":
            return rec.sale_order_id.customer_id
        if model == "padcare.short.close":
            return rec.sale_order_id.customer_id
    except Exception:
        return None
    return None


def _linked_onboarding(rec):
    if rec._name == "padcare.onboarding":
        return rec
    try:
        if rec._name == "padcare.sale.order":
            onbs = rec.env["padcare.onboarding"].sudo().search([("sale_order_id", "=", rec.id)], limit=1)
            return onbs if onbs else None
        if rec._name == "padcare.renewal.order":
            onbs = rec.env["padcare.onboarding"].sudo().search([("sale_order_id", "=", rec.base_order_id.id)], limit=1)
            return onbs if onbs else None
        if rec._name in ("padcare.void.order", "padcare.short.close"):
            onbs = rec.env["padcare.onboarding"].sudo().search([("sale_order_id", "=", rec.sale_order_id.id)], limit=1)
            return onbs if onbs else None
    except Exception:
        pass
    return None


def resolve_stakeholders(rec):
    """Internal team members + external contacts available as chatter recipients."""
    out = []
    seen = set()

    def add(item):
        key = item["id"]
        if key in seen:
            return
        seen.add(key)
        out.append(item)

    for key, name, role in TEAM_STAKEHOLDERS:
        add({"id": key, "key": key, "name": name, "role": role, "email": "", "audience": "internal"})
    customer = _linked_customer(rec)
    onb = _linked_onboarding(rec)
    if onb:
        try:
            kam = (onb.cs_kam_name or "").strip()
            if kam:
                add({"id": "int:kam", "key": "int:kam", "name": kam, "role": "Internal · Key Account Manager",
                     "email": onb.cs_kam_email or "", "audience": "internal"})
            fp = (onb.cs_finance_poc_name or "").strip()
            if fp:
                add({"id": "int:financepoc", "key": "int:financepoc", "name": fp, "role": "Internal · Finance POC",
                     "email": onb.cs_finance_poc_email or "", "audience": "internal"})
        except Exception:
            pass
    if customer:
        contact_name = (customer.contact_name or "").strip()
        if contact_name:
            desig = (customer.contact_designation or "").strip()
            add({"id": "ext:contact", "key": "ext:contact", "name": contact_name,
                 "role": "External · Customer contact" + (" (%s)" % desig if desig else ""),
                 "email": customer.email or "", "audience": "external"})
        poc_name = (customer.poc_name or "").strip()
        if poc_name and poc_name.lower() != contact_name.lower():
            desig = (customer.poc_designation or "").strip()
            add({"id": "ext:poc", "key": "ext:poc", "name": poc_name,
                 "role": "External · Customer onboarding POC" + (" (%s)" % desig if desig else ""),
                 "email": customer.poc_email or "", "audience": "external"})
        site_poc = (customer.site_poc_name or "").strip()
        if site_poc and not any(x["name"].lower() == site_poc.lower() for x in out):
            add({"id": "ext:site", "key": "ext:site", "name": site_poc,
                 "role": "External · Site POC" + (" — %s" % customer.site_name if customer.site_name else ""),
                 "email": "", "audience": "external"})
    return out


def create_message(env, model, res_id, **vals):
    """Insert a mail.message row (always with sudo) and return its id."""
    payload = {
        "model": model, "res_id": res_id, "message_type": "notification", "subtype": "log",
        "kind": "info", "audience": "internal", "author_id": env.uid,
        "author_role": actor_role_label(env, env.uid), "date": now_str(),
    }
    payload.update(vals)
    rec = env["mail.message"].sudo().create(payload)
    return rec.id


def post_tracking_impl(env, model, res_id, changes):
    msg_id = create_message(
        env, model, res_id, message_type="tracking", subtype="tracking", kind="field",
    )
    env["mail.tracking.value"].sudo().create([{
        "mail_message_id": msg_id, "field_name": fname, "field_desc": fdesc,
        "old_value_char": old, "new_value_char": new,
    } for fname, fdesc, old, new in changes])


orm.HOOKS["tracking"] = post_tracking_impl


class MailThreadMixin:
    """Odoo ``mail.thread`` equivalent: chatter, followers and event logging."""

    def _follow(self, uid=None):
        env = self.env
        for rec in self:
            if not rec.id:
                continue
            try:
                env["mail.followers"].sudo().create({
                    "res_model": rec._name, "res_id": rec.id, "user_id": uid or env.uid,
                })
            except Exception:
                pass  # already following
        return True

    def _unfollow(self, uid=None):
        env = self.env
        for rec in self:
            env.cr.execute(
                "DELETE FROM mail_followers WHERE res_model=? AND res_id=? AND user_id=?",
                (rec._name, rec.id, uid or env.uid),
            )
        return True

    def action_follow(self):
        self.ensure_one()
        self.read(["id"])
        self._follow(self.env.uid)
        return True

    def action_unfollow(self):
        self.ensure_one()
        self.read(["id"])
        self._unfollow(self.env.uid)
        return True

    def _log_event(self, title, detail="", kind="info"):
        """Append a system log entry to this record's chatter (and follow it)."""
        env = self.env
        out = []
        for rec in self:
            if not rec.id:
                continue
            mid = create_message(
                env, rec._name, rec.id, subtype="log", title=(title or "").strip(),
                body=(detail or "").strip(), kind=kind or "info",
            )
            rec._follow(env.uid)
            out.append(mid)
        return out[0] if len(out) == 1 else out

    def message_post(self, body="", message_type="comment", subtype=None, recipient=None, title=None, kind=None):
        """Post a log note or a stakeholder message on this record."""
        self.ensure_one()
        env = self.env
        self.read(["id"])  # ACL + record rules
        text = (body or "").strip()
        if not text:
            raise UserError("Write a note or message before posting it to the chatter.")
        sub = subtype
        if not sub:
            if recipient:
                sub = "message"
            elif message_type == "note":
                sub = "note"
            elif message_type == "log":
                sub = "log"
            else:
                sub = "note"
        if sub == "message" and not recipient:
            raise UserError("Choose who the message should go to.")
        vals = {
            "subtype": sub,
            "message_type": "comment" if sub in ("note", "message") else "notification",
            "title": (title or "").strip() if sub == "log" else "",
            "body": text, "detail": "", "kind": kind or ("note" if sub in ("note", "message") else "info"),
            "audience": "internal",
        }
        if sub == "message":
            r = recipient or {}
            rtype = (r.get("type") or "").lower()
            if rtype == "external" or str(r.get("key", "")).startswith("ext:"):
                key = str(r.get("key") or "")
                if not key.startswith("ext:"):
                    key = "ext:" + key
                st = [x for x in resolve_stakeholders(self) if x["id"] == key and x["audience"] == "external"]
                if not st:
                    raise UserError("The selected external recipient is not available on this record.")
                s = st[0]
                vals.update(audience="external", recipient_type="external", recipient_key=key,
                            recipient_name=s["name"], recipient_role=s["role"], recipient_email=s["email"])
            elif rtype == "user" or ("id" in r and rtype not in ("team", "internal")):
                try:
                    uid = int(r.get("id") or r.get("user_id"))
                except (TypeError, ValueError):
                    raise UserError("Select a valid recipient.")
                row = env.cr.execute("SELECT id, name, email, active FROM res_users WHERE id=?", (uid,)).fetchone()
                if not row or not row["active"]:
                    raise UserError("The selected recipient is not an active user.")
                vals.update(audience="internal", recipient_type="user", recipient_key=str(uid),
                            recipient_name=row["name"], recipient_role=actor_role_label(env, uid),
                            recipient_email=row["email"] or "")
            else:
                key = str(r.get("key") or r.get("id") or "")
                st = [x for x in resolve_stakeholders(self) if x["id"] == key and x["audience"] == "internal"]
                if not st:
                    raise UserError("Choose who the message should go to.")
                s = st[0]
                vals.update(audience="internal", recipient_type="team", recipient_key=key,
                            recipient_name=s["name"], recipient_role=s["role"], recipient_email=s["email"])
        mid = create_message(env, self._name, self.id, **vals)
        self._follow(env.uid)
        if vals.get("recipient_type") == "user" and vals.get("recipient_key"):
            try:
                self._follow(int(vals["recipient_key"]))
            except Exception:
                pass
        return env["mail.message"].sudo().browse([mid])

    def get_chatter(self, limit=200):
        """Chatter payload for the web client: messages, counts, followers & stakeholders."""
        self.ensure_one()
        env = self.env
        self.read(["id"])  # ACL + record rules
        limit = max(1, min(int(limit or 200), 500))
        recs = env["mail.message"].sudo().search(
            [("model", "=", self._name), ("res_id", "=", self.id)], limit=limit, order="id desc"
        )
        messages = recs.web_read([
            "model", "res_id", "message_type", "subtype", "title", "body", "detail", "kind", "audience",
            "author_id", "author_role", "recipient_type", "recipient_key", "recipient_name",
            "recipient_role", "recipient_email", "tracking_ids", "date",
        ])
        row = env.cr.execute(
            "SELECT COUNT(*) AS all_c, "
            "SUM(CASE WHEN subtype IN ('log','tracking') THEN 1 ELSE 0 END) AS log_c, "
            "SUM(CASE WHEN subtype='note' THEN 1 ELSE 0 END) AS note_c, "
            "SUM(CASE WHEN subtype='message' THEN 1 ELSE 0 END) AS message_c, "
            "SUM(CASE WHEN subtype='message' AND audience='external' THEN 1 ELSE 0 END) AS external_c "
            "FROM mail_message WHERE model=? AND res_id=?", (self._name, self.id)
        ).fetchone()
        counts = {
            "all": int(row["all_c"] or 0), "log": int(row["log_c"] or 0), "note": int(row["note_c"] or 0),
            "message": int(row["message_c"] or 0), "external": int(row["external_c"] or 0),
        }
        frows = env.cr.execute(
            "SELECT u.id, u.name FROM mail_followers f JOIN res_users u ON u.id=f.user_id "
            "WHERE f.res_model=? AND f.res_id=? ORDER BY u.name", (self._name, self.id)
        ).fetchall()
        followers = [[r["id"], r["name"]] for r in frows]
        return {
            "messages": messages,
            "counts": counts,
            "followers": followers,
            "following": any(f[0] == env.uid for f in followers),
            "stakeholders": resolve_stakeholders(self),
            "record": {"model": self._name, "id": self.id},
        }


for _cls in list(orm.registry.values()):
    if "mail.thread" in getattr(_cls, "_inherit", []) and "message_post" not in _cls.__dict__:
        for _name in ("_follow", "_unfollow", "action_follow", "action_unfollow", "_log_event",
                      "message_post", "get_chatter"):
            setattr(_cls, _name, getattr(MailThreadMixin, _name))
