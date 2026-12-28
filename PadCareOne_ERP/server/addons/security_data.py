"""PadCareOne security install: groups, users, ACLs, record rules and sequences.

Mirrors Odoo security data files (res.groups, ir.model.access.csv, ir.rule, ir.sequence)
and is idempotent so it can be run on every fresh database.
"""
import secrets

from ..orm import SUPERUSER_ID
from .base import hash_password, user_group_ids

DEFAULT_PASSWORD = "padcare@123"

ADM = "padcareone.group_admin"
ONB = "padcareone.group_onboarding"
LEG = "padcareone.group_legal"
CS = "padcareone.group_cs"
FIN = "padcareone.group_finance"
CEO = "padcareone.group_ceo"
FUNCTIONAL = [ONB, LEG, CS, FIN, CEO]
TECH = "padcareone.group_technician"
SUP = "padcareone.group_supervisor"
OPS = "padcareone.group_ops"
WHS = "padcareone.group_warehouse"
FIELD_ROLES = [TECH, SUP, OPS, WHS]
ALL_ROLES = [ADM] + FUNCTIONAL + FIELD_ROLES

# code, name, category, description, implied codes
GROUPS = [
    ("base.group_user", "Internal User", "PadCareOne / Base",
     "Base access group for every PadCareOne user.", []),
    (ONB, "Onboarding Team", "PadCareOne / Roles",
     "Creates customers and Sales Orders and can work all onboarding stages.", ["base.group_user"]),
    (LEG, "Legal Team", "PadCareOne / Roles",
     "Completes and approves the Legal stage of onboarding.", ["base.group_user"]),
    (CS, "CS Team", "PadCareOne / Roles",
     "Completes and confirms the CS stage of onboarding.", ["base.group_user"]),
    (FIN, "Finance Team", "PadCareOne / Roles",
     "Completes and approves the Finance stage of onboarding.", ["base.group_user"]),
    (CEO, "CEO", "PadCareOne / Roles",
     "Reviews and decides onboarding exception requests.", ["base.group_user"]),
    (ADM, "Administrator", "PadCareOne / Roles",
     "Full access to configuration, masters, security and all records.", []),
    (TECH, "Field Technician", "PadCareOne / Field Operations",
     "Executes assigned installations, service tickets and field day stops (own records only).", ["base.group_user"]),
    (SUP, "Field Supervisor", "PadCareOne / Field Operations",
     "Supervises field teams: surveys, scheduling, assignment, close and exceptions.", ["base.group_user"]),
    (OPS, "Field Operations", "PadCareOne / Field Operations",
     "Plans routes and beats, verifies installation proof and closes field days.", ["base.group_user"]),
    (WHS, "Warehouse", "PadCareOne / Field Operations",
     "Reserves stock, issues challans, hands over daily loads and weighs waste bags.", ["base.group_user"]),
]

# login, name, email, job title, groups
USERS = [
    ("__system__", "System", "", "System superuser", [], False, None),
    ("admin", "PadCareOne Administrator", "admin@padcareone.example", "System Administrator", [ADM], True, None),
    ("onboarding", "Meera Joshi", "meera.joshi@padcareone.example", "Onboarding Lead", [ONB], True, None),
    ("legal", "Arjun Mehta", "arjun.mehta@padcareone.example", "Legal Counsel", [LEG], True, None),
    ("cs", "Sneha Kapoor", "sneha.kapoor@padcareone.example", "Customer Success Manager", [CS], True, None),
    ("finance", "Neha Kulkarni", "neha.kulkarni@padcareone.example", "Finance & Tax Compliance", [FIN], True, None),
    ("ceo", "Rohan Deshmukh", "rohan.deshmukh@padcareone.example", "Chief Executive Officer", [CEO], True, None),
    ("technician", "Ashish Waghmore", "ashish.waghmore@padcarelabs.example", "Field Technician - Pune", [TECH], True, None),
    ("supervisor", "Priya Nair", "priya.nair@padcarelabs.example", "Field Supervisor - Pune Hub", [SUP], True, None),
    ("ops", "Vikram Patil", "vikram.patil@padcarelabs.example", "Field Operations Coordinator", [OPS], True, None),
    ("warehouse", "Suresh Pawar", "suresh.pawar@padcarelabs.example", "Warehouse & Dispatch - Pashan", [WHS], True, None),
]

# model -> group code -> (read, write, create, unlink)
_R, _RW, _RWC, _CRUD = (1, 0, 0, 0), (1, 1, 0, 0), (1, 1, 1, 0), (1, 1, 1, 1)
ACL_MATRIX = {}


def _add(model, spec):
    ACL_MATRIX[model] = spec


for _m in ("padcare.logo", "padcare.ifm", "padcare.address", "padcare.product", "padcare.agreement",
           "padcare.customer", "padcare.sale.order", "padcare.renewal.order", "padcare.void.order",
           "padcare.short.close"):
    _add(_m, {ONB: _RWC, LEG: _R, CS: _R, FIN: _R, CEO: _R, ADM: _CRUD})
_add("padcare.onboarding", {ONB: _RWC, LEG: _RW, CS: _RW, FIN: _RW, CEO: _R, ADM: _CRUD})
for _m in ("padcare.sale.order.line", "padcare.so.allocation", "padcare.exception", "ir.attachment",
           "mail.message", "mail.tracking.value", "mail.followers"):
    _add(_m, {ONB: _R, LEG: _R, CS: _R, FIN: _R, CEO: _R, ADM: _CRUD})
_add("res.users", {ONB: _R, LEG: _R, CS: _R, FIN: _R, CEO: _R, ADM: (1, 1, 1, 0)})
for _m in ("res.groups", "ir.model.access", "ir.rule", "res.api.key", "ir.sequence"):
    _add(_m, {ADM: _CRUD})

# FieldOS roles get read access to shared reference / chatter data they display.
for _m in ("padcare.logo", "padcare.ifm", "padcare.address", "padcare.product", "padcare.agreement",
           "padcare.customer", "padcare.sale.order", "padcare.sale.order.line", "padcare.so.allocation",
           "ir.attachment", "mail.message", "mail.tracking.value", "mail.followers"):
    for _g in (TECH, SUP, OPS, WHS):
        ACL_MATRIX.setdefault(_m, {}).setdefault(_g, _R)
_add("res.users", {ONB: _R, LEG: _R, CS: _R, FIN: _R, CEO: _R, TECH: _R, SUP: _R, OPS: _R, WHS: _R,
                   ADM: (1, 1, 1, 0)})

# Field Operations (FieldOS)
_add("padcare.field.technician", {TECH: _R, SUP: _RWC, OPS: _RWC, WHS: _R, CS: _R, ONB: _R, FIN: _R, CEO: _R, ADM: _CRUD})
_add("padcare.field.vehicle", {TECH: _R, SUP: _RWC, OPS: _RWC, WHS: _R, CS: _R, ONB: _R, FIN: _R, CEO: _R, ADM: _CRUD})
_add("padcare.field.beat", {TECH: _R, SUP: _RWC, OPS: _RWC, WHS: _R, CS: _R, ONB: _R, FIN: _R, CEO: _R, ADM: _CRUD})
_add("padcare.field.beat.line", {TECH: _R, SUP: _RWC, OPS: _RWC, WHS: _R, CS: _R, ONB: _R, FIN: _R, CEO: _R, ADM: _CRUD})
_add("padcare.installation", {TECH: _R, SUP: _RWC, OPS: _RWC, WHS: _RWC, CS: _RWC, ONB: _RWC, FIN: _R, CEO: _R, ADM: _CRUD})
_add("padcare.service.ticket", {TECH: _R, SUP: _RWC, OPS: _RWC, WHS: _R, CS: _RWC, ONB: _R, FIN: _R, CEO: _R, ADM: _CRUD})
_add("padcare.field.day", {TECH: _R, SUP: _RWC, OPS: _RWC, WHS: _RWC, CS: _R, ONB: _R, FIN: _R, CEO: _R, ADM: _CRUD})
_add("padcare.field.stop", {TECH: _R, SUP: _RWC, OPS: _RWC, WHS: _R, CS: _R, ONB: _R, FIN: _R, CEO: _R, ADM: _CRUD})
_add("padcare.service.card", {TECH: _RWC, SUP: _RWC, OPS: _RWC, WHS: _R, CS: _R, ONB: _R, FIN: _R, CEO: _R, ADM: _CRUD})
_add("padcare.waste.bag", {TECH: _RWC, SUP: _RWC, OPS: _RWC, WHS: _RWC, CS: _R, FIN: _R, ONB: _R, CEO: _R, ADM: _CRUD})
_add("padcare.trip.log", {TECH: _RWC, SUP: _RWC, OPS: _RWC, WHS: _RWC, CS: _R, FIN: _R, ONB: _R, CEO: _R, ADM: _CRUD})

# name, model, domain, group code
RULES = [
    ("Onboarding · CS Team sees only legally approved records", "padcare.onboarding",
     [["legal_approved", "=", True]], CS),
    ("Onboarding · Finance Team sees only CS-approved records", "padcare.onboarding",
     [["cs_approved", "=", True]], FIN),
    ("CEO Exception · Legal Team sees only Legal requests", "padcare.exception",
     [["stage", "=", "legal"]], LEG),
    ("CEO Exception · CS Team sees only CS requests", "padcare.exception",
     [["stage", "=", "cs"]], CS),
    ("CEO Exception · Finance Team sees only Finance requests", "padcare.exception",
     [["stage", "=", "finance"]], FIN),
    # Technician isolation (FRD FieldOS access matrix): own assigned work only.
    ("FieldOS - Technician sees own installations", "padcare.installation",
     [["technician_id.user_id", "=", "__uid__"]], TECH),
    ("FieldOS - Technician sees own service tickets", "padcare.service.ticket",
     [["assigned_technician_id.user_id", "=", "__uid__"]], TECH),
    ("FieldOS - Technician sees own field days", "padcare.field.day",
     [["technician_id.user_id", "=", "__uid__"]], TECH),
    ("FieldOS - Technician sees own field stops", "padcare.field.stop",
     [["day_id.technician_id.user_id", "=", "__uid__"]], TECH),
    ("FieldOS - Technician sees own service cards", "padcare.service.card",
     [["technician_id.user_id", "=", "__uid__"]], TECH),
    ("FieldOS - Technician sees own trip logs", "padcare.trip.log",
     [["technician_id.user_id", "=", "__uid__"]], TECH),
    ("FieldOS - Technician sees own waste bags", "padcare.waste.bag",
     [["stop_id.day_id.technician_id.user_id", "=", "__uid__"]], TECH),
]

# code, name, prefix, padding, starting number
SEQUENCES = [
    ("padcare.logo", "Logo Master sequence", "LOGO-", 4, 1),
    ("padcare.ifm", "Client IFM sequence", "IFM-", 4, 1),
    ("padcare.address", "Address Registry sequence", "ADR-", 4, 1001),
    ("padcare.product", "Product Master sequence", "PRD-", 4, 1),
    ("padcare.customer", "Customer Master sequence", "CUST-", 5, 1),
    ("padcare.sale.order", "Sales Order sequence", "SO-", 4, 1),
    ("padcare.onboarding", "Onboarding sequence", "ONB-", 4, 1),
    ("padcare.agreement.new", "New agreement number (AGR-YYYYMM_LOGO_NNNNN)", "", 5, 1),
    ("padcare.agreement.amendment", "Agreement amendment number", "AMD-", 4, 1),
    ("padcare.agreement.manual", "Manually created agreement reference", "AGR-", 4, 1),
    ("padcare.renewal.order", "Renewal Order sequence", "REN-", 4, 1),
    ("padcare.void.order", "Void Order sequence", "VOID-", 4, 1),
    ("padcare.short.close", "Short Close sequence", "SC-", 4, 1),
    ("padcare.field.technician", "Field Technician sequence", "TECH-", 4, 1),
    ("padcare.field.vehicle", "Field Vehicle sequence", "VEH-", 4, 1),
    ("padcare.field.beat", "Beat Plan sequence", "BEAT-", 4, 1),
    ("padcare.installation", "Installation sequence", "INST-", 4, 1),
    ("padcare.service.ticket", "Service Ticket sequence", "TKT-", 5, 1),
    ("padcare.field.day", "Field Day sequence", "FD-", 4, 1),
    ("padcare.field.stop", "Field Stop sequence", "STOP-", 5, 1),
    ("padcare.service.card", "Service Card sequence", "SC-", 5, 1),
    ("padcare.trip.log", "Trip Log sequence", "TRIP-", 5, 1),
]

_GROUP_NAMES = {g[0]: g[1] for g in GROUPS}
_PERM_LABEL = {ONB: "Onboarding", LEG: "Legal", CS: "CS", FIN: "Finance", CEO: "CEO", ADM: "Administrator",
               TECH: "Technician", SUP: "Supervisor", OPS: "Field Operations", WHS: "Warehouse"}


def security_installed(cr):
    try:
        row = cr.execute("SELECT 1 FROM res_groups WHERE code=?", (ADM,)).fetchone()
    except Exception:
        return False
    if not row:
        return False
    row = cr.execute("SELECT 1 FROM res_users WHERE login='admin'").fetchone()
    return bool(row)


def install_security(env):
    """Create groups, users, ACLs, record rules and sequences. Idempotent."""
    cr = env.cr
    sudo = env.sudo()
    gids = {}
    for code, name, category, desc, implied in GROUPS:
        rec = sudo["res.groups"].search([("code", "=", code)], limit=1)
        if not rec:
            rec = sudo["res.groups"].create({
                "code": code, "name": name, "category": category, "description": desc, "active": True,
            })
        gids[code] = rec.id
    for code, name, category, desc, implied in GROUPS:
        if not implied:
            continue
        rec = sudo["res.groups"].browse([gids[code]])
        rec.write({"implied_ids": [(6, 0, [gids[c] for c in implied if c in gids])]})
    uids = {}
    system_pw = secrets.token_urlsafe(24)
    for login, name, email, title, groups, active, _x in USERS:
        rec = sudo["res.users"].with_context(active_test=False).search([("login", "=", login)], limit=1)
        if not rec:
            rec = sudo["res.users"].with_context(active_test=False).create({
                "login": login, "name": name, "email": email, "job_title": title, "active": active,
                "password": system_pw if login == "__system__" else DEFAULT_PASSWORD,
                "group_ids": [(6, 0, [gids[c] for c in groups if c in gids])],
            })
        uids[login] = rec.id
    _ensure_acls(env, gids)
    _ensure_rules(env, gids)
    ensure_sequences(cr)
    return {"groups": gids, "users": uids}


def _ensure_acls(env, gids):
    sudo = env.sudo()
    for model, spec in ACL_MATRIX.items():
        for gcode, (r, w, c, u) in spec.items():
            gid = gids.get(gcode)
            if not gid:
                continue
            name = "%s · %s" % (model, _PERM_LABEL.get(gcode, gcode))
            rec = sudo["ir.model.access"].search([("model", "=", model), ("group_id", "=", gid)], limit=1)
            vals = {"name": name, "model": model, "group_id": gid, "perm_read": bool(r), "perm_write": bool(w),
                    "perm_create": bool(c), "perm_unlink": bool(u)}
            if rec:
                rec.write(vals)
            else:
                sudo["ir.model.access"].create(vals)


def _ensure_rules(env, gids):
    sudo = env.sudo()
    import json
    for name, model, domain, gcode in RULES:
        gid = gids.get(gcode)
        rec = sudo["ir.rule"].search([("name", "=", name), ("model", "=", model)], limit=1)
        vals = {"name": name, "model": model, "domain_force": json.dumps(domain), "group_ids": [(6, 0, [gid])],
                "perm_read": True, "perm_write": True, "perm_create": True, "perm_unlink": True, "active": True}
        if rec:
            rec.write(vals)
        else:
            sudo["ir.rule"].create(vals)


def ensure_sequences(cr):
    for code, name, prefix, padding, start in SEQUENCES:
        row = cr.execute("SELECT id FROM ir_sequence WHERE code=?", (code,)).fetchone()
        if not row:
            cr.execute(
                "INSERT INTO ir_sequence (name, code, prefix, suffix, padding, next_number) VALUES (?,?,?,?,?,?)",
                (name, code, prefix, "", padding, start))


def reset_sequences(cr):
    ensure_sequences(cr)
    for code, _name, _prefix, _padding, start in SEQUENCES:
        cr.execute("UPDATE ir_sequence SET next_number=? WHERE code=?", (start, code))


def resolve_groups(cr, group_codes):
    """Expand codes to effective group ids (direct + implied, transitive)."""
    out = set()
    for code in group_codes or []:
        row = cr.execute("SELECT id FROM res_groups WHERE code=?", (code,)).fetchone()
        if not row:
            continue
        frontier = [row[0]]
        while frontier:
            gid = frontier.pop()
            if gid in out:
                continue
            out.add(gid)
            for r in cr.execute("SELECT hid FROM res_groups_implied_rel WHERE gid=?", (gid,)).fetchall():
                if r[0] not in out:
                    frontier.append(r[0])
    return out


def acl_map_for_uid(cr, uid):
    """{model: {read, write, create, unlink}} for the session's access map."""
    gids = list(user_group_ids(cr, uid))
    out = {}
    if not gids:
        return out
    rows = cr.execute(
        "SELECT model, MAX(perm_read) AS r, MAX(perm_write) AS w, MAX(perm_create) AS c, MAX(perm_unlink) AS u "
        "FROM ir_model_access WHERE group_id IN (%s) GROUP BY model" % ",".join("?" * len(gids)), gids).fetchall()
    for r in rows:
        out[r["model"]] = {"read": bool(r["r"]), "write": bool(r["w"]), "create": bool(r["c"]), "unlink": bool(r["u"])}
    return out
