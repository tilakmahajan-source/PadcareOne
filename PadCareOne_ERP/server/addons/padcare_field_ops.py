"""Field Operations (FieldOS) models: installations, service tickets, field days.

Implements fulfilment workflows WF-03 (Order to Installation), WF-07
(Service Request to Resolution) and WF-09 (Field Operations Day) as Odoo-style
models with chatter, tracking, explicit workflow gates and role checks.
Illustrative FRD parameter defaults live in the constants below.
"""
import datetime

from ..errors import AccessError, UserError, ValidationError
from ..orm import (
    BaseModel, Boolean, Char, Date, Datetime, Float, Integer, Many2one, Selection, Text,
    api_model, now_str, user_has_group,
)
from .mail import MailThreadMixin
from .padcare_common import clean_str, next_code, sel, to_int

TECH = "padcareone.group_technician"
SUP = "padcareone.group_supervisor"
OPS = "padcareone.group_ops"
WHS = "padcareone.group_warehouse"
CS = "padcareone.group_cs"
FIN = "padcareone.group_finance"
CEO = "padcareone.group_ceo"
ONB = "padcareone.group_onboarding"
ADM = "padcareone.group_admin"

# Illustrative defaults from the FRD parameter register [ILLUSTRATIVE - CONFIRM].
STOP_LIMIT = 10             # PAR-037 max stops per technician per day
EXTRA_LOCATION_MIN = 20     # PAR-036 per extra in-site location add-on minutes
GEO_TOLERANCE_M = 250.0     # PAR-901
MAX_SURVEY_ATTEMPTS = 2     # PAR-903
OVERWEIGHT_KG = 20.0        # PAR-041
REFILL_TAT_HOURS = 24       # PAR-001
OTHER_TAT_HOURS = 48        # PAR-002
LOW_RATING = 3              # PAR-045
AUTO_CLOSE_DAYS = 3         # PAR-052
PROOF_VERIFY_HOURS = 24     # PAR-915
LEAD_DAYS = 1               # PAR-916 / PAR-012


# ---------------------------------------------------------------------------
# shared helpers
# ---------------------------------------------------------------------------
def _today():
    return datetime.date.today()


def _iso_date(value):
    if not value:
        return ""
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    s = str(value).strip()
    if not s:
        return ""
    try:
        return datetime.date.fromisoformat(s[:10]).isoformat()
    except ValueError:
        return ""


def _parse_dt(value):
    if not value:
        return None
    if isinstance(value, datetime.datetime):
        return value.replace(tzinfo=None, microsecond=0)
    s = str(value).strip().replace("T", " ").rstrip("Z")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s[:19], fmt)
        except ValueError:
            continue
    return None


def _fmt_dt(value):
    dt = _parse_dt(value)
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else ""


def _now():
    return datetime.datetime.now().replace(microsecond=0)


def _role(env, *codes):
    for c in codes:
        if user_has_group(env, c):
            return True
    return False


def _require(env, *codes):
    if not _role(env, *codes):
        raise AccessError("Your role is not allowed to perform this action.")


def _serial_list(value):
    out = []
    for part in str(value or "").replace("\n", ",").replace(";", ",").split(","):
        p = part.strip()
        if p and p not in out:
            out.append(p)
    return out


def _num(value, label, minimum=None):
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValidationError("Enter a valid %s." % label)
    if minimum is not None and v < minimum:
        raise ValidationError("%s must be at least %s." % (label, minimum))
    return v


def _lock_after(rec, locked_states, label):
    env = rec.env
    if env.su or env.uid == 1:
        return
    if rec.state in locked_states and not _role(env, ADM):
        raise UserError("%s is locked in state '%s'." % (label, rec.state))


# ---------------------------------------------------------------------------
# Field setup: technicians, vehicles, beats
# ---------------------------------------------------------------------------
class PadcareFieldTechnician(MailThreadMixin, BaseModel):
    _name = "padcare.field.technician"
    _description = "Field Technician"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["code"]

    code = Char("Technician Code", readonly=True)
    name = Char("Technician Name", required=True)
    user_id = Many2one("res.users", string="Login User")
    phone = Char("Phone")
    city = Char("Base City", default="Pune")
    skills = Text("Skills / Certifications")
    ppe_issued = Boolean("PPE Issued", default=False)
    active = Boolean("Active", default=True)
    notes = Text("Notes")

    def _display_name(self):
        return ("%s - %s" % (self.code, self.name)) if self.code else (self.name or "Technician")

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        if not clean_str(vals.get("name")):
            raise ValidationError("Technician name is required.")
        if not vals.get("code"):
            vals["code"] = next_code(self.env, "padcare.field.technician")
        return vals

    def _check_write(self, vals):
        for key in ("code",):
            if key in vals and not (self.env.su or self.env.uid == 1 or _role(self.env, ADM)):
                raise AccessError("Field '%s' is system-managed." % key)


class PadcareFieldVehicle(MailThreadMixin, BaseModel):
    _name = "padcare.field.vehicle"
    _description = "Field Vehicle"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["code"]

    code = Char("Vehicle Code", readonly=True)
    name = Char("Vehicle Name", required=True)
    vehicle_type = Selection(
        [("two_wheeler", "Two-wheeler"), ("van", "Van"), ("truck", "Truck"), ("other", "Other")],
        string="Vehicle Type", default="two_wheeler")
    registration_no = Char("Registration Number")
    capacity_kg = Float("Capacity (kg)", default=0.0)
    active = Boolean("Active", default=True)
    notes = Text("Notes")

    def _display_name(self):
        return ("%s - %s" % (self.code, self.name)) if self.code else (self.name or "Vehicle")

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        if not clean_str(vals.get("name")):
            raise ValidationError("Vehicle name is required.")
        if not vals.get("code"):
            vals["code"] = next_code(self.env, "padcare.field.vehicle")
        return vals

    def _check_write(self, vals):
        if "code" in vals and not (self.env.su or self.env.uid == 1 or _role(self.env, ADM)):
            raise AccessError("Field 'code' is system-managed.")


class PadcareFieldBeat(MailThreadMixin, BaseModel):
    _name = "padcare.field.beat"
    _description = "Beat Plan"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]

    name = Char("Beat Reference", readonly=True)
    beat_date = Date("Beat Date", required=True)
    zone = Char("Zone / Area", default="Pune")
    technician_id = Many2one("padcare.field.technician", string="Technician")
    vehicle_id = Many2one("padcare.field.vehicle", string="Vehicle")
    state = Selection([("draft", "Draft"), ("published", "Published"), ("locked", "Locked")],
                      string="Status", default="draft", readonly=True)
    locked_on = Datetime("Locked On", readonly=True)
    published_on = Datetime("Published On", readonly=True)
    route_mode = Selection([("optimized", "Optimised"), ("manual", "Manual")], string="Route Mode", default="optimized")
    route_reason = Text("Manual / Failure Reason")
    deviation_log = Text("Post-lock Deviations")
    notes = Text("Notes")

    def _display_name(self):
        return self.name or ("Beat #%s" % self.id)

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        if not vals.get("beat_date"):
            raise ValidationError("Beat date is required.")
        if not vals.get("name"):
            vals["name"] = next_code(self.env, "padcare.field.beat")
        return vals

    def _check_write(self, vals):
        _lock_after(self, ("locked",), "Beat plan")
        if "state" in vals and not (self.env.su or self.env.uid == 1):
            raise AccessError("Beat status is managed by the workflow.")
        if "deviation_log" in vals and not (self.env.su or self.env.uid == 1):
            raise AccessError("Post-lock deviations are system-logged.")
        if self.state == "locked" and not (self.env.su or self.env.uid == 1 or _role(self.env, ADM)):
            raise UserError("This beat is locked (PAR-916). Re-open or record a post-lock deviation instead.")

    def action_publish(self):
        self.ensure_one()
        _require(self.env, OPS, SUP)
        if self.state != "draft":
            raise UserError("Only a draft beat can be published.")
        lines = self.env["padcare.field.beat.line"].sudo().search([("beat_id", "=", self.id)])
        if not lines:
            raise ValidationError("Add at least one site stop to the beat before publishing.")
        if self.route_mode == "manual" and not clean_str(self.route_reason):
            raise ValidationError("A reason is required when the route is sequenced manually or maps fail.")
        # A site may only appear once per beat.
        sites = [clean_str(l.site_name).lower() for l in lines]
        if len(set(sites)) != len(sites):
            raise ValidationError("A site can appear only once in a beat.")
        self.sudo().write({"state": "published", "published_on": now_str()})
        self._log_event("Beat published", "%s published for %s with %s stop(s)." % (self.name, self.beat_date, len(lines)), "good")
        return {"ok": True, "state": "published"}

    def action_lock(self):
        self.ensure_one()
        _require(self.env, OPS, ADM)
        if self.state == "locked":
            raise UserError("This beat is already locked.")
        self.sudo().write({"state": "locked", "locked_on": now_str()})
        self._log_event("Beat locked", "Beat locked for previous-day cut-off (PAR-916).", "info")
        return {"ok": True, "state": "locked"}

    def action_log_deviation(self, note):
        self.ensure_one()
        _require(self.env, OPS, SUP)
        note = clean_str(note)
        if not note:
            raise ValidationError("Describe the post-lock deviation.")
        prev = self.sudo().deviation_log or ""
        stamp = now_str()
        self.sudo().write({"deviation_log": (prev + "\n[%s] %s" % (stamp, note)).strip()})
        self._log_event("Post-lock deviation", note, "warn")
        return {"ok": True}

    @api_model
    def coverage_gaps(self):
        """Return active sites that are not present in any beat (coverage gap report)."""
        env = self.env
        sites = env["padcare.customer"].sudo().search_read([("active", "=", True)], ["id", "name", "site_name", "site_city"])
        rows = env["padcare.field.beat.line"].sudo().search_read([], ["site_name"])
        covered = set(clean_str(r.get("site_name")).lower() for r in rows)
        gaps = []
        for s in sites:
            sn = clean_str(s.get("site_name")) or s.get("name") or ""
            if sn and sn.lower() not in covered:
                gaps.append({"customer_id": s["id"], "customer": s.get("name"), "site_name": sn})
        return gaps


class PadcareFieldBeatLine(MailThreadMixin, BaseModel):
    _name = "padcare.field.beat.line"
    _description = "Beat Stop"
    _rec_name = "site_name"
    _order = "beat_id, sequence"
    _inherit = ["mail.thread"]

    beat_id = Many2one("padcare.field.beat", string="Beat", required=True)
    customer_id = Many2one("padcare.customer", string="Customer")
    site_name = Char("Site Name", required=True)
    site_address = Char("Site Address")
    sequence = Integer("Sequence", default=1)
    eta = Char("ETA", default="09:00")
    stop_minutes = Integer("Stop Duration (min)", default=30)
    extra_locations = Integer("Extra In-site Locations", default=0)
    frequency = Char("Service Frequency", default="Weekly")
    ticket_id = Many2one("padcare.service.ticket", string="Linked Ticket")
    notes = Text("Notes")

    def _display_name(self):
        return self.site_name or ("Stop #%s" % self.id)

    def _check_write(self, vals):
        beat = self.beat_id.sudo() if self.beat_id else None
        if beat and beat.state == "locked" and not (self.env.su or self.env.uid == 1 or _role(self.env, ADM)):
            raise UserError("The parent beat is locked; log a post-lock deviation instead.")

    def _prepare_vals(self, vals):
        vals = dict(vals)
        for k in ("site_name", "site_address", "eta", "frequency", "notes"):
            if k in vals:
                vals[k] = clean_str(vals[k])
        if "extra_locations" in vals or "stop_minutes" in vals:
            extra = to_int(vals.get("extra_locations", self.extra_locations)) or 0
            base = to_int(vals.get("stop_minutes", self.stop_minutes)) or 30
            need = base + max(0, extra) * EXTRA_LOCATION_MIN
            if need > base:
                vals["stop_minutes"] = need
        return vals

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        if not clean_str(vals.get("site_name")):
            raise ValidationError("Site name is required on every beat stop.")
        extra = to_int(vals.get("extra_locations")) or 0
        base = to_int(vals.get("stop_minutes")) or 30
        vals["stop_minutes"] = base + max(0, extra) * EXTRA_LOCATION_MIN
        return vals


# ---------------------------------------------------------------------------
# WF-03 Order to Installation
# ---------------------------------------------------------------------------
INST_STATES = [
    ("draft", "Reservation Pending"), ("scheduled", "Scheduled"),
    ("gate_pass_pending", "Gate Pass Pending"), ("route_planned", "Route Planned"),
    ("technician_assigned", "Technician Assigned"), ("installation_in_progress", "Installation In Progress"),
    ("proof_captured", "Proof Captured"), ("verified", "Verified"), ("completed", "Completed"),
    ("on_hold", "On Hold"), ("deferred", "Deferred"), ("rescheduled", "Rescheduled"), ("cancelled", "Cancelled"),
]
INST_SYSTEM_FIELDS = (
    "name", "state", "reservation_active", "survey_attempts", "gate_pass_status", "geo_flagged",
    "proof_timestamp", "proof_sync_state", "verified_by_id", "verified_on", "completed_on",
    "proof_rejected_reason", "recapture_due_on", "invoice_exception_approved", "invoice_exception_reason",
    "kam_notified", "started_on",
)
DEFER_REASONS = [
    ("client_unavailable", "Client unavailable / site closed"), ("site_not_ready", "Site not ready"),
    ("access_denied", "Access denied at gate"), ("power_network", "Power / network unavailable"),
    ("asset_not_delivered", "Asset not delivered"), ("weather", "Weather / force majeure"), ("other", "Other"),
]
TICKET_CATEGORIES = [
    ("refill", "Refill required"), ("odour", "Odour issue"), ("missed_visit", "Missed visit"),
    ("vm_jam", "Vending machine jam"), ("payment_not_dispensed", "Payment made but pad not dispensed"),
    ("accessory_missing", "Accessory missing"), ("bin_damage", "Bin damage"), ("other", "Other"),
]
TICKET_CHANNELS = [
    ("phone", "Phone"), ("email", "Email"), ("whatsapp", "WhatsApp"), ("internal", "Internal"),
    ("kam", "KAM"),
]
TICKET_QUEUES = [("kam", "KAM"), ("onboarding", "Onboarding"), ("customer_support", "Customer Support")]
CATEGORY_QUEUE = {
    "refill": "customer_support", "odour": "customer_support", "missed_visit": "onboarding",
    "vm_jam": "customer_support", "payment_not_dispensed": "kam", "accessory_missing": "customer_support",
    "bin_damage": "customer_support", "other": "customer_support",
}
VM_CATEGORIES = ("refill", "vm_jam", "payment_not_dispensed")
TICKET_STATES = [
    ("open", "Open"), ("assigned", "Assigned"), ("in_progress", "In Progress"),
    ("pending_customer", "Pending Customer"), ("resolved", "Resolved"), ("closed", "Closed"),
    ("escalated", "Escalated"), ("reopened", "Reopened"), ("cancelled", "Cancelled"),
]


class PadcareInstallation(MailThreadMixin, BaseModel):
    _name = "padcare.installation"
    _description = "Installation"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]

    name = Char("Installation Reference", readonly=True)
    sale_order_id = Many2one("padcare.sale.order", string="Sales Order", required=True)
    customer_id = Many2one("padcare.customer", string="Customer")
    site_name = Char("Site Name")
    site_address = Char("Site Address")
    city = Char("City", default="Pune")
    contact_person = Char("Client POC")
    contact_phone = Char("Client POC Phone")
    state = Selection(INST_STATES, string="Status", default="draft", readonly=True)
    required_date = Date("Required Installation Date")
    asset_class = Char("Asset Class")
    required_qty = Float("Required Qty", default=1.0)
    vm_required = Boolean("Vending Machine Required", default=False)

    # S1 reservation
    reservation_ref = Char("Reservation Reference")
    reservation_active = Boolean("Reservation Active", default=False, readonly=True)
    reserved_qty = Float("Reserved Qty", default=0.0)
    reserved_serials = Text("Reserved Serials / Lots")
    reservation_valid_till = Date("Reservation Valid Till")
    shortage_flag = Boolean("Stock Shortage", default=False)
    shortage_reason = Text("Shortage / Revised Plan Reason")

    # S2 dispatch / challan
    challan_no = Char("Delivery Challan No.")
    challan_date = Date("Challan Date")
    challan_qty = Float("Challan Qty", default=0.0)
    challan_serials = Text("Challan VM Serials")
    invoice_required = Boolean("Invoice Copy Required (last service)", default=False)
    invoice_copy_attached = Boolean("Invoice Copy Attached", default=False)
    invoice_exception_approved = Boolean("Invoice Exception Approved", default=False, readonly=True)
    invoice_exception_reason = Text("Invoice Exception Reason", readonly=True)

    # S3 survey & scheduling
    survey_done = Boolean("Survey Done", default=False)
    survey_date = Date("Survey Date")
    survey_attempts = Integer("Survey Attempts", default=0, readonly=True)
    survey_mounting_space = Boolean("Mounting Space Available", default=False)
    survey_power = Boolean("Power Supply Available", default=False)
    survey_network = Char("Network Availability")
    survey_network_type = Char("Network Type")
    survey_entry_parameters = Text("Entry Process / Gate Parameters")
    survey_client_poc = Char("Client POC at Survey")
    extra_locations = Integer("Extra In-site Locations", default=0)
    survey_estimated_minutes = Integer("Estimated Installation Minutes", default=60)
    install_date = Date("Installation Date")
    install_time_slot = Char("Installation Time Slot")

    # S4 gate pass
    gate_pass_required = Boolean("Gate Pass Required", default=False)
    gate_pass_status = Selection(
        [("not_required", "Not Required"), ("pending", "Pending"), ("approved", "Approved")],
        string="Gate Pass Status", default="not_required", readonly=True)
    gate_pass_no = Char("Gate Pass No.")
    gate_pass_issuer = Char("Gate Pass Issuer")
    gate_pass_valid_from = Date("Gate Pass Valid From")
    gate_pass_valid_to = Date("Gate Pass Valid To")

    # S5 route / beat
    route_date = Date("Route Date")
    route_sequence = Integer("Route Sequence", default=0)
    route_eta = Char("Route ETA")
    stop_minutes = Integer("Stop Duration (min)", default=30)
    route_mode = Selection([("optimized", "Optimised"), ("manual", "Manual")], string="Route Mode", default="optimized")
    route_reason = Text("Manual Route / Maps Failure Reason")
    beat_id = Many2one("padcare.field.beat", string="Beat")
    technician_id = Many2one("padcare.field.technician", string="Technician")
    vehicle_id = Many2one("padcare.field.vehicle", string="Vehicle")

    # S6 assignment & load handover
    ppe_checked = Boolean("PPE Checked", default=False)
    load_ack = Boolean("Load Handover Acknowledged", default=False)
    load_ack_challan_no = Char("Load Ack Challan No.")

    # S7 execution
    agreed_position = Char("Agreed Position")
    actual_position = Char("Actual Position")
    installed_serials = Text("Installed Serials / Lots")
    installed_qty = Float("Installed Qty", default=0.0)
    client_signature = Char("Client Signature / Name")
    position_deviation_note = Text("Position Deviation Note")
    started_on = Datetime("Started On", readonly=True)

    # S8 proof capture
    proof_photo_site = Boolean("Site-context Photo", default=False)
    proof_photo_asset = Boolean("Installed-asset Photo", default=False)
    proof_geotag = Char("Geotag (lat,lng)")
    geo_distance_m = Float("Geotag Distance from Site (m)", default=0.0)
    geo_flagged = Boolean("Geotag Flagged (>250 m)", default=False, readonly=True)
    proof_timestamp = Datetime("Proof Timestamp", readonly=True)
    proof_receipt = Boolean("Signed Receipt Captured", default=False)
    proof_sync_state = Selection([("not_ready", "Not Ready"), ("synced", "Synced"), ("pending_offline", "Offline - Pending Sync")],
                                 string="Proof Sync", default="not_ready", readonly=True)

    # S9 verification & completion
    verified_by_id = Many2one("res.users", string="Verified By", readonly=True)
    verified_on = Datetime("Verified On", readonly=True)
    proof_rejected_reason = Text("Proof Rejection Reason", readonly=True)
    recapture_due_on = Date("Recapture Due On", readonly=True)
    completed_on = Datetime("Completed On", readonly=True)

    # exceptions
    defer_reason_code = Selection(sel([k for k, _ in DEFER_REASONS]), string="Deferral Reason")
    defer_notes = Text("Deferral Notes")
    defer_new_date = Date("Proposed New Date")
    kam_notified = Boolean("KAM Notified", default=False, readonly=True)
    remarks = Text("Remarks")

    def _display_name(self):
        base = self.name or ("Installation #%s" % self.id)
        return ("%s - %s" % (base, self.site_name)) if self.site_name else base

    def _check_write(self, vals):
        if self.env.su or self.env.uid == 1:
            return
        if self.state in ("completed", "cancelled") and not _role(self.env, ADM):
            raise UserError("This installation is locked because it is %s." % self.state)
        for f in INST_SYSTEM_FIELDS:
            if f in vals and not _role(self.env, ADM):
                raise AccessError("Field '%s' is system managed and cannot be edited directly." % f)

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = dict(vals)
        so_id = to_int(vals.get("sale_order_id"))
        if not so_id:
            raise ValidationError("Select the Sales Order for this installation.")
        so = env["padcare.sale.order"].sudo().browse([so_id])
        if not so:
            raise ValidationError("The selected Sales Order no longer exists.")
        if not vals.get("customer_id"):
            vals["customer_id"] = so.customer_id.id if so.customer_id else None
        customer = env["padcare.customer"].sudo().browse([to_int(vals.get("customer_id"))]) if vals.get("customer_id") else None
        if not vals.get("site_name") and customer:
            vals["site_name"] = clean_str(customer.site_name) or customer.name
        if not vals.get("site_address") and customer:
            vals["site_address"] = clean_str(customer.site_address) or clean_str(getattr(customer, "street", ""))
        if not vals.get("city") and customer:
            vals["city"] = clean_str(customer.site_city) or clean_str(getattr(customer, "city", "")) or "Pune"
        if not vals.get("contact_person") and customer:
            vals["contact_person"] = clean_str(customer.site_poc_name) or clean_str(customer.poc_name)
            vals["contact_phone"] = clean_str(customer.site_poc_phone) or clean_str(customer.poc_phone)
        if not vals.get("agreed_position"):
            vals["agreed_position"] = "Reception / common area"
        if not vals.get("name"):
            vals["name"] = next_code(env, "padcare.installation")
        vals["state"] = "draft"
        vals["reservation_active"] = False
        vals["gate_pass_status"] = "not_required"
        vals["survey_attempts"] = 0
        vals["proof_sync_state"] = "not_ready"
        return vals

    # ---- reservation -----------------------------------------------------
    def action_reserve(self, reservation_ref="", reserved_qty=0, reserved_serials="",
                       reservation_valid_till="", asset_class="", shortage_reason=""):
        self.ensure_one()
        env = self.env
        _require(env, WHS, CS, ONB, SUP, ADM)
        if self.state not in ("draft", "on_hold"):
            raise UserError("Stock can only be reserved while the installation is pending reservation.")
        ref = clean_str(reservation_ref)
        if not ref:
            raise ValidationError("Reservation reference is required.")
        qty = _num(reserved_qty, "reserved quantity", 0.01)
        valid = _iso_date(reservation_valid_till)
        if not valid:
            raise ValidationError("Reservation validity date is required (no installation promise without an active reservation).")
        if valid < _today().isoformat():
            raise ValidationError("Reservation validity date cannot be in the past.")
        serials = _serial_list(reserved_serials)
        required = float(self.required_qty or 1.0)
        if self.vm_required and not serials:
            raise ValidationError("Vending machines need an available serial / lot in the reservation (PAR-011).")
        short = qty < required
        vals = {
            "reservation_ref": ref, "reserved_qty": qty, "reserved_serials": ", ".join(serials),
            "reservation_valid_till": valid, "reservation_active": True, "shortage_flag": short,
            "asset_class": clean_str(asset_class) or self.asset_class,
        }
        if short:
            note = clean_str(shortage_reason)
            if not note:
                raise ValidationError("Short stock: record a partial / revised plan reason, or leave the installation On Hold.")
            vals["shortage_reason"] = note
            vals["state"] = "draft"
            self.sudo().write(vals)
            self._log_event("Partial reservation", "Short stock: reserved %s of %s. %s" % (qty, required, note), "warn")
        else:
            vals["state"] = "draft"
            vals["shortage_reason"] = clean_str(shortage_reason)
            self.sudo().write(vals)
            self._log_event("Stock reserved", "%s reserved against %s (valid till %s)." % (ref, self.name, valid), "good")
        return {"ok": True, "state": vals["state"], "shortage": short}

    def action_hold(self, reason=""):
        self.ensure_one()
        _require(self.env, WHS, SUP, OPS, CS, ADM)
        reason = clean_str(reason)
        if not reason:
            raise ValidationError("A reason is required to place the installation On Hold.")
        if self.state in ("completed", "cancelled"):
            raise UserError("Completed or cancelled installations cannot be put on hold.")
        self.sudo().write({"state": "on_hold", "shortage_flag": True, "shortage_reason": reason})
        self._log_event("Installation on hold", reason, "warn")
        return {"ok": True, "state": "on_hold"}

    # ---- dispatch & challan ---------------------------------------------
    def action_override_invoice_exception(self, reason=""):
        self.ensure_one()
        _require(self.env, SUP, ADM)
        reason = clean_str(reason)
        if not reason:
            raise ValidationError("A reason is required for the invoice copy override.")
        if not self.invoice_required:
            raise UserError("This installation does not require a last-service invoice copy.")
        self.sudo().write({"invoice_exception_approved": True, "invoice_exception_reason": reason})
        self._log_event("Invoice exception override", reason, "warn")
        return {"ok": True}

    def action_dispatch(self, challan_no="", challan_qty=0, challan_serials="", challan_date="",
                        invoice_copy_attached=False, invoice_required=None):
        self.ensure_one()
        env = self.env
        _require(env, WHS, SUP, ADM)
        if not self.reservation_active:
            raise UserError("Dispatch requires an active stock reservation (S1 -> S2 gate).")
        if self.state not in ("draft", "on_hold"):
            raise UserError("Dispatch is only possible before installation scheduling.")
        if self.state == "on_hold":
            raise UserError("Release the hold / complete reservation before dispatching.")
        no = clean_str(challan_no)
        if not no:
            raise ValidationError("Delivery challan number is required.")
        qty = _num(challan_qty, "challan quantity", 0.01)
        if qty > float(self.reserved_qty or 0.0):
            raise ValidationError("Challan quantity cannot exceed the reserved quantity.")
        serials = _serial_list(challan_serials)
        if self.vm_required and not serials:
            raise ValidationError("Challan must list the issued vending machine serials (PAR-011).")
        reserved_serials = _serial_list(self.reserved_serials)
        if self.vm_required and reserved_serials:
            bad = [s for s in serials if s not in reserved_serials]
            if bad:
                raise ValidationError("Challan serials are not part of the reservation: %s." % ", ".join(bad))
        if invoice_required is not None:
            self.sudo().write({"invoice_required": bool(invoice_required)})
        inv_req = bool(self.invoice_required) if invoice_required is None else bool(invoice_required)
        if inv_req and not invoice_copy_attached and not self.invoice_exception_approved:
            raise UserError("Invoice copy missing for a last-service dispatch. Supervisor override with a reason is required.")
        vals = {
            "challan_no": no, "challan_qty": qty, "challan_serials": ", ".join(serials),
            "challan_date": _iso_date(challan_date) or _today().isoformat(),
            "invoice_copy_attached": bool(invoice_copy_attached),
            "invoice_required": inv_req,
        }
        self.sudo().write(vals)
        self._log_event("Dispatched", "Challan %s issued for qty %s%s." % (
            no, qty, (" (Invoice copy attached)" if invoice_copy_attached else " (invoice exception)")), "good")
        return {"ok": True, "state": self.state}

    # ---- pre-install survey & scheduling --------------------------------
    def action_record_survey(self, mounting_space=False, power=False, network="", network_type="",
                             extra_locations=0, gate_pass_required=False, survey_date="",
                             entry_parameters="", client_poc="", estimated_minutes=60, override_reason=""):
        self.ensure_one()
        env = self.env
        _require(env, SUP, ADM)
        if self.state in ("completed", "cancelled"):
            raise UserError("This installation is closed.")
        attempts = int(self.survey_attempts or 0)
        if attempts >= MAX_SURVEY_ATTEMPTS and not (clean_str(override_reason) and _role(env, CEO, ADM)):
            raise UserError("Maximum %s survey attempts reached - escalate to the Manager (PAR-903)." % MAX_SURVEY_ATTEMPTS)
        if not mounting_space:
            raise ValidationError("Survey failed: mounting space is mandatory before installation.")
        if not power:
            raise ValidationError("Survey failed: power supply is mandatory before installation.")
        if not clean_str(network):
            raise ValidationError("Survey failed: record network availability.")
        extra = to_int(extra_locations) or 0
        if extra < 0:
            raise ValidationError("Extra in-site locations cannot be negative.")
        sdate = _iso_date(survey_date) or _today().isoformat()
        vals = {
            "survey_done": True, "survey_date": sdate, "survey_attempts": attempts + 1,
            "survey_mounting_space": True, "survey_power": True, "survey_network": clean_str(network),
            "survey_network_type": clean_str(network_type), "extra_locations": extra,
            "gate_pass_required": bool(gate_pass_required),
            "gate_pass_status": "pending" if gate_pass_required else "not_required",
            "survey_entry_parameters": clean_str(entry_parameters), "survey_client_poc": clean_str(client_poc),
            "survey_estimated_minutes": to_int(estimated_minutes) or 60,
            "stop_minutes": (to_int(estimated_minutes) or 30) + extra * EXTRA_LOCATION_MIN,
        }
        self.sudo().write(vals)
        self._log_event("Pre-install survey recorded",
                        "Attempt %s. Mounting space and power confirmed. Network: %s. Extra locations: %s. Gate pass: %s." % (
                            attempts + 1, network, extra, "required" if gate_pass_required else "not required"), "good")
        return {"ok": True, "survey_attempts": attempts + 1, "gate_pass_required": bool(gate_pass_required)}

    def action_schedule(self, install_date="", install_time_slot=""):
        self.ensure_one()
        env = self.env
        _require(env, SUP, ADM)
        if not self.reservation_active:
            raise UserError("No installation date can be promised without an active reservation.")
        if not self.survey_done:
            raise UserError("A mandatory pre-install survey is required before scheduling.")
        date = _iso_date(install_date)
        if not date:
            raise ValidationError("Select the installation date.")
        if self.survey_date and date < _iso_date(self.survey_date):
            raise ValidationError("Installation date cannot be before the survey date.")
        if self.reservation_valid_till and date > _iso_date(self.reservation_valid_till):
            raise ValidationError("Installation date falls outside the reservation validity (%s)." % _iso_date(self.reservation_valid_till))
        if not clean_str(install_time_slot):
            raise ValidationError("Select an installation time slot.")
        if self.state in ("completed", "cancelled"):
            raise UserError("This installation is closed.")
        gate = bool(self.gate_pass_required)
        state = "gate_pass_pending" if gate else "scheduled"
        self.sudo().write({"install_date": date, "install_time_slot": clean_str(install_time_slot), "state": state,
                           "gate_pass_status": "pending" if gate else "not_required"})
        self._log_event("Installation scheduled", "%s %s. %s" % (
            date, install_time_slot, "Gate pass required before routing." if gate else "Gate pass not required."), "good")
        return {"ok": True, "state": state}

    # ---- gate pass -------------------------------------------------------
    def action_record_gate_pass(self, gate_pass_no="", issuer="", valid_from="", valid_to=""):
        self.ensure_one()
        env = self.env
        _require(env, OPS, SUP, ADM)
        if not self.gate_pass_required:
            raise UserError("This site is not flagged for a gate pass.")
        if self.state != "gate_pass_pending":
            raise UserError("The installation is not waiting for a gate pass.")
        no, who = clean_str(gate_pass_no), clean_str(issuer)
        vf, vt = _iso_date(valid_from), _iso_date(valid_to)
        if not no or not who or not vf or not vt:
            raise ValidationError("Gate pass number, issuer and validity dates are required.")
        visit = _iso_date(self.install_date)
        if not visit or visit < vf or visit > vt:
            raise ValidationError("Gate pass validity must cover the installation visit date (PAR-038).")
        self.sudo().write({"gate_pass_no": no, "gate_pass_issuer": who, "gate_pass_valid_from": vf,
                           "gate_pass_valid_to": vt, "gate_pass_status": "approved", "state": "scheduled"})
        self._log_event("Gate pass recorded", "Pass %s issued by %s valid %s to %s." % (no, who, vf, vt), "good")
        return {"ok": True, "state": "scheduled"}

    def action_mark_gate_pass_not_required(self, note=""):
        self.ensure_one()
        _require(self.env, OPS, SUP, ADM)
        if self.gate_pass_required:
            raise UserError("This site is flagged as requiring a gate pass; record the pass details instead.")
        self.sudo().write({"gate_pass_status": "not_required"})
        self._log_event("Gate pass not required", clean_str(note) or "Site is not flagged for a gate pass.", "info")
        return {"ok": True, "state": self.state}

    # ---- route planning --------------------------------------------------
    def action_plan_route(self, route_date="", sequence=0, eta="", stop_minutes=0, technician_id=None,
                          vehicle_id=None, route_mode="optimized", route_reason="", beat_id=None):
        self.ensure_one()
        env = self.env
        _require(env, OPS, SUP, ADM)
        if self.state != "scheduled":
            raise UserError("Route planning requires a scheduled installation with gate pass cleared.")
        if self.gate_pass_required and self.gate_pass_status != "approved":
            raise UserError("Cannot move to Route Planned while the gate pass is pending at a flagged site.")
        rdate = _iso_date(route_date)
        visit = _iso_date(self.install_date)
        if not rdate:
            raise ValidationError("Route date is required.")
        if not visit or rdate >= visit:
            raise ValidationError("The route / beat must be planned on a day prior to the installation visit.")
        mode = route_mode if route_mode in ("optimized", "manual") else "optimized"
        if mode == "manual" and not clean_str(route_reason):
            raise ValidationError("A reason is required for a manual sequence / maps failure.")
        mins = to_int(stop_minutes) or 30
        minimum = 30 + max(0, int(self.extra_locations or 0)) * EXTRA_LOCATION_MIN
        if mins < minimum:
            raise ValidationError("Stop duration must include the add-on for extra in-site locations (%s min)." % minimum)
        tech_id = to_int(technician_id)
        if tech_id:
            self._check_stop_limit(env, tech_id, rdate)
        vals = {"route_date": rdate, "route_sequence": to_int(sequence) or 1, "route_eta": clean_str(eta) or "09:00",
                "stop_minutes": mins, "route_mode": mode, "route_reason": clean_str(route_reason),
                "state": "route_planned"}
        if tech_id:
            vals["technician_id"] = tech_id
        if to_int(vehicle_id):
            vals["vehicle_id"] = to_int(vehicle_id)
        if to_int(beat_id):
            vals["beat_id"] = to_int(beat_id)
        self.sudo().write(vals)
        self._log_event("Route planned", "Route %s seq %s ETA %s (%s)." % (rdate, vals["route_sequence"], vals["route_eta"], mode), "good")
        return {"ok": True, "state": "route_planned"}

    def _check_stop_limit(self, env, tech_id, rdate, exclude_id=None):
        dom = [("technician_id", "=", tech_id), ("route_date", "=", rdate),
               ("state", "in", ["route_planned", "technician_assigned", "installation_in_progress",
                                "proof_captured", "verified"])]
        rows = env["padcare.installation"].sudo().search(dom)
        count = len([r for r in rows if r.id != (exclude_id or self.id)])
        if count >= STOP_LIMIT:
            raise UserError("Technician is at the daily stop limit (%s stops, PAR-037)." % STOP_LIMIT)
        return count

    # ---- assignment & load handover -------------------------------------
    def action_assign_technician(self, technician_id=None, ppe_confirmed=False, load_ack=False,
                                 load_ack_challan_no=""):
        self.ensure_one()
        env = self.env
        _require(env, SUP, ADM)
        if self.state != "route_planned":
            raise UserError("Plan the route before assigning a technician.")
        tid = to_int(technician_id) or (self.technician_id.id if self.technician_id else None)
        if not tid:
            raise ValidationError("Select one accountable technician for this stop.")
        tech = env["padcare.field.technician"].sudo().browse([tid])
        if not tech or not tech.exists() or not tech.active:
            raise ValidationError("Select an active technician.")
        if not self.challan_no:
            raise UserError("Load acknowledgement must reference the delivery challan; dispatch the installation first.")
        if not ppe_confirmed:
            raise ValidationError("Confirm the PPE checklist before assigning the technician.")
        if not load_ack:
            raise ValidationError("Load handover acknowledgement is required before technician assignment.")
        ack_no = clean_str(load_ack_challan_no)
        if ack_no and ack_no != clean_str(self.challan_no):
            raise ValidationError("Load acknowledgement must reference challan %s." % self.challan_no)
        self._check_stop_limit(env, tid, _iso_date(self.route_date))
        self.sudo().write({"technician_id": tid, "ppe_checked": True, "load_ack": True,
                           "load_ack_challan_no": ack_no or self.challan_no, "state": "technician_assigned"})
        self._log_event("Technician assigned", "%s assigned (PPE checked, load acknowledged against %s)." % (
            tech.name, self.challan_no), "good")
        return {"ok": True, "state": "technician_assigned"}

    # ---- execution & sign-off -------------------------------------------
    def _ensure_tech(self):
        env = self.env
        if _role(env, ADM) or env.su:
            return
        tech = self.technician_id.sudo() if self.technician_id else None
        if not tech or not tech.user_id or tech.user_id.id != env.uid:
            raise AccessError("Only the assigned technician can perform this step.")

    def action_start_installation(self):
        self.ensure_one()
        env = self.env
        _require(env, TECH, SUP, ADM)
        if env.uid != 1 and not _role(env, SUP, ADM):
            self._ensure_tech()
        if self.state != "technician_assigned":
            raise UserError("Installation can only start after technician assignment and load handover.")
        self.sudo().write({"state": "installation_in_progress", "started_on": now_str()})
        self._log_event("Installation started", "Technician started work at site %s." % (self.site_name or ""), "info")
        return {"ok": True, "state": "installation_in_progress"}

    def action_record_installation(self, installed_serials="", installed_qty=None, client_signature="",
                                   actual_position="", position_deviation_note=""):
        self.ensure_one()
        env = self.env
        _require(env, TECH, SUP, ADM)
        self._ensure_tech()
        if self.state != "installation_in_progress":
            raise UserError("Start the installation before recording installed assets.")
        qty = _num(installed_qty if installed_qty not in (None, "") else 1, "installed quantity", 0.01)
        if qty > float(self.challan_qty or 0.0):
            raise ValidationError("Installed quantity cannot exceed the challan quantity (%s)." % self.challan_qty)
        serials = _serial_list(installed_serials)
        if self.vm_required:
            if not serials:
                raise ValidationError("Record the installed vending machine serial / lot.")
            challan_serials = _serial_list(self.challan_serials)
            bad = [s for s in serials if challan_serials and s not in challan_serials]
            if bad:
                raise ValidationError("Installed VM serial not found in the issued challan registry: %s." % ", ".join(bad))
            if len(serials) > int(self.challan_qty or 0):
                raise ValidationError("Installed VM count cannot exceed the challan quantity.")
        agreed = clean_str(self.agreed_position)
        actual = clean_str(actual_position)
        if agreed and actual and actual != agreed and not clean_str(position_deviation_note):
            raise ValidationError("Record a position deviation note when the installed position differs from the agreed position.")
        if not clean_str(client_signature):
            raise ValidationError("Client signature / name is mandatory for installation sign-off.")
        self.sudo().write({
            "installed_serials": ", ".join(serials), "installed_qty": qty,
            "client_signature": clean_str(client_signature), "actual_position": actual or agreed,
            "position_deviation_note": clean_str(position_deviation_note),
        })
        self._log_event("Installation recorded", "Qty %s installed%s. Signed by %s." % (
            qty, (", serials: %s" % ", ".join(serials)) if serials else "", client_signature), "good")
        return {"ok": True}

    def action_capture_proof(self, site_photo=False, asset_photo=False, geotag="", receipt=False,
                             geo_distance_m=0.0, offline=False):
        self.ensure_one()
        env = self.env
        _require(env, TECH, SUP, ADM)
        self._ensure_tech()
        if self.state != "installation_in_progress":
            raise UserError("Proof can only be captured while the installation is in progress.")
        if not self.installed_qty:
            raise UserError("Record the installation details before capturing proof.")
        missing = []
        if not site_photo:
            missing.append("site-context photo")
        if not asset_photo:
            missing.append("installed-asset photo")
        if not clean_str(geotag):
            missing.append("geotag")
        if not receipt:
            missing.append("signed receipt")
        if missing:
            raise ValidationError("Proof set incomplete: %s. The installation stays In Progress." % ", ".join(missing))
        dist = _num(geo_distance_m if geo_distance_m not in (None, "") else 0.0, "geotag distance", 0.0)
        flagged = dist > GEO_TOLERANCE_M
        sync = "pending_offline" if offline else "synced"
        self.sudo().write({
            "proof_photo_site": True, "proof_photo_asset": True, "proof_geotag": clean_str(geotag),
            "geo_distance_m": dist, "geo_flagged": flagged, "proof_receipt": True,
            "proof_timestamp": now_str(), "proof_sync_state": sync, "state": "proof_captured",
        })
        detail = "Proof captured (geotag %s m%s)%s." % (dist, ", FLAGGED > %s m" % int(GEO_TOLERANCE_M) if flagged else "",
                                                        " - queued for offline sync" if offline else "")
        self._log_event("Proof captured", detail, "warn" if flagged else "good")
        return {"ok": True, "state": "proof_captured", "geo_flagged": flagged, "offline": bool(offline)}

    # ---- verification & completion --------------------------------------
    def action_verify(self, approved=True, reason_code="", reason=""):
        self.ensure_one()
        env = self.env
        _require(env, OPS, ADM)
        if self.state != "proof_captured":
            raise UserError("Only captured proof awaiting verification can be verified or rejected.")
        if not approved:
            code, why = clean_str(reason_code), clean_str(reason)
            if not code or not why:
                raise ValidationError("Proof rejection requires a reason code and reason.")
            due = (_today() + datetime.timedelta(days=1)).isoformat()
            if datetime.date.fromisoformat(due).weekday() == 6:
                due = (_today() + datetime.timedelta(days=2)).isoformat()
            self.sudo().write({"state": "installation_in_progress", "proof_rejected_reason": "%s: %s" % (code, why),
                               "recapture_due_on": due, "proof_sync_state": "not_ready"})
            self._log_event("Proof rejected", "Reason %s: %s. Recapture within 1 business day (by %s)." % (code, why, due), "warn")
            return {"ok": True, "state": "installation_in_progress", "recapture_due_on": due}
        self.sudo().write({"state": "verified", "verified_by_id": env.uid, "verified_on": now_str(),
                           "proof_rejected_reason": ""})
        self._log_event("Proof verified", "Independent proof verification passed (PAR-915).", "good")
        return {"ok": True, "state": "verified"}

    def action_complete(self, remarks=""):
        self.ensure_one()
        env = self.env
        _require(env, OPS, ADM)
        if self.state != "verified":
            raise UserError("Installation can only be completed after proof is verified.")
        self.sudo().write({"state": "completed", "completed_on": now_str(), "remarks": clean_str(remarks) or self.remarks})
        so = env["padcare.sale.order"].sudo().browse([self.sale_order_id.id]) if self.sale_order_id else None
        if so and so.exists():
            so.sudo().write({"state": "installed"})
            so._log_event("Installed", "Installation %s completed and verified." % self.name, "good")
        self._log_event("Installation completed", "Billing handover unlocked; Sales Order marked Installed.", "good")
        return {"ok": True, "state": "completed"}

    # ---- exceptions ------------------------------------------------------
    def action_defer(self, reason_code="", new_date="", notes=""):
        self.ensure_one()
        env = self.env
        _require(env, SUP, OPS, CS, ADM)
        code = clean_str(reason_code)
        if code not in dict(DEFER_REASONS):
            raise ValidationError("Select a valid deferral reason code.")
        if self.state in ("completed", "cancelled"):
            raise UserError("Completed or cancelled installations cannot be deferred.")
        nd = _iso_date(new_date)
        if new_date and not nd:
            raise ValidationError("Enter a valid proposed new date.")
        self.sudo().write({"state": "deferred", "defer_reason_code": code, "defer_notes": clean_str(notes),
                           "defer_new_date": nd or None, "kam_notified": True})
        self._log_event("Installation deferred", "Reason: %s. KAM notified. Proposed new date: %s." % (code, nd or "not set"), "warn")
        return {"ok": True, "state": "deferred"}

    def action_reschedule(self, new_date=""):
        self.ensure_one()
        env = self.env
        _require(env, SUP, OPS, ADM)
        if self.state not in ("deferred", "rescheduled"):
            raise UserError("Only a deferred installation can be rescheduled.")
        date = _iso_date(new_date) or _iso_date(self.defer_new_date)
        if not date:
            raise ValidationError("Select the new installation date.")
        if self.reservation_valid_till and date > _iso_date(self.reservation_valid_till):
            raise ValidationError("The new date falls outside reservation validity (%s)." % _iso_date(self.reservation_valid_till))
        gate_ok = True
        if self.gate_pass_required:
            vf, vt = _iso_date(self.gate_pass_valid_from), _iso_date(self.gate_pass_valid_to)
            gate_ok = bool(vf and vt and vf <= date <= vt)
        state = "scheduled" if (not self.gate_pass_required or gate_ok) else "gate_pass_pending"
        vals = {"state": "rescheduled", "install_date": date, "defer_new_date": date}
        self.sudo().write(vals)
        self._log_event("Rescheduled", "New installation date %s; moving to Scheduled." % date, "info")
        self.sudo().write({"state": state, "gate_pass_status": "approved" if (self.gate_pass_required and gate_ok) else ("pending" if self.gate_pass_required else "not_required")})
        return {"ok": True, "state": state, "install_date": date}

    def action_cancel(self, reason=""):
        self.ensure_one()
        _require(self.env, OPS, SUP, ADM)
        if self.state == "completed":
            raise UserError("Completed installations cannot be cancelled.")
        self.sudo().write({"state": "cancelled", "remarks": clean_str(reason) or self.remarks})
        self._log_event("Installation cancelled", clean_str(reason) or "Cancelled.", "warn")
        return {"ok": True, "state": "cancelled"}


# ---------------------------------------------------------------------------
# WF-07 Service Request to Resolution
# ---------------------------------------------------------------------------
ROOT_CAUSES = [
    ("consumable_empty", "Consumable empty"), ("dispenser_jam", "Dispenser / VM jam"),
    ("accessory_worn", "Accessory worn / missing"), ("power_issue", "Power issue"),
    ("network_issue", "Network / connectivity issue"), ("site_access", "Site access issue"),
    ("usage_error", "User / usage error"), ("damage", "Physical damage"), ("other", "Other"),
]
ASSIGNMENT_MODES = [
    ("remote_guidance", "Remote guidance"), ("next_visit", "Attach to next visit"),
    ("ad_hoc_visit", "Ad-hoc visit"), ("replacement_asset", "Replacement asset"),
    ("service_credit", "Service credit"),
]
TICKET_OPEN_STATES = ["open", "assigned", "in_progress", "pending_customer", "escalated", "reopened"]


def _user_for_group(env, code):
    row = env.cr.execute(
        "SELECT u.id FROM res_users u JOIN res_groups_users_rel r ON r.user_id=u.id "
        "JOIN res_groups g ON g.id=r.gid WHERE g.code=? AND u.active=1 ORDER BY u.id LIMIT 1", (code,)).fetchone()
    return row[0] if row else None


class PadcareServiceTicket(MailThreadMixin, BaseModel):
    _name = "padcare.service.ticket"
    _description = "Service Ticket"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]

    name = Char("Ticket ID", readonly=True)
    customer_id = Many2one("padcare.customer", string="Customer", required=True)
    site_name = Char("Site Name")
    site_address = Char("Site Address")
    sale_order_id = Many2one("padcare.sale.order", string="Sales Order")
    asset_ref = Char("Asset / VM Serial")
    service_visit_ref = Char("Service Visit Ref")
    invoice_ref = Char("Invoice Ref")
    channel = Selection(TICKET_CHANNELS, string="Intake Channel", default="phone", required=True)
    category = Selection(TICKET_CATEGORIES, string="Category", required=True)
    description = Text("Description", required=True)
    requester_name = Char("Requester Name")
    requester_phone = Char("Requester Phone")
    requester_verified = Boolean("Requester Verified", default=True)
    duplicate_confirmed = Boolean("Duplicate Check Confirmed", default=False)
    priority = Selection([("low", "Low"), ("medium", "Medium"), ("high", "High"), ("urgent", "Urgent")],
                         string="Priority", default="medium")
    ps_note = Text("PS / Intake Note")

    queue = Selection(TICKET_QUEUES, string="Queue")
    owner_id = Many2one("res.users", string="Owner")
    state = Selection(TICKET_STATES, string="Status", default="open", readonly=True)
    created_on = Datetime("Created On", readonly=True)
    due_on = Datetime("TAT Due", readonly=True)
    first_response_on = Datetime("First Response", readonly=True)
    resolved_on = Datetime("Resolved On", readonly=True)
    closed_on = Datetime("Closed On", readonly=True)
    tat_status = Selection([("within_tat", "Within TAT"), ("tat_breached", "TAT Breached")],
                           string="TAT Status", default="within_tat", readonly=True)
    sla_reminder_sent = Boolean("50% Reminder Sent", default=False, readonly=True)
    escalated_at = Datetime("Escalated On", readonly=True)
    escalated_to_id = Many2one("res.users", string="Escalated To", readonly=True)
    escalation_level = Integer("Escalation Level", default=0, readonly=True)
    pause_started_on = Datetime("Paused On", readonly=True)
    pause_reason = Text("Pause Reason", readonly=True)
    paused_minutes = Integer("Paused Minutes", default=0, readonly=True)

    assignment_mode = Selection(ASSIGNMENT_MODES, string="Resolution Mode")
    adhoc_approved = Boolean("Ad-hoc Approved", default=False)
    assigned_technician_id = Many2one("padcare.field.technician", string="Assigned Technician")
    assignment_note = Text("Assignment Note")
    root_cause_code = Selection(ROOT_CAUSES, string="Root Cause")
    resolution_summary = Text("Resolution Summary")
    proof_photo = Boolean("Proof Photo Captured", default=False)
    service_card_ref = Char("Service Card Ref")
    replacement_serial = Char("Replacement Serial")
    readings = Char("Readings / Meter")
    confirmed_by_customer = Boolean("Confirmed by Customer", default=False)
    rating = Integer("Customer Rating (1-5)", default=0)
    rating_comment = Char("Rating Comment")
    low_rating_followup_due = Datetime("Low-rating Follow-up Due", readonly=True)
    auto_close_due = Datetime("Auto-close Due", readonly=True)
    auto_closed = Boolean("Auto-closed", default=False, readonly=True)
    reopened_count = Integer("Reopened Count", default=0, readonly=True)
    unlinked_flag = Boolean("Unlinked Flag", default=False, readonly=True)
    unlinked_accepted = Boolean("Unlinked Accepted by KAM", default=False, readonly=True)
    unlinked_accepted_by_id = Many2one("res.users", string="Unlinked Accepted By", readonly=True)

    def _display_name(self):
        base = self.name or ("Ticket #%s" % self.id)
        return ("%s - %s" % (base, self.category)) if self.category else base

    def _check_write(self, vals):
        if self.env.su or self.env.uid == 1:
            return
        if "state" in vals and not _role(self.env, ADM):
            raise AccessError("Ticket status is managed by the workflow.")
        protected = ("name", "created_on", "due_on", "tat_status", "escalation_level", "escalated_to_id",
                     "escalated_at", "sla_reminder_sent", "resolved_on", "closed_on", "auto_closed",
                     "reopened_count", "unlinked_flag")
        for f in protected:
            if f in vals and not _role(self.env, ADM):
                raise AccessError("Field '%s' is system managed and cannot be edited directly." % f)

    def _tat_hours(self):
        return REFILL_TAT_HOURS if self.category == "refill" else OTHER_TAT_HOURS

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = dict(vals)
        if not vals.get("customer_id"):
            raise ValidationError("Select the customer for this service request.")
        customer = env["padcare.customer"].sudo().browse([to_int(vals.get("customer_id"))])
        if not customer:
            raise ValidationError("The selected customer does not exist.")
        site = clean_str(vals.get("site_name")) or clean_str(customer.site_name) or clean_str(customer.name)
        if not site:
            raise ValidationError("Site is mandatory for a service ticket.")
        vals["site_name"] = site
        if not vals.get("site_address"):
            vals["site_address"] = clean_str(customer.site_address) or clean_str(getattr(customer, "street", ""))
        cat = clean_str(vals.get("category"))
        if cat not in dict(TICKET_CATEGORIES):
            raise ValidationError("Select a controlled service category.")
        vals["category"] = cat
        desc = clean_str(vals.get("description"))
        if len(desc) < 8:
            raise ValidationError("Enter a minimum description (at least 8 characters) of the issue.")
        vals["description"] = desc
        channel = clean_str(vals.get("channel")) or "phone"
        if channel not in dict(TICKET_CHANNELS):
            raise ValidationError("Select a valid intake channel.")
        vals["channel"] = channel
        asset = clean_str(vals.get("asset_ref"))
        invoice = clean_str(vals.get("invoice_ref"))
        if cat in VM_CATEGORIES and not asset:
            raise ValidationError("VM categories require the asset / machine reference (PAR-910).")
        if cat == "payment_not_dispensed" and not invoice:
            raise ValidationError("Payment / deduction complaints require the invoice reference.")
        vals["asset_ref"] = asset
        vals["invoice_ref"] = invoice
        # Unknown requester (no name / phone) is unverified and routed to KAM.
        rname, rphone = clean_str(vals.get("requester_name")), clean_str(vals.get("requester_phone"))
        verified = bool(vals.get("requester_verified")) and bool(rname or rphone)
        if not (rname or rphone):
            verified = False
            vals["requester_name"] = "Unknown requester"
        vals["requester_verified"] = verified
        if not verified:
            if vals.get("queue") and vals.get("queue") != "kam":
                raise ValidationError("Unknown / unverified requesters must be routed to the KAM queue.")
            vals["queue"] = "kam"
        # Duplicate check
        q = dict(customer_id=customer.id, site_name=site, category=cat)
        dom = [("customer_id", "=", customer.id), ("site_name", "=", site), ("category", "=", cat),
               ("state", "not in", ["closed", "cancelled"])]
        dup = env["padcare.service.ticket"].sudo().search(dom, limit=1)
        if dup and not vals.get("duplicate_confirmed"):
            raise ValidationError("Possible duplicate of %s for this site and category. Confirm the duplicate check to continue." % dup.name)
        now = _now()
        hours = REFILL_TAT_HOURS if cat == "refill" else OTHER_TAT_HOURS
        vals["name"] = next_code(env, "padcare.service.ticket")
        vals["state"] = "open"
        vals["created_on"] = _fmt_dt(now)
        vals["due_on"] = _fmt_dt(now + datetime.timedelta(hours=hours))
        vals["tat_status"] = "within_tat"
        vals["escalation_level"] = 0
        vals["reopened_count"] = 0
        vals["auto_closed"] = False
        vals["unlinked_accepted"] = False
        linked = bool(vals.get("sale_order_id") or vals.get("service_visit_ref") or asset or invoice)
        vals["unlinked_flag"] = not linked
        return vals

    def _log_auto(self, title, detail, kind="info"):
        return self._log_event(title, detail, kind)

    # ---- routing ---------------------------------------------------------
    def action_route(self, queue="", owner_id=None):
        self.ensure_one()
        env = self.env
        _require(env, CS, ONB, ADM)
        if self.state != "open":
            raise UserError("Only an open ticket can be routed.")
        q = clean_str(queue)
        if q not in dict(TICKET_QUEUES):
            raise ValidationError("Select exactly one queue.")
        if not self.requester_verified:
            if q != "kam":
                raise ValidationError("Unverified requesters must be routed to the KAM queue for verification.")
        else:
            expected = CATEGORY_QUEUE.get(self.category)
            if q != expected:
                raise ValidationError("Category '%s' routes to the %s queue, not %s." % (
                    self.category, dict(TICKET_QUEUES).get(expected, expected), dict(TICKET_QUEUES).get(q, q)))
        owner = to_int(owner_id)
        if not owner:
            raise ValidationError("Assign one owner to the ticket.")
        user = env["res.users"].sudo().browse([owner])
        if not user or not user.exists() or not user.active:
            raise ValidationError("Select an active owner.")
        self.sudo().write({"queue": q, "owner_id": owner, "state": "assigned", "first_response_on": now_str()})
        self._log_event("Ticket routed", "Queue: %s; owner: %s. Due %s." % (
            dict(TICKET_QUEUES)[q], user.name, self.due_on), "good")
        return {"ok": True, "state": "assigned", "queue": q, "owner_id": owner}

    # ---- resolution dispatch --------------------------------------------
    def action_assign(self, mode="", technician_id=None, note="", supervisor_approval=False,
                      replacement_serial=""):
        self.ensure_one()
        env = self.env
        _require(env, OPS, SUP, CS, FIN, ADM)
        if self.state not in ("assigned", "escalated", "reopened"):
            raise UserError("Assign a resolution mode to a routed / reopened ticket.")
        m = clean_str(mode)
        if m not in dict(ASSIGNMENT_MODES):
            raise ValidationError("Select a resolution mode.")
        tid = to_int(technician_id) or (self.assigned_technician_id.id if self.assigned_technician_id else None)
        if m == "ad_hoc_visit":
            if not supervisor_approval or not _role(env, SUP, ADM):
                raise AccessError("Ad-hoc visits require Supervisor approval.")
        if m == "service_credit" and not _role(env, FIN, ADM):
            raise AccessError("Service credit requires Finance approval.")
        if m in ("next_visit", "ad_hoc_visit", "replacement_asset") and not tid:
            raise ValidationError("Select the technician who will execute this resolution.")
        if m == "replacement_asset" and not clean_str(replacement_serial):
            raise ValidationError("Replacement asset mode requires the replacement serial.")
        vals = {"assignment_mode": m, "assignment_note": clean_str(note), "state": "assigned",
                "adhoc_approved": bool(supervisor_approval and m == "ad_hoc_visit")}
        if tid:
            vals["assigned_technician_id"] = tid
        if clean_str(replacement_serial):
            vals["replacement_serial"] = clean_str(replacement_serial)
        self.sudo().write(vals)
        self._log_event("Resolution assigned", "Mode: %s%s.%s" % (
            dict(ASSIGNMENT_MODES)[m], " (Supervisor approved)" if vals["adhoc_approved"] else "",
            (" %s" % clean_str(note)) if clean_str(note) else ""), "good")
        return {"ok": True, "state": "assigned", "assignment_mode": m}

    def _ensure_assigned_tech(self):
        env = self.env
        if env.su or _role(env, ADM, SUP):
            return
        tech = self.assigned_technician_id.sudo() if self.assigned_technician_id else None
        if tech and tech.user_id and tech.user_id.id == env.uid:
            return
        if not tech and _role(env, TECH):
            raise AccessError("This ticket is not assigned to you.")
        if tech and _role(env, TECH):
            raise AccessError("This ticket is assigned to another technician.")

    def action_start(self):
        self.ensure_one()
        _require(self.env, TECH, SUP, OPS, ADM)
        self._ensure_assigned_tech()
        if self.state not in ("assigned", "reopened", "escalated"):
            raise UserError("Only an assigned ticket can be started.")
        self.sudo().write({"state": "in_progress"})
        if not self.first_response_on:
            self.sudo().write({"first_response_on": now_str()})
        self._log_event("Work started", "Technician is working on the ticket.", "info")
        return {"ok": True, "state": "in_progress"}

    def action_pending_customer(self, reason=""):
        self.ensure_one()
        _require(self.env, TECH, SUP, OPS, CS, ADM)
        if self.state not in ("assigned", "in_progress", "escalated", "reopened"):
            raise UserError("Only an active ticket can be put on Pending Customer.")
        why = clean_str(reason)
        if not why:
            raise ValidationError("A reason is required to pause the ticket on Pending Customer.")
        self.sudo().write({"state": "pending_customer", "pause_started_on": now_str(), "pause_reason": why})
        self._log_event("Pending Customer", "TAT paused: %s" % why, "warn")
        return {"ok": True, "state": "pending_customer"}

    def action_resume_from_customer(self):
        self.ensure_one()
        env = self.env
        _require(env, TECH, SUP, OPS, CS, ADM)
        if self.state != "pending_customer":
            raise UserError("This ticket is not waiting on the customer.")
        now = _now()
        started = _parse_dt(self.pause_started_on) or now
        elapsed = max(0, int((now - started).total_seconds() // 60))
        due = _parse_dt(self.due_on) or now
        new_due = due + datetime.timedelta(minutes=elapsed)
        self.sudo().write({"state": "in_progress", "due_on": _fmt_dt(new_due),
                           "paused_minutes": int(self.paused_minutes or 0) + elapsed,
                           "pause_started_on": None})
        self._log_event("Resumed", "TAT paused for %s minute(s); due date moved to %s." % (elapsed, _fmt_dt(new_due)), "info")
        return {"ok": True, "state": "in_progress", "due_on": _fmt_dt(new_due)}

    def action_resolve(self, root_cause_code="", resolution_summary="", proof_photo=False,
                       service_card_ref="", readings="", replacement_serial=""):
        self.ensure_one()
        env = self.env
        _require(env, TECH, SUP, OPS, ADM)
        self._ensure_assigned_tech()
        if self.state not in ("in_progress", "pending_customer"):
            raise UserError("Only work in progress can be marked Resolved.")
        missing = []
        if clean_str(root_cause_code) not in dict(ROOT_CAUSES):
            missing.append("root-cause code")
        if not clean_str(resolution_summary):
            missing.append("resolution summary")
        if not proof_photo:
            missing.append("proof photo")
        if not clean_str(service_card_ref):
            missing.append("service-card link")
        if missing:
            raise ValidationError("Cannot resolve without: %s." % ", ".join(missing))
        now = _now()
        vals = {
            "state": "resolved", "root_cause_code": clean_str(root_cause_code),
            "resolution_summary": clean_str(resolution_summary), "proof_photo": True,
            "service_card_ref": clean_str(service_card_ref), "readings": clean_str(readings),
            "resolved_on": _fmt_dt(now), "auto_close_due": _fmt_dt(now + datetime.timedelta(days=AUTO_CLOSE_DAYS)),
            "pause_started_on": None,
        }
        if clean_str(replacement_serial):
            vals["replacement_serial"] = clean_str(replacement_serial)
        self.sudo().write(vals)
        self._log_event("Ticket resolved", "Root cause: %s. %s%s" % (
            clean_str(root_cause_code), clean_str(resolution_summary),
            " Replacement serial %s (WF-08 asset movement)." % clean_str(replacement_serial) if clean_str(replacement_serial) else ""), "good")
        return {"ok": True, "state": "resolved", "auto_close_due": vals["auto_close_due"]}

    # ---- confirmation, closure, rating, reopen ---------------------------
    def action_accept_unlinked(self, reason=""):
        self.ensure_one()
        _require(self.env, CS, ADM)
        if not self.unlinked_flag:
            raise UserError("This ticket is already linked to an asset, invoice, visit or Sales Order.")
        why = clean_str(reason)
        if not why:
            raise ValidationError("Record the KAM review reason for accepting an unlinked ticket.")
        self.sudo().write({"unlinked_accepted": True, "unlinked_accepted_by_id": self.env.uid})
        self._log_event("Unlinked ticket accepted", "KAM review: %s" % why, "warn")
        return {"ok": True}

    def _close_guard(self):
        if self.unlinked_flag and not self.unlinked_accepted:
            raise UserError("This ticket is unlinked and flagged for KAM review. Link it or have the KAM accept it before closing.")

    def action_confirm(self, rating=0, confirmed=True, note=""):
        self.ensure_one()
        env = self.env
        _require(env, CS, ADM)
        if self.state != "resolved":
            raise UserError("Only a Resolved ticket can be confirmed and closed.")
        self._close_guard()
        try:
            r = int(rating)
        except (TypeError, ValueError):
            raise ValidationError("Enter a customer rating from 1 to 5.")
        if r < 1 or r > 5:
            raise ValidationError("Enter a customer rating from 1 to 5.")
        now = _now()
        vals = {"state": "closed", "closed_on": _fmt_dt(now), "confirmed_by_customer": bool(confirmed),
                "rating": r, "rating_comment": clean_str(note)}
        follow = ""
        if r <= LOW_RATING:
            due = _fmt_dt(now + datetime.timedelta(hours=24))
            vals["low_rating_followup_due"] = due
            follow = " Low rating (%s/5): CS follow-up due within 24h (%s)." % (r, due)
        self.sudo().write(vals)
        self._log_event("Customer confirmed", "Rating %s/5.%s" % (r, follow), "warn" if r <= LOW_RATING else "good")
        return {"ok": True, "state": "closed", "low_rating": r <= LOW_RATING, "followup_due": vals.get("low_rating_followup_due")}

    def action_auto_close(self, now=None):
        self.ensure_one()
        env = self.env
        _require(env, CS, OPS, SUP, ADM)
        if self.state != "resolved":
            raise UserError("Only a Resolved ticket can be auto-closed.")
        now_dt = _parse_dt(now) or _now()
        due = _parse_dt(self.auto_close_due)
        if due and now_dt < due:
            raise UserError("Auto-close is allowed only after %s (3 days without customer response, PAR-052)." % self.auto_close_due)
        if self.confirmed_by_customer:
            raise UserError("Customer already confirmed this resolution.")
        self._close_guard()
        self.sudo().write({"state": "closed", "closed_on": _fmt_dt(now_dt), "auto_closed": True})
        self._log_event("Auto-closed", "No customer response within 3 days (PAR-052).", "info")
        return {"ok": True, "state": "closed", "auto_closed": True}

    def action_reopen(self, reason=""):
        self.ensure_one()
        env = self.env
        _require(env, CS, SUP, ADM)
        if self.state not in ("resolved", "closed"):
            raise UserError("Only a resolved or closed ticket can be reopened.")
        why = clean_str(reason)
        if not why:
            raise ValidationError("A reason is required to reopen the ticket.")
        now = _now()
        hours = self._tat_hours()
        self.sudo().write({
            "state": "reopened", "reopened_count": int(self.reopened_count or 0) + 1,
            "closed_on": None, "resolved_on": None, "confirmed_by_customer": False, "rating": 0,
            "auto_close_due": None, "low_rating_followup_due": None, "auto_closed": False,
            "due_on": _fmt_dt(now + datetime.timedelta(hours=hours)),
        })
        self._log_event("Ticket reopened", why, "warn")
        return {"ok": True, "state": "reopened"}

    def action_cancel(self, reason=""):
        self.ensure_one()
        _require(self.env, CS, SUP, ADM)
        if self.state in ("closed", "cancelled"):
            raise UserError("This ticket is already closed or cancelled.")
        self.sudo().write({"state": "cancelled", "closed_on": now_str()})
        self._log_event("Ticket cancelled", clean_str(reason) or "Cancelled.", "info")
        return {"ok": True, "state": "cancelled"}

    def action_escalate(self, reason="", level=1):
        self.ensure_one()
        env = self.env
        _require(env, SUP, OPS, CS, ADM)
        if self.state in ("closed", "cancelled"):
            raise UserError("Closed or cancelled tickets cannot be escalated.")
        target = _user_for_group(env, SUP) if int(level or 1) < 3 else _user_for_group(env, CEO)
        self.sudo().write({"state": "escalated", "escalated_at": now_str(), "escalation_level": max(int(level or 1), int(self.escalation_level or 0)),
                           "escalated_to_id": target})
        self._log_event("Ticket escalated", clean_str(reason) or "Manual escalation.", "warn")
        return {"ok": True, "state": "escalated"}

    def action_check_sla(self, now=None):
        self.ensure_one()
        env = self.env
        if self.state in ("closed", "cancelled", "pending_customer", "resolved"):
            return {"ok": True, "state": self.state, "sla_checked": False}
        now_dt = _parse_dt(now) or _now()
        due = _parse_dt(self.due_on)
        created = _parse_dt(self.created_on) or now_dt
        if not due:
            return {"ok": True, "state": self.state, "sla_checked": False}
        total = max((due - created).total_seconds(), 1)
        elapsed = (now_dt - created).total_seconds()
        ratio = elapsed / total
        changed = {}
        if ratio >= 0.5 and not self.sla_reminder_sent:
            changed["sla_reminder_sent"] = True
            self.sudo().write(changed)
            self._log_event("TAT 50% reminder", "Reminder sent to owner for ticket %s." % self.name, "info")
        if ratio >= 1.0 and self.tat_status != "tat_breached":
            sup = _user_for_group(env, SUP)
            changed = {"tat_status": "tat_breached", "escalation_level": max(2, int(self.escalation_level or 0)),
                       "escalated_at": now_str(), "escalated_to_id": sup}
            if self.state not in ("closed", "cancelled"):
                changed["state"] = "escalated"
            self.sudo().write(changed)
            self._log_event("TAT breached", "Auto-escalated to Supervisor at 100%% of TAT (PAR-053).", "warn")
        if ratio >= 1.5 and int(self.escalation_level or 0) < 3:
            mgr = _user_for_group(env, CEO) or _user_for_group(env, ADM)
            self.sudo().write({"escalation_level": 3, "escalated_to_id": mgr, "escalated_at": now_str()})
            self._log_event("150% escalation", "Escalated to Manager at 150%% of TAT (PAR-053).", "warn")
        return {"ok": True, "state": self.state, "ratio": ratio, "tat_status": self.tat_status,
                "escalation_level": self.escalation_level}

    @api_model
    def check_all_sla(self, now=None):
        env = self.env
        rows = env["padcare.service.ticket"].sudo().search([])
        out = []
        for t in rows:
            if t.state in ("closed", "cancelled", "pending_customer", "resolved"):
                continue
            out.append(t.with_user(env.uid).action_check_sla(now=now))
        return out


# ---------------------------------------------------------------------------
# WF-09 Field Operations Day
# ---------------------------------------------------------------------------
MISSED_REASONS = [
    ("site_closed", "Site closed"), ("access_denied", "Access denied"),
    ("client_unavailable", "Client unavailable / SPOC absent"), ("asset_not_available", "Asset not available"),
    ("safety_issue", "Safety issue"), ("other", "Other"),
]
SERVICE_MODES = [("bin_to_bin", "Bin-to-Bin"), ("bin_to_liner", "Bin-to-Liner")]
DAY_STATES = [
    ("planning", "Planning"), ("route_published", "Route Published"), ("loaded", "Loaded"),
    ("in_field", "In Field"), ("closing", "Closing"), ("closed", "Closed"),
    ("closed_with_exceptions", "Closed with Exceptions"),
]
DAY_SYSTEM_FIELDS = (
    "name", "state", "route_published_on", "load_ack", "load_ack_by_id", "loaded_on", "departed_on",
    "closed_on", "planned_stops", "completed_stops", "missed_stops", "billable_stops", "exceptions_summary",
)


class PadcareFieldDay(MailThreadMixin, BaseModel):
    _name = "padcare.field.day"
    _description = "Field Operations Day"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]

    name = Char("Field Day Reference", readonly=True)
    day_date = Date("Field Day Date", required=True)
    beat_id = Many2one("padcare.field.beat", string="Beat Plan")
    technician_id = Many2one("padcare.field.technician", string="Technician")
    vehicle_id = Many2one("padcare.field.vehicle", string="Vehicle")
    state = Selection(DAY_STATES, string="Status", default="planning", readonly=True)
    route_published_on = Datetime("Route Published On", readonly=True)

    challan_no = Char("Delivery Challan No.")
    invoice_required = Boolean("Invoice Copy Required (last service)", default=False)
    invoice_copy_attached = Boolean("Invoice Copy Attached", default=False)
    ppe_issued = Boolean("PPE Issued", default=False)
    accessories_checked = Boolean("Accessories Checked Pre-departure", default=False)
    load_ack = Boolean("Load Handover Acknowledged", default=False, readonly=True)
    load_ack_by_id = Many2one("res.users", string="Load Ack By", readonly=True)
    loaded_liner_qty = Float("Loaded Liners", default=0.0)
    loaded_pad_qty = Float("Loaded Pads", default=0.0)
    loaded_accessory_qty = Float("Loaded Accessories", default=0.0)
    loaded_buffer_qty = Float("Loaded Buffer", default=0.0)
    consumed_qty = Float("Consumed Qty", default=0.0)
    returned_qty = Float("Returned Qty", default=0.0)
    loaded_on = Datetime("Loaded On", readonly=True)
    departed_on = Datetime("Departed On", readonly=True)
    closed_on = Datetime("Closed On", readonly=True)
    close_notes = Text("Close Notes")
    exceptions_summary = Text("Exceptions Summary", readonly=True)

    planned_stops = Integer("Planned Stops", default=0, readonly=True)
    completed_stops = Integer("Completed Stops", default=0, readonly=True)
    missed_stops = Integer("Missed Stops", default=0, readonly=True)
    billable_stops = Integer("Billable Stops", default=0, readonly=True)

    def _display_name(self):
        return self.name or ("Field Day #%s" % self.id)

    def _check_write(self, vals):
        if self.env.su or self.env.uid == 1:
            return
        if self.state in ("closed", "closed_with_exceptions") and not _role(self.env, ADM):
            raise UserError("This field day is closed and locked.")
        if "state" in vals and not _role(self.env, ADM):
            raise AccessError("Field day status is managed by the workflow.")
        for f in DAY_SYSTEM_FIELDS:
            if f in vals and not _role(self.env, ADM):
                raise AccessError("Field '%s' is system managed and cannot be edited directly." % f)

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        if not vals.get("day_date"):
            vals["day_date"] = _today().isoformat()
        if not vals.get("name"):
            vals["name"] = next_code(self.env, "padcare.field.day")
        bid = to_int(vals.get("beat_id"))
        if bid:
            beat = self.env["padcare.field.beat"].sudo().browse([bid])
            if beat:
                if not vals.get("technician_id") and beat.technician_id:
                    vals["technician_id"] = beat.technician_id.id
                if not vals.get("vehicle_id") and beat.vehicle_id:
                    vals["vehicle_id"] = beat.vehicle_id.id
                vals["invoice_required"] = bool(vals.get("invoice_required") or False)
        vals["state"] = "planning"
        return vals

    def _check_tech(self):
        env = self.env
        if env.su or _role(env, ADM, SUP, OPS):
            return
        tech = self.technician_id.sudo() if self.technician_id else None
        if not tech or not tech.user_id or tech.user_id.id != env.uid:
            raise AccessError("Only the assigned technician can work this field day.")

    def action_publish_route(self):
        self.ensure_one()
        env = self.env
        _require(env, OPS, SUP, ADM)
        if self.state != "planning":
            raise UserError("Only a field day in Planning can publish its route.")
        if self.beat_id:
            beat = env["padcare.field.beat"].sudo().browse([self.beat_id.id])
            if beat.state not in ("published", "locked"):
                raise UserError("Publish the beat plan before publishing the field day route.")
        stops = env["padcare.field.stop"].sudo().search([("day_id", "=", self.id)])
        if not stops:
            raise ValidationError("Add planned stops before publishing the route.")
        # Resequence by provided sequence and check stop limit.
        if len(stops) > STOP_LIMIT:
            raise UserError("A technician can have at most %s stops per day (PAR-037)." % STOP_LIMIT)
        # Ticket tasks on stops must not already breach TAT.
        for st in stops:
            if st.ticket_id:
                tk = env["padcare.service.ticket"].sudo().browse([st.ticket_id.id])
                if tk and tk.due_on and _parse_dt(tk.due_on) and _parse_dt(tk.due_on) < _now() and tk.state not in ("resolved", "closed"):
                    raise UserError("Ticket %s on this route already breaches its TAT; reassign before publishing." % tk.name)
        self.sudo().write({"state": "route_published", "route_published_on": now_str()})
        self._recount()
        self._log_event("Route published", "Route for %s published with %s stop(s)." % (self.day_date, len(stops)), "good")
        return {"ok": True, "state": "route_published"}

    def action_load_handover(self, challan_no="", ppe_issued=False, accessories_checked=False, load_ack=False,
                             invoice_copy_attached=False, liner_qty=0, pad_qty=0, accessory_qty=0,
                             buffer_qty=0, invoice_exception_reason=""):
        self.ensure_one()
        env = self.env
        _require(env, WHS, SUP, ADM)
        if self.state != "route_published":
            raise UserError("Publish the route before daily load handover.")
        no = clean_str(challan_no)
        if not no:
            raise ValidationError("Delivery challan number is required for the daily load.")
        if not ppe_issued:
            raise ValidationError("Issue PPE before handover (S3).")
        if not accessories_checked:
            raise ValidationError("Verify accessories pre-departure (PAR-039).")
        if not load_ack:
            raise ValidationError("Load acknowledgement is required before departure.")
        inv_req = bool(self.invoice_required)
        if inv_req and not invoice_copy_attached and not clean_str(invoice_exception_reason):
            raise UserError("Invoice copy required on the last-service challan; Supervisor override with reason is required.")
        if inv_req and not invoice_copy_attached and not _role(env, SUP, ADM):
            raise AccessError("Only a Supervisor can override a missing invoice copy.")
        lq, pq = _num(liner_qty, "loaded liners", 0.0), _num(pad_qty, "loaded pads", 0.0)
        aq, bq = _num(accessory_qty, "loaded accessories", 0.0), _num(buffer_qty, "loaded buffer", 0.0)
        vals = {
            "challan_no": no, "ppe_issued": True, "accessories_checked": True, "load_ack": True,
            "load_ack_by_id": env.uid, "invoice_copy_attached": bool(invoice_copy_attached),
            "loaded_liner_qty": lq, "loaded_pad_qty": pq, "loaded_accessory_qty": aq, "loaded_buffer_qty": bq,
            "loaded_on": now_str(), "state": "loaded",
        }
        self.sudo().write(vals)
        self._log_event("Daily load handed over", "Challan %s acknowledged. Loaded = planned requirement + buffer (%s liners, %s pads, %s accessories, %s buffer)." % (
            no, lq, pq, aq, bq), "good")
        if inv_req and not invoice_copy_attached:
            self._log_event("Invoice copy exception", clean_str(invoice_exception_reason), "warn")
        return {"ok": True, "state": "loaded"}

    def action_depart(self):
        self.ensure_one()
        env = self.env
        _require(env, TECH, SUP, ADM)
        self._check_tech()
        if self.state != "loaded":
            raise UserError("Load acknowledgement is required before departure.")
        if not self.load_ack:
            raise UserError("Load acknowledgement is required before departure.")
        self.sudo().write({"state": "in_field", "departed_on": now_str()})
        self._log_event("Departed", "Technician departed for field operations.", "info")
        return {"ok": True, "state": "in_field"}

    def action_start_closing(self):
        self.ensure_one()
        _require(self.env, TECH, SUP, OPS, ADM)
        self._check_tech()
        if self.state != "in_field":
            raise UserError("Only an In Field day can move to Closing.")
        self.sudo().write({"state": "closing"})
        self._log_event("Closing started", "End-of-day reconciliation started.", "info")
        return {"ok": True, "state": "closing"}

    def _recount(self):
        env = self.env
        stops = env["padcare.field.stop"].sudo().search([("day_id", "=", self.id)])
        planned = len(stops)
        completed = len([s for s in stops if s.status == "completed"])
        missed = len([s for s in stops if s.status == "missed"])
        billable = len([s for s in stops if s.status == "completed" and s.billable])
        self.sudo().write({"planned_stops": planned, "completed_stops": completed,
                           "missed_stops": missed, "billable_stops": billable})
        return planned, completed, missed, billable

    def action_close(self, consumed_qty=None, returned_qty=None, notes=""):
        self.ensure_one()
        env = self.env
        _require(env, SUP, OPS, ADM)
        if self.state != "closing":
            raise UserError("Move the field day to Closing before closing it.")
        stops = env["padcare.field.stop"].sudo().search([("day_id", "=", self.id)])
        problems, exceptions = [], []
        for s in stops:
            if s.status == "missed":
                if not s.missed_reason_code:
                    problems.append("Stop %s (%s) is missed without a reason code." % (s.name, s.site_name))
                if not s.reschedule_date:
                    problems.append("Stop %s (%s) is missed without a reschedule date." % (s.name, s.site_name))
                else:
                    exceptions.append("%s - missed (%s), reschedule %s" % (s.site_name, s.missed_reason_code, s.reschedule_date))
            elif s.status == "completed":
                cards = env["padcare.service.card"].sudo().search([("stop_id", "=", s.id)])
                card = cards[0] if cards else None
                if not card or not card.complete:
                    problems.append("Stop %s (%s) has no complete service card; visit stays open and blocks billing." % (s.name, s.site_name))
                elif not card.proof_photo or not (card.client_signature or card.spoc_name):
                    problems.append("Stop %s (%s) proof is missing; visit stays open and blocks billing." % (s.name, s.site_name))
            elif s.status == "in_progress":
                problems.append("Stop %s (%s) is still in progress." % (s.name, s.site_name))
            else:
                problems.append("Stop %s (%s) is still planned and has neither a service card nor a missed record." % (s.name, s.site_name))
        if problems:
            raise ValidationError("Cannot close the field day:\n- " + "\n- ".join(problems))
        loaded = sum(float(getattr(self, f) or 0.0) for f in (
            "loaded_liner_qty", "loaded_pad_qty", "loaded_accessory_qty", "loaded_buffer_qty"))
        consumed = float(self.consumed_qty if consumed_qty in (None, "") else _num(consumed_qty, "consumed quantity", 0.0))
        returned = float(self.returned_qty if returned_qty in (None, "") else _num(returned_qty, "returned quantity", 0.0))
        if loaded > 0 and abs((consumed + returned) - loaded) > 0.001:
            raise ValidationError("Load reconciliation mismatch: loaded %s, consumed + returned = %s." % (loaded, consumed + returned))
        self._recount()
        missed = int(self.missed_stops or 0)
        state = "closed_with_exceptions" if (missed > 0 or exceptions) else "closed"
        if missed:
            exceptions.append("%s missed stop(s) - rescheduled" % missed)
        self.sudo().write({
            "state": state, "consumed_qty": consumed, "returned_qty": returned,
            "closed_on": now_str(), "close_notes": clean_str(notes),
            "exceptions_summary": "\n".join(exceptions),
        })
        self._log_event("Field day closed", "Status: %s. %s" % (state, "; ".join(exceptions) or "All planned stops completed with proof."), "warn" if exceptions else "good")
        return {"ok": True, "state": state, "exceptions": exceptions, "billable_stops": self.billable_stops}


class PadcareServiceCard(MailThreadMixin, BaseModel):
    _name = "padcare.service.card"
    _description = "Digital Service Card"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]

    name = Char("Service Card No.", readonly=True)
    stop_id = Many2one("padcare.field.stop", string="Field Stop", required=True)
    day_id = Many2one("padcare.field.day", string="Field Day")
    customer_id = Many2one("padcare.customer", string="Customer")
    site_name = Char("Client / Site Name")
    site_address = Char("Address")
    visit_date = Date("Visit Date")
    technician_id = Many2one("padcare.field.technician", string="Technician")
    service_mode = Selection(SERVICE_MODES, string="Service Mode (PAR-009)")
    consumables_used = Float("Consumables Used", default=0.0)
    refill_done = Boolean("Refill Done", default=False)
    accessory_replaced = Boolean("Accessory Replaced", default=False)
    accessory_notes = Char("Accessory Details")
    asset_inspected = Boolean("Asset Inspected", default=False)
    asset_condition = Selection([("ok", "OK"), ("damaged", "Damaged")], string="Asset Condition", default="ok")
    damage_ticket_id = Many2one("padcare.service.ticket", string="Damage Ticket")
    proof_photo = Boolean("Proof Photo", default=False)
    client_signature = Char("Client Signature")
    spoc_name = Char("Client SPOC Name")
    readings = Char("Meter / Readings")
    offline_sync = Boolean("Captured Offline", default=False)
    device_failure = Boolean("Device Failure", default=False)
    captured_by_sup = Boolean("Captured by Supervisor", default=False)
    remarks = Text("Remarks")
    complete = Boolean("Card Complete", default=False, readonly=True)
    completed_on = Datetime("Completed On", readonly=True)

    def _display_name(self):
        return self.name or ("Service Card #%s" % self.id)

    def _check_write(self, vals):
        if self.env.su or self.env.uid == 1:
            return
        if self.complete and not _role(self.env, ADM):
            raise UserError("A completed service card cannot be edited.")
        for f in ("name", "complete", "completed_on", "captured_by_sup"):
            if f in vals and not _role(self.env, ADM):
                raise AccessError("Field '%s' is system managed." % f)

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = dict(vals)
        sid = to_int(vals.get("stop_id"))
        if not sid:
            raise ValidationError("Select the field stop / visit for this service card.")
        stop = env["padcare.field.stop"].sudo().browse([sid])
        if not stop:
            raise ValidationError("The selected field stop no longer exists.")
        existing = env["padcare.service.card"].sudo().search([("stop_id", "=", sid)], limit=1)
        if existing:
            raise ValidationError("A service card already exists for stop %s (%s)." % (stop.name, existing.name))
        day = stop.day_id.sudo() if stop.day_id else None
        if day and day.state in ("closed", "closed_with_exceptions"):
            raise UserError("This field day is closed; no new service card can be added.")
        if not vals.get("name"):
            vals["name"] = next_code(env, "padcare.service.card")
        vals["day_id"] = day.id if day else None
        if not vals.get("customer_id") and stop.customer_id:
            vals["customer_id"] = stop.customer_id.id
        if not vals.get("site_name"):
            vals["site_name"] = stop.site_name
        if not vals.get("site_address"):
            vals["site_address"] = stop.site_address
        if not vals.get("visit_date"):
            vals["visit_date"] = (day.day_date if day else _today().isoformat())
        if not vals.get("technician_id") and day and day.technician_id:
            vals["technician_id"] = day.technician_id.id
        if not vals.get("service_mode"):
            vals["service_mode"] = stop.service_mode or "bin_to_bin"
        vals["complete"] = False
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        if vals.get("asset_condition") == "damaged" and not vals.get("damage_ticket_id") and not self.damage_ticket_id:
            pass  # validated on completion; allows saving a draft card first
        return vals

    def _ensure_tech(self):
        env = self.env
        if env.su or _role(env, ADM, SUP, OPS):
            return
        tech = self.technician_id.sudo() if self.technician_id else None
        if not tech or not tech.user_id or tech.user_id.id != env.uid:
            raise AccessError("Only the assigned technician can complete this service card.")

    def action_validate(self):
        self.ensure_one()
        env = self.env
        _require(env, TECH, SUP, OPS, ADM)
        if self.complete:
            raise UserError("This service card is already complete.")
        stop = self.stop_id.sudo() if self.stop_id else None
        if not stop:
            raise ValidationError("Field stop is required.")
        day = stop.day_id.sudo() if stop.day_id else None
        if day and day.state in ("loaded", "in_field"):
            pass
        elif day and day.state in ("planning", "route_published"):
            raise UserError("The field day must be In Field before completing a service card.")
        elif day and day.state in ("closed", "closed_with_exceptions"):
            raise UserError("This field day is already closed.")
        self._ensure_tech()
        missing = []
        if not self.visit_date:
            missing.append("visit date")
        if not self.technician_id:
            missing.append("technician")
        if not self.service_mode:
            missing.append("service mode")
        if self.service_mode and self.service_mode not in dict(SERVICE_MODES):
            missing.append("valid service mode")
        if not self.proof_photo:
            missing.append("proof photo")
        if not (clean_str(self.client_signature) or clean_str(self.spoc_name)):
            missing.append("client signature or named SPOC")
        if not self.asset_inspected:
            missing.append("asset inspection")
        if float(self.consumables_used or 0.0) < 0:
            missing.append("valid consumables used")
        if self.asset_condition == "damaged" and not self.damage_ticket_id:
            missing.append("WF-07 service ticket for the damaged asset")
        if self.device_failure:
            if not clean_str(self.remarks):
                missing.append("note for device-failure capture")
            if not _role(env, SUP, OPS, ADM):
                missing.append("Supervisor capture for device failure")
        if missing:
            raise ValidationError("Service card incomplete: %s." % ", ".join(missing))
        captured_by_sup = bool(self.captured_by_sup or (self.device_failure and _role(env, SUP, OPS, ADM)))
        now = now_str()
        self.sudo().write({"complete": True, "completed_on": now,
                           "captured_by_sup": captured_by_sup if self.device_failure else self.captured_by_sup})
        stop_vals = {"status": "completed", "arrival_at": stop.arrival_at or now, "departure_at": now,
                     "service_card_id": self.id, "billable": True, "service_mode": self.service_mode,
                     "consumables_used": self.consumables_used, "asset_condition": self.asset_condition,
                     "offline_sync": bool(self.offline_sync)}
        stop.sudo().write(stop_vals)
        if day:
            day._recount()
        # SO -> In Service on first completed service.
        customer_id = self.customer_id.id if self.customer_id else (stop.customer_id.id if stop.customer_id else None)
        if customer_id:
            so = env["padcare.sale.order"].sudo().search(
                [("customer_id", "=", customer_id), ("state", "in", ["onboarded", "installed"])], order="id desc", limit=1)
            if so:
                so.sudo().write({"state": "in_service"})
                so._log_event("In Service", "First completed service visit %s (service card %s)." % (stop.name, self.name), "good")
        self._log_event("Service card completed", "Visit %s signed off (%s)." % (stop.name, clean_str(self.client_signature) or clean_str(self.spoc_name)), "good")
        return {"ok": True, "complete": True, "stop_status": "completed"}


class PadcareFieldStop(MailThreadMixin, BaseModel):
    _name = "padcare.field.stop"
    _description = "Field Stop"
    _rec_name = "site_name"
    _order = "day_id, sequence, id"
    _inherit = ["mail.thread"]

    name = Char("Stop Reference", readonly=True)
    day_id = Many2one("padcare.field.day", string="Field Day", required=True)
    beat_line_id = Many2one("padcare.field.beat.line", string="Beat Stop")
    customer_id = Many2one("padcare.customer", string="Customer")
    site_name = Char("Site Name", required=True)
    site_address = Char("Site Address")
    sequence = Integer("Sequence", default=1)
    eta = Char("ETA", default="09:00")
    planned_duration_min = Integer("Planned Duration (min)", default=30)
    ticket_id = Many2one("padcare.service.ticket", string="Ticket Task")
    status = Selection([("planned", "Planned"), ("in_progress", "In Progress"), ("completed", "Completed"),
                        ("missed", "Missed")], string="Status", default="planned", readonly=True)
    arrival_at = Datetime("Arrival", readonly=True)
    departure_at = Datetime("Departure", readonly=True)
    service_mode = Selection(SERVICE_MODES, string="Service Mode")
    consumables_used = Float("Consumables Used", default=0.0)
    asset_condition = Selection([("ok", "OK"), ("damaged", "Damaged")], string="Asset Condition", default="ok")
    missed_reason_code = Selection(sel([k for k, _ in MISSED_REASONS]), string="Missed-site Reason")
    missed_notes = Text("Missed Notes")
    reschedule_date = Date("Reschedule Date")
    service_card_id = Many2one("padcare.service.card", string="Service Card")
    billable = Boolean("Billable", default=False, readonly=True)
    geo_lat = Float("Geo Lat", default=0.0)
    geo_lng = Float("Geo Lng", default=0.0)
    geo_distance_m = Float("Geo Distance (m)", default=0.0)
    offline_sync = Boolean("Captured Offline", default=False)
    notes = Text("Notes")

    def _display_name(self):
        return ("%s - %s" % (self.name, self.site_name)) if self.name else (self.site_name or "Stop")

    def _check_write(self, vals):
        if self.env.su or self.env.uid == 1:
            return
        day = self.day_id.sudo() if self.day_id else None
        if day and day.state in ("closed", "closed_with_exceptions") and not _role(self.env, ADM):
            raise UserError("The parent field day is closed.")
        for f in ("name", "status", "arrival_at", "departure_at", "billable", "service_card_id"):
            if f in vals and not _role(self.env, ADM):
                raise AccessError("Field '%s' is system managed." % f)

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = dict(vals)
        did = to_int(vals.get("day_id"))
        if not did:
            raise ValidationError("Select the field day for this stop.")
        day = env["padcare.field.day"].sudo().browse([did])
        if not day:
            raise ValidationError("The selected field day does not exist.")
        if day.state not in ("planning",):
            raise UserError("Stops can only be added while the field day is in Planning.")
        if not clean_str(vals.get("site_name")):
            raise ValidationError("Site name is required on every stop.")
        if not vals.get("name"):
            vals["name"] = next_code(env, "padcare.field.stop")
        if not vals.get("sequence"):
            existing = env["padcare.field.stop"].sudo().search([("day_id", "=", did)])
            vals["sequence"] = len(existing) + 1
        vals["status"] = "planned"
        vals["billable"] = False
        return vals

    def _ensure_tech(self):
        env = self.env
        if env.su or _role(env, ADM, SUP, OPS):
            return
        day = self.day_id.sudo() if self.day_id else None
        tech = day.technician_id.sudo() if (day and day.technician_id) else None
        if not tech or not tech.user_id or tech.user_id.id != env.uid:
            raise AccessError("Only the assigned technician can update this stop.")

    def action_start(self):
        self.ensure_one()
        env = self.env
        _require(env, TECH, SUP, OPS, ADM)
        self._ensure_tech()
        day = self.day_id.sudo() if self.day_id else None
        if not day or day.state not in ("in_field",):
            raise UserError("Depart the field day (In Field) before starting a stop.")
        if self.status != "planned":
            raise UserError("Only a planned stop can be started.")
        self.sudo().write({"status": "in_progress", "arrival_at": now_str()})
        self._log_event("Stop started", "Arrived at %s." % self.site_name, "info")
        return {"ok": True, "status": "in_progress"}

    def action_mark_missed(self, reason_code="", notes="", reschedule_date=""):
        self.ensure_one()
        env = self.env
        _require(env, TECH, SUP, OPS, ADM)
        self._ensure_tech()
        day = self.day_id.sudo() if self.day_id else None
        if not day or day.state not in ("in_field", "closing"):
            raise UserError("Missed stops can only be recorded while the day is In Field or Closing.")
        if self.status not in ("planned", "in_progress"):
            raise UserError("Only a planned or in-progress stop can be marked missed.")
        code = clean_str(reason_code)
        if code not in dict(MISSED_REASONS):
            raise ValidationError("Select a controlled missed-site reason code (PAR-905).")
        rdate = _iso_date(reschedule_date)
        if not rdate:
            raise ValidationError("A reschedule date is required for a missed stop (PAR-905).")
        self.sudo().write({"status": "missed", "missed_reason_code": code, "missed_notes": clean_str(notes),
                           "reschedule_date": rdate, "billable": False})
        if self.service_card_id:
            card = env["padcare.service.card"].sudo().browse([self.service_card_id.id])
            if card and not card.complete:
                card.sudo().write({"remarks": ((card.remarks or "") + "\nVisit marked missed: %s" % code).strip()})
        day._recount()
        self._log_event("Site missed", "Reason %s. Reschedule %s. %s" % (code, rdate, clean_str(notes)), "warn")
        return {"ok": True, "status": "missed", "reschedule_date": rdate}

    def action_reopen(self):
        self.ensure_one()
        env = self.env
        _require(env, SUP, OPS, ADM)
        day = self.day_id.sudo() if self.day_id else None
        if day and day.state in ("closed", "closed_with_exceptions"):
            raise UserError("A closed field day cannot be re-opened.")
        if self.status != "missed":
            raise UserError("Only a missed stop can be re-opened.")
        self.sudo().write({"status": "planned", "missed_reason_code": None, "missed_notes": "",
                           "reschedule_date": None})
        if day:
            day._recount()
        self._log_event("Missed stop re-opened", "Stop returned to Planned.", "info")
        return {"ok": True, "status": "planned"}


def _bag_tag(site_name, collection_date, sequence, weight_kg):
    slug = "".join(ch for ch in clean_str(site_name).upper() if ch.isalnum())[:12] or "SITE"
    date = clean_str(collection_date)[:10].replace("-", "") or _today().strftime("%Y%m%d")
    w = ("%g" % float(weight_kg or 0.0)).replace(".", "P")
    return "WB-%s-%s-%s-%sKG" % (slug, date, int(sequence or 1), w)


class PadcareWasteBag(MailThreadMixin, BaseModel):
    _name = "padcare.waste.bag"
    _description = "Waste Bag"
    _rec_name = "tag"
    _order = "id desc"
    _inherit = ["mail.thread"]

    tag = Char("Bag Tag", readonly=True)
    day_id = Many2one("padcare.field.day", string="Field Day")
    stop_id = Many2one("padcare.field.stop", string="Field Stop")
    customer_id = Many2one("padcare.customer", string="Customer")
    site_name = Char("Site Name")
    collection_date = Date("Collection Date")
    sequence = Integer("Bag Sequence", default=1)
    weight_kg = Float("Weight (kg)", default=0.0)
    weighed = Boolean("Weighed", default=False, readonly=True)
    weighed_at_warehouse = Boolean("Weighed at Pashan Warehouse", default=False, readonly=True)
    weighed_on = Datetime("Weighed On", readonly=True)
    estimated = Boolean("Estimated Weight", default=False)
    reweigh_required = Boolean("Re-weigh Required", default=False, readonly=True)
    overweight = Boolean("Overweight (> PAR-041)", default=False, readonly=True)
    secondary_transport = Boolean("Secondary Transport", default=False, readonly=True)
    mixed_rejected = Boolean("Mixed Bag Rejected", default=False, readonly=True)
    rejected_reason = Text("Rejection Reason", readonly=True)
    notes = Text("Notes")

    def _display_name(self):
        return self.tag or ("Waste Bag #%s" % self.id)

    def _check_write(self, vals):
        if self.env.su or self.env.uid == 1:
            return
        if self.weighed_at_warehouse and not _role(self.env, WHS, ADM):
            raise UserError("A weighed bag can only be corrected by the warehouse team.")
        for f in ("tag", "weighed", "weighed_at_warehouse", "weighed_on", "reweigh_required",
                  "overweight", "secondary_transport", "mixed_rejected", "rejected_reason"):
            if f in vals and not _role(self.env, ADM):
                raise AccessError("Field '%s' is system managed." % f)

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = dict(vals)
        sid = to_int(vals.get("stop_id"))
        if sid:
            stop = env["padcare.field.stop"].sudo().browse([sid])
            if stop:
                if not vals.get("day_id") and stop.day_id:
                    vals["day_id"] = stop.day_id.id
                if not vals.get("customer_id") and stop.customer_id:
                    vals["customer_id"] = stop.customer_id.id
                if not vals.get("site_name"):
                    vals["site_name"] = stop.site_name
        did = to_int(vals.get("day_id"))
        if not clean_str(vals.get("site_name")) and did:
            day = env["padcare.field.day"].sudo().browse([did])
            if day and day.technician_id:
                pass
        if not clean_str(vals.get("site_name")):
            raise ValidationError("Site name is required on a waste bag.")
        vals["weight_kg"] = _num(vals.get("weight_kg") if vals.get("weight_kg") not in (None, "") else 0.0, "bag weight", 0.0)
        if not vals.get("collection_date"):
            day = env["padcare.field.day"].sudo().browse([did]) if did else None
            vals["collection_date"] = (day.day_date if day else _today().isoformat())
        if not vals.get("sequence"):
            base_dom = [("sequence", ">", 0)]
            if sid:
                base_dom.append(("stop_id", "=", sid))
            elif did:
                base_dom.append(("day_id", "=", did))
            else:
                base_dom.append(("site_name", "=", clean_str(vals.get("site_name"))))
            vals["sequence"] = len(env["padcare.waste.bag"].sudo().search(base_dom)) + 1
        w = vals["weight_kg"]
        vals["tag"] = _bag_tag(vals["site_name"], vals["collection_date"], vals["sequence"], w)
        vals["overweight"] = w > OVERWEIGHT_KG
        vals["secondary_transport"] = w > OVERWEIGHT_KG
        vals["estimated"] = bool(vals.get("estimated"))
        vals["reweigh_required"] = bool(vals.get("estimated"))
        vals["weighed"] = False
        vals["weighed_at_warehouse"] = False
        vals["mixed_rejected"] = False
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        if "tag" in vals and not (self.env.su or self.env.uid == 1):
            vals.pop("tag", None)
        return vals

    def action_weigh(self, weight_kg=None, mixed=False, mixed_reason="", estimated=None):
        self.ensure_one()
        env = self.env
        _require(env, WHS, SUP, ADM)
        if mixed:
            raise ValidationError("Mixed waste bags are rejected at intake; separate waste by site before weighing.")
        w = self.weight_kg if weight_kg in (None, "") else _num(weight_kg, "bag weight", 0.0)
        est = bool(self.estimated if estimated is None else estimated)
        if w <= 0:
            raise ValidationError("Enter the weighed bag weight (kg).")
        over = w > OVERWEIGHT_KG
        tag = _bag_tag(self.site_name, self.collection_date, self.sequence, w)
        self.sudo().write({
            "weight_kg": w, "weighed": True, "weighed_at_warehouse": True, "weighed_on": now_str(),
            "estimated": est, "reweigh_required": False, "overweight": over, "secondary_transport": over, "tag": tag,
        })
        self._log_event("Bag weighed", "Tag %s, %s kg%s%s." % (
            tag, w, " (estimated, re-weighed at intake)" if est else "",
            " OVERWEIGHT - secondary transport required (PAR-041)." if over else ""), "warn" if over else "good")
        return {"ok": True, "tag": tag, "weight_kg": w, "overweight": over, "secondary_transport": over}

    def action_reject_mixed(self, reason=""):
        self.ensure_one()
        _require(self.env, WHS, SUP, ADM)
        why = clean_str(reason)
        if not why:
            raise ValidationError("Record why the bag is mixed / rejected.")
        self.sudo().write({"mixed_rejected": True, "rejected_reason": why, "weighed": False,
                           "weighed_at_warehouse": False, "reweigh_required": False})
        self._log_event("Mixed bag rejected", why, "warn")
        return {"ok": True, "mixed_rejected": True}

    @api_model
    def site_total(self, customer_id=None, site_name="", collection_date=""):
        """Site total = sum of valid weighed bag weights for site/date."""
        env = self.env
        dom = [("mixed_rejected", "=", False)]
        if customer_id:
            dom.append(("customer_id", "=", to_int(customer_id)))
        if clean_str(site_name):
            dom.append(("site_name", "=", clean_str(site_name)))
        if collection_date:
            dom.append(("collection_date", "=", _iso_date(collection_date)))
        rows = env["padcare.waste.bag"].sudo().search(dom)
        return round(sum(float(r.weight_kg or 0.0) for r in rows), 3)


class PadcareTripLog(MailThreadMixin, BaseModel):
    _name = "padcare.trip.log"
    _description = "Trip / Fleet Log"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]

    name = Char("Trip Log Reference", readonly=True)
    day_id = Many2one("padcare.field.day", string="Field Day", required=True)
    stop_id = Many2one("padcare.field.stop", string="Route Stop", required=True)
    technician_id = Many2one("padcare.field.technician", string="Technician")
    mode = Selection([("own_vehicle", "Own vehicle"), ("ola", "Ola"), ("uber", "Uber"), ("rapido", "Rapido")],
                     string="Travel Mode", required=True)
    start_at = Datetime("Trip Start", required=True)
    end_at = Datetime("Trip End")
    distance_km = Float("Distance (km)", default=0.0)
    fare = Float("Fare (Rs)", default=0.0)
    fuel_cost = Float("Fuel Cost (Rs)", default=0.0)
    purpose = Char("Purpose", required=True)
    gate_pass_used = Boolean("Gate Pass Used", default=False)
    maintenance_event = Char("Maintenance Event")
    maintenance_cost = Float("Maintenance Cost (Rs)", default=0.0)
    petty_cash = Float("Petty Cash (Rs)", default=0.0)
    receipt_attached = Boolean("Receipt Attached", default=True)
    receipt_flagged = Boolean("Receipt Missing - Flagged", default=False, readonly=True)
    breakdown = Boolean("Breakdown / Emergency", default=False)
    alternate_mode = Char("Alternate Mode Used")
    resequenced = Boolean("Route Re-sequenced", default=False)
    notes = Text("Notes")

    def _display_name(self):
        return self.name or ("Trip Log #%s" % self.id)

    def _check_write(self, vals):
        if self.env.su or self.env.uid == 1:
            return
        for f in ("name", "receipt_flagged", "technician_id"):
            if f in vals and not _role(self.env, ADM):
                raise AccessError("Field '%s' is system managed." % f)

    def _ensure_tech(self):
        env = self.env
        if env.su or _role(env, ADM, SUP, OPS):
            return
        tech = self.technician_id.sudo() if self.technician_id else None
        if not tech or not tech.user_id or tech.user_id.id != env.uid:
            raise AccessError("Only the assigned technician can log this trip.")

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = dict(vals)
        did, sid = to_int(vals.get("day_id")), to_int(vals.get("stop_id"))
        if not did or not sid:
            raise ValidationError("A trip log needs a field day and a route stop (no trip without a route stop).")
        day = env["padcare.field.day"].sudo().browse([did])
        stop = env["padcare.field.stop"].sudo().browse([sid])
        if not day or not day.exists():
            raise ValidationError("The selected field day does not exist.")
        if not stop or not stop.exists() or not stop.day_id or stop.day_id.id != did:
            raise ValidationError("The route stop must belong to the selected field day.")
        if day.state not in ("loaded", "in_field"):
            raise UserError("Trips can only be logged after departure (In Field).")
        mode = clean_str(vals.get("mode"))
        if mode not in ("own_vehicle", "ola", "uber", "rapido"):
            raise ValidationError("Select a valid travel mode.")
        vals["mode"] = mode
        start = _parse_dt(vals.get("start_at"))
        if not start:
            raise ValidationError("Trip start time is required (PAR-912).")
        vals["start_at"] = _fmt_dt(start)
        if vals.get("end_at"):
            end = _parse_dt(vals.get("end_at"))
            if not end:
                raise ValidationError("Enter a valid trip end time.")
            if end < start:
                raise ValidationError("Trip end cannot be before trip start.")
            vals["end_at"] = _fmt_dt(end)
        if not clean_str(vals.get("purpose")):
            raise ValidationError("Trip purpose is required (PAR-912).")
        dist = _num(vals.get("distance_km") if vals.get("distance_km") not in (None, "") else 0.0, "distance", 0.0)
        if dist <= 0:
            raise ValidationError("Distance (km) is required for a trip log (PAR-912).")
        vals["distance_km"] = dist
        fare = _num(vals.get("fare") if vals.get("fare") not in (None, "") else 0.0, "fare", 0.0)
        fuel = _num(vals.get("fuel_cost") if vals.get("fuel_cost") not in (None, "") else 0.0, "fuel cost", 0.0)
        if mode == "own_vehicle" and fuel <= 0:
            raise ValidationError("Own-vehicle trips require the fuel cost (PAR-912).")
        if mode != "own_vehicle" and fare <= 0:
            raise ValidationError("Cab / Rapido trips require the fare amount (PAR-912).")
        vals["fare"], vals["fuel_cost"] = fare, fuel
        if vals.get("breakdown"):
            if not clean_str(vals.get("alternate_mode")):
                raise ValidationError("Breakdown requires the alternate mode used.")
            if not vals.get("resequenced"):
                raise ValidationError("Breakdown requires the route to be re-sequenced.")
        vals["technician_id"] = (day.technician_id.id if day.technician_id else None)
        if not vals.get("name"):
            vals["name"] = next_code(env, "padcare.trip.log")
        vals["receipt_flagged"] = not bool(vals.get("receipt_attached", True))
        return vals

    def action_end(self, end_at="", distance_km=None, fare=None, fuel_cost=None, receipt_attached=True, notes=""):
        self.ensure_one()
        env = self.env
        _require(env, TECH, SUP, OPS, ADM)
        self._ensure_tech()
        if self.end_at:
            raise UserError("This trip is already closed.")
        end = _parse_dt(end_at)
        start = _parse_dt(self.start_at)
        if not end:
            raise ValidationError("Trip end time is required.")
        if start and end < start:
            raise ValidationError("Trip end cannot be before trip start.")
        vals = {"end_at": _fmt_dt(end), "receipt_attached": bool(receipt_attached),
                "receipt_flagged": not bool(receipt_attached)}
        if distance_km not in (None, ""):
            vals["distance_km"] = _num(distance_km, "distance", 0.0)
        if fare not in (None, ""):
            vals["fare"] = _num(fare, "fare", 0.0)
        if fuel_cost not in (None, ""):
            vals["fuel_cost"] = _num(fuel_cost, "fuel cost", 0.0)
        if clean_str(notes):
            vals["notes"] = clean_str(notes)
        self.sudo().write(vals)
        self._log_event("Trip ended", "Trip closed at %s, %s km.%s" % (
            _fmt_dt(end), vals.get("distance_km", self.distance_km),
            " Receipt missing - flagged for review." if vals["receipt_flagged"] else ""), "warn" if vals["receipt_flagged"] else "info")
        return {"ok": True, "receipt_flagged": vals["receipt_flagged"]}

    def action_flag_no_receipt(self, note=""):
        self.ensure_one()
        _require(self.env, TECH, SUP, OPS, WHS, ADM)
        self.sudo().write({"receipt_attached": False, "receipt_flagged": True})
        self._log_event("Receipt missing", clean_str(note) or "No receipt attached; flagged for finance review.", "warn")
        return {"ok": True, "receipt_flagged": True}
