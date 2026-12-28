"""Menus, window/client actions and view registry (Odoo ir.ui.menu / ir.actions / ir.ui.view data)."""
from ..errors import AccessError, NotFoundError
from ..orm import check_access, user_has_group
from . import ui_admin, ui_customers, ui_field_ops, ui_masters, ui_onboarding, ui_order_ops

ONB = "padcareone.group_onboarding"
LEG = "padcareone.group_legal"
CS = "padcareone.group_cs"
FIN = "padcareone.group_finance"
CEO = "padcareone.group_ceo"
ADM = "padcareone.group_admin"
TECH = "padcareone.group_technician"
SUP = "padcareone.group_supervisor"
OPS = "padcareone.group_ops"
WHS = "padcareone.group_warehouse"

VIEWS = {}
for _mod in (ui_masters, ui_customers, ui_onboarding, ui_order_ops, ui_field_ops, ui_admin):
    VIEWS.update(_mod.VIEWS)

# xmlid -> (name, model, default domain)
WINDOW_ACTIONS = {
    "padcareone.action_onboardings": ("Onboardings", "padcare.onboarding", []),
    "padcareone.action_customers": ("Customer Master", "padcare.customer", []),
    "padcareone.action_sale_orders": ("Sales Order Master", "padcare.sale.order", []),
    "padcareone.action_logos": ("Logo Master", "padcare.logo", []),
    "padcareone.action_ifms": ("Client IFMs", "padcare.ifm", []),
    "padcareone.action_products": ("Product Master", "padcare.product", []),
    "padcareone.action_agreements": ("Agreement Master", "padcare.agreement", []),
    "padcareone.action_addresses": ("Address Registry", "padcare.address", []),
    "padcareone.action_users": ("Users", "res.users", []),
    "padcareone.action_groups": ("Access Groups", "res.groups", []),
    "padcareone.action_acls": ("Access Rights", "ir.model.access", []),
    "padcareone.action_rules": ("Record Rules", "ir.rule", []),
    "padcareone.action_sequences": ("Sequences", "ir.sequence", []),
}
for _k, (_n, _m, _d) in (list(ui_masters.ACTIONS.items()) + list(ui_customers.ACTIONS.items())
                         + list(ui_order_ops.ACTIONS.items()) + list(ui_field_ops.ACTIONS.items())
                         + list(ui_admin.ACTIONS.items())):
    WINDOW_ACTIONS[_k] = (_n, _m, _d)

# Window actions restricted to specific groups (Odoo: groups_id on ir.actions.act_window).
WINDOW_ACTION_GROUPS = {
    "padcareone.action_users": [ADM],
    "padcareone.action_groups": [ADM],
    "padcareone.action_acls": [ADM],
    "padcareone.action_rules": [ADM],
    "padcareone.action_sequences": [ADM],
}

CLIENT_ACTIONS = {
    "padcareone.action_dashboard": ("Onboarding Dashboard", "pc_dashboard", {}, None),
    "padcareone.action_customer_wizard": ("New Customer", "pc_customer_wizard", {}, [ONB]),
    "padcareone.action_so_wizard": ("New Sales Order", "pc_so_wizard", {}, [ONB]),
    "padcareone.action_ceo_inbox": ("CEO Exception Requests", "pc_ceo_inbox", {}, [CEO]),
    "padcareone.action_activity": ("Activity", "pc_activity", {}, None),
    "padcareone.action_demo": ("Demo Data", "pc_demo", {}, [ADM]),
    "padcareone.action_fieldos": ("FieldOS Workspace", "pc_fieldos", {"page": "dashboard"}, None),
    "padcareone.action_fieldos_calendar": ("Service Calendar", "pc_fieldos", {"page": "calendar"}, None),
    "padcareone.action_fieldos_myday": ("My Day", "pc_fieldos", {"page": "myday"}, None),
    "padcareone.action_fieldos_trackers": ("Field Trackers & Audit", "pc_fieldos", {"page": "trackers"}, None),
}

APPS = [
    {"id": "onboarding", "name": "Onboarding", "icon": "onboarding", "color": "#714B67", "menus": [
        {"id": "menu_onb_dashboard", "name": "Dashboard", "action": "padcareone.action_dashboard", "groups": None},
        {"id": "menu_onb_records", "name": "Onboardings", "action": "padcareone.action_onboardings", "groups": None},
        {"id": "menu_onb_ceo", "name": "CEO Exception Requests", "action": "padcareone.action_ceo_inbox", "groups": [CEO]},
        {"id": "menu_onb_activity", "name": "Activity", "action": "padcareone.action_activity", "groups": None},
    ]},
    {"id": "customers", "name": "Customer", "icon": "customers", "color": "#00A09D",
     "menu_groups": [
         {"id": "menu_customer_menu", "name": "Customer", "children": [
             {"id": "menu_customer_logos", "name": "Logo", "action": "padcareone.action_logos", "groups": None},
             {"id": "menu_customer_ifms", "name": "IFM", "action": "padcareone.action_ifms", "groups": None},
             {"id": "menu_customers", "name": "Customer", "action": "padcareone.action_customers", "groups": None},
             {"id": "menu_customer_new", "name": "New Customer", "action": "padcareone.action_customer_wizard", "groups": [ONB]},
             {"id": "menu_customer_sales", "name": "Sales Orders", "action": "padcareone.action_sale_orders", "groups": None},
             {"id": "menu_sales_new", "name": "New Sales Order", "action": "padcareone.action_so_wizard", "groups": [ONB]},
             {"id": "menu_customer_renewals", "name": "Renewal Orders", "action": "padcareone.action_renewal_orders", "groups": None},
             {"id": "menu_customer_voids", "name": "Void Orders", "action": "padcareone.action_void_orders", "groups": None},
             {"id": "menu_customer_short_close", "name": "Short Close", "action": "padcareone.action_short_closes", "groups": None},
         ]},
     ]},
    {"id": "sales", "name": "Sales Orders", "icon": "sales", "color": "#E46E78", "menus": [
        {"id": "menu_sales", "name": "Sales Order Master", "action": "padcareone.action_sale_orders", "groups": None},
        {"id": "menu_sales_new", "name": "New Sales Order", "action": "padcareone.action_so_wizard", "groups": [ONB]},
    ]},
    {"id": "masters", "name": "Masters", "icon": "masters", "color": "#F0AD4E", "menus": [
        {"id": "menu_logos", "name": "Logo Master", "action": "padcareone.action_logos", "groups": None},
        {"id": "menu_ifms", "name": "Client IFM Master", "action": "padcareone.action_ifms", "groups": None},
        {"id": "menu_products", "name": "Product Master", "action": "padcareone.action_products", "groups": None},
        {"id": "menu_agreements", "name": "Agreement Master", "action": "padcareone.action_agreements", "groups": None},
        {"id": "menu_addresses", "name": "Address Registry", "action": "padcareone.action_addresses", "groups": None},
    ]},
    {"id": "fieldos", "name": "FieldOS", "icon": "fieldos", "color": "#0B6BCB",
     "menu_groups": [
         {"id": "menu_fieldos_workspace", "name": "Workspace", "children": [
             {"id": "menu_fieldos_dashboard", "name": "Dashboard", "action": "padcareone.action_fieldos", "groups": None},
             {"id": "menu_fieldos_calendar", "name": "Service Calendar", "action": "padcareone.action_fieldos_calendar", "groups": None},
             {"id": "menu_fieldos_myday", "name": "My Day", "action": "padcareone.action_fieldos_myday", "groups": [TECH, SUP, OPS]},
             {"id": "menu_fieldos_trackers", "name": "Trackers & Audit", "action": "padcareone.action_fieldos_trackers", "groups": None},
         ]},
         {"id": "menu_fieldos_ops", "name": "Installation & Service", "children": [
             {"id": "menu_fieldos_installations", "name": "Installations", "action": "padcareone.action_installations", "groups": None},
             {"id": "menu_fieldos_tickets", "name": "Service Tickets", "action": "padcareone.action_service_tickets", "groups": None},
             {"id": "menu_fieldos_days", "name": "Field Days", "action": "padcareone.action_field_days", "groups": None},
             {"id": "menu_fieldos_stops", "name": "Field Stops", "action": "padcareone.action_field_stops", "groups": None},
             {"id": "menu_fieldos_cards", "name": "Service Cards", "action": "padcareone.action_service_cards", "groups": None},
         ]},
         {"id": "menu_fieldos_setup", "name": "Field Setup", "children": [
             {"id": "menu_fieldos_beats", "name": "Beat Plans", "action": "padcareone.action_field_beats", "groups": [SUP, OPS, ADM]},
             {"id": "menu_fieldos_beat_lines", "name": "Beat Stops", "action": "padcareone.action_field_beat_lines", "groups": [SUP, OPS, ADM]},
             {"id": "menu_fieldos_technicians", "name": "Technicians", "action": "padcareone.action_field_technicians", "groups": [SUP, OPS, ONB, ADM]},
             {"id": "menu_fieldos_vehicles", "name": "Vehicles", "action": "padcareone.action_field_vehicles", "groups": [SUP, OPS, WHS, ADM]},
         ]},
         {"id": "menu_fieldos_fleet", "name": "Waste & Fleet", "children": [
             {"id": "menu_fieldos_bags", "name": "Waste Bags", "action": "padcareone.action_waste_bags", "groups": [TECH, SUP, OPS, WHS, CS, FIN, ADM]},
             {"id": "menu_fieldos_trips", "name": "Trip Logs", "action": "padcareone.action_trip_logs", "groups": [TECH, SUP, OPS, WHS, FIN, ADM]},
         ]},
     ]},
    {"id": "settings", "name": "Settings", "icon": "settings", "color": "#875A7B", "menus": [
        {"id": "menu_users", "name": "Users & Roles", "action": "padcareone.action_users", "groups": [ADM]},
        {"id": "menu_groups", "name": "Access Groups", "action": "padcareone.action_groups", "groups": [ADM]},
        {"id": "menu_acls", "name": "Access Rights (ACL)", "action": "padcareone.action_acls", "groups": [ADM]},
        {"id": "menu_rules", "name": "Record Rules", "action": "padcareone.action_rules", "groups": [ADM]},
        {"id": "menu_sequences", "name": "Sequences", "action": "padcareone.action_sequences", "groups": [ADM]},
        {"id": "menu_demo", "name": "Demo Data", "action": "padcareone.action_demo", "groups": [ADM]},
    ]},
]


def _allowed(env, groups):
    if not groups:
        return True
    return any(user_has_group(env, g) for g in groups)


def apps_for(env):
    """Filtered app launcher tree for the current user (Odoo load_menus equivalent).

    Every app exposes a flat ``menus`` list (allowed leaf items only) plus, when the
    app defines grouped submenus (e.g. Customer -> Logo, IFM, Customer, Sales Orders,
    Renewal Orders, Void Orders, Short Close), a filtered ``menu_groups`` hierarchy.
    """
    out = []
    for app in APPS:
        if app.get("menu_groups"):
            groups, flat = [], []
            for group in app["menu_groups"]:
                kids = []
                for m in group.get("children") or []:
                    if _allowed(env, m.get("groups")):
                        kids.append(dict(m))
                        flat.append(dict(m))
                if kids:
                    groups.append({"id": group["id"], "name": group["name"], "children": kids})
            if not groups:
                continue
            item = {k: v for k, v in app.items() if k not in ("menus", "menu_groups")}
            item["menus"] = flat
            item["menu_groups"] = groups
        else:
            menus = [dict(m) for m in app["menus"] if _allowed(env, m.get("groups"))]
            if not menus:
                continue
            item = dict(app)
            item["menus"] = menus
        out.append(item)
    return out


def action_ids_for(env):
    """{action xmlid: label} the current user may open (used by breadcrumbs/search palette)."""
    out = {}
    for xmlid, (name, _model, _dom) in WINDOW_ACTIONS.items():
        if _allowed(env, WINDOW_ACTION_GROUPS.get(xmlid)):
            out[xmlid] = name
    for xmlid, (name, _tag, _params, groups) in CLIENT_ACTIONS.items():
        if _allowed(env, groups):
            out[xmlid] = name
    return out


def get_action(xmlid, env):
    """Odoo /web/action/load equivalent: return the action dict with embedded view arches."""
    if xmlid in CLIENT_ACTIONS:
        name, tag, params, groups = CLIENT_ACTIONS[xmlid]
        if not _allowed(env, groups):
            raise AccessError("You are not allowed to open '%s'." % name)
        return {
            "id": 1000 + sorted(CLIENT_ACTIONS).index(xmlid), "xml_id": xmlid, "name": name,
            "type": "ir.actions.client", "tag": tag, "params": dict(params or {}), "target": "current",
        }
    if xmlid not in WINDOW_ACTIONS:
        raise NotFoundError("The action %r does not exist." % (xmlid,))
    name, model, domain = WINDOW_ACTIONS[xmlid]
    if not _allowed(env, WINDOW_ACTION_GROUPS.get(xmlid)):
        raise AccessError("You are not allowed to open '%s'." % name)
    check_access(env, model, "read")
    views = VIEWS.get(model) or {}
    if not views:
        raise NotFoundError("No views are defined for model %r." % (model,))
    return {
        "id": 100 + sorted(WINDOW_ACTIONS).index(xmlid), "xml_id": xmlid, "name": name,
        "type": "ir.actions.act_window", "res_model": model, "view_mode": "list,form",
        "views": [{"type": "list", "arch": views["list"]}, {"type": "form", "arch": views["form"]}],
        "domain": [list(d) for d in (domain or [])], "context": {}, "target": "current", "help": "",
    }


def view_arch(model, view_type):
    return (VIEWS.get(model) or {}).get(view_type)


def models_with_views():
    return sorted(VIEWS.keys())
