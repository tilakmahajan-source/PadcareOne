"""Customer Master (padcare.customer)."""
from .. import orm
from ..errors import AccessError, MissingError, UserError, ValidationError
from ..orm import (
    BaseModel, Boolean, Char, Many2one, Selection, Text, VirtualField, api_model, user_has_group,
)
from .base import attachment_rows, create_attachment
from .mail import MailThreadMixin
from .padcare_common import (
    ACQUISITION_TYPES, CUSTOMER_TYPES, GST_TREATMENTS, STATES, clean_str, email_ok, gstin_ok,
    next_code, phone_ok, pin_ok, sel, to_int,
)

CUSTOMER_TRACK = [
    "name", "legal_name", "logo_id", "ifm_id", "industry", "customer_type", "contact_name",
    "contact_designation", "email", "phone", "acquisition_type", "acquisition_ref", "acquisition_notes",
    "address_mode", "address_id", "street", "street2", "city", "state", "zip", "address_validated",
    "gst_billing", "gst_same_as_billing", "gst_shipping", "gst_treatment", "poc_name", "poc_designation",
    "poc_email", "poc_phone", "site_name", "site_address", "site_city", "site_state", "site_pincode",
    "site_poc_name", "site_poc_phone", "status",
]
CUSTOMER_SYSTEM_FIELDS = ("code", "status", "zoho_synced")
WIZARD_FIELDS = [
    "name", "legal_name", "logo_id", "ifm_id", "industry", "customer_type", "contact_name",
    "contact_designation", "email", "phone", "acquisition_type", "acquisition_ref", "acquisition_notes",
    "address_mode", "address_id", "street", "street2", "city", "state", "zip", "address_validated",
    "gst_billing", "gst_same_as_billing", "gst_shipping", "gst_treatment", "poc_name", "poc_designation",
    "poc_email", "poc_phone", "site_name", "site_address", "site_city", "site_state", "site_pincode",
    "site_poc_name", "site_poc_phone",
]
WIZARD_STEPS = ["Customer details", "Acquisition details", "Address registry", "GST details",
                "Client POC", "Site details", "Documents & create"]
STR_FIELDS = [
    "name", "legal_name", "industry", "contact_name", "contact_designation", "email", "phone",
    "acquisition_ref", "acquisition_notes", "street", "street2", "city", "zip", "gst_billing",
    "gst_shipping", "poc_name", "poc_designation", "poc_email", "poc_phone", "site_name",
    "site_address", "site_city", "site_pincode", "site_poc_name", "site_poc_phone",
]


def _doc_rows(self):
    return attachment_rows(self.env, "padcare.customer", self.id, "customer_doc") if self.id else []


class PadcareCustomer(MailThreadMixin, BaseModel):
    _name = "padcare.customer"
    _description = "Customer"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["code"]
    _track = CUSTOMER_TRACK

    code = Char("Customer ID")
    name = Char("Customer / Company Name", required=True)
    legal_name = Char("Legal Entity Name")
    logo_id = Many2one("padcare.logo", string="Logo / Brand")
    ifm_id = Many2one("padcare.ifm", string="Client IFM")
    industry = Char("Industry")
    customer_type = Selection(sel(CUSTOMER_TYPES), string="Customer Type")
    contact_name = Char("Primary Contact Name")
    contact_designation = Char("Contact Designation")
    email = Char("Contact Email")
    phone = Char("Contact Phone")
    acquisition_type = Selection(sel(ACQUISITION_TYPES), string="Acquisition Type")
    acquisition_ref = Char("Existing Customer Reference")
    acquisition_notes = Text("Acquisition Notes")
    address_mode = Selection([("new", "New address — validate & add"), ("existing", "Existing address — select from registry")],
                             string="Address Path", default="new")
    address_id = Many2one("padcare.address", string="Address Registry")
    street = Char("Address Line 1")
    street2 = Char("Address Line 2")
    city = Char("City")
    state = Selection(sel(STATES), string="State", default="Maharashtra")
    zip = Char("PIN Code")
    address_validated = Boolean("Address Validated", default=False)
    gst_billing = Char("Billing GSTIN")
    gst_same_as_billing = Boolean("Shipping GSTIN same as billing", default=True)
    gst_shipping = Char("Shipping GSTIN")
    gst_treatment = Selection(sel(GST_TREATMENTS), string="GST Treatment", default="Registered – Regular")
    poc_name = Char("Client POC Name")
    poc_designation = Char("POC Designation")
    poc_email = Char("POC Email")
    poc_phone = Char("POC Phone")
    site_name = Char("Site Name")
    site_address = Char("Site Address")
    site_city = Char("Site City")
    site_state = Selection(sel(STATES), string="Site State", default="Maharashtra")
    site_pincode = Char("Site PIN Code")
    site_poc_name = Char("Site POC Name")
    site_poc_phone = Char("Site POC Phone")
    zoho_synced = Boolean("Synced to Zoho", default=False, readonly=True)
    status = Selection([("new", "New"), ("in_progress", "In Progress"), ("onboarded", "Onboarded")],
                       string="Status", default="new", readonly=True)
    active = Boolean("Active", default=True)
    customer_doc_ids = VirtualField("Documents", "json", _doc_rows)

    # ---- normalisation / validation -----------------------------------------
    def _normalize(self, vals):
        for k in STR_FIELDS:
            if k in vals and vals[k] is not None and vals[k] is not False:
                vals[k] = str(vals[k]).strip()
        if isinstance(vals.get("gst_billing"), str):
            vals["gst_billing"] = vals["gst_billing"].upper()
        if isinstance(vals.get("gst_shipping"), str):
            vals["gst_shipping"] = vals["gst_shipping"].upper()
        if isinstance(vals.get("email"), str):
            vals["email"] = vals["email"].lower()
        if isinstance(vals.get("poc_email"), str):
            vals["poc_email"] = vals["poc_email"].lower()
        return vals

    def _validate_formats(self, vals):
        env = self.env
        errs = []
        em = clean_str(vals.get("email"))
        if "email" in vals and em and not email_ok(em):
            errs.append("Enter a valid contact email.")
        ph = clean_str(vals.get("phone"))
        if "phone" in vals and ph and not phone_ok(ph):
            errs.append("Enter a valid 10-digit phone number.")
        gb = clean_str(vals.get("gst_billing")).upper()
        if "gst_billing" in vals and gb and not gstin_ok(gb):
            errs.append("Billing GSTIN must be a valid 15-character GSTIN (e.g. 27AABCN1234F1Z5).")
        gs = clean_str(vals.get("gst_shipping")).upper()
        if "gst_shipping" in vals and gs and not gstin_ok(gs):
            errs.append("Shipping GSTIN must be a valid 15-character GSTIN.")
        zp = clean_str(vals.get("zip"))
        if "zip" in vals and zp and not pin_ok(zp):
            errs.append("Enter a valid 6-digit PIN code.")
        sp = clean_str(vals.get("site_pincode"))
        if "site_pincode" in vals and sp and not pin_ok(sp):
            errs.append("Enter a valid 6-digit site PIN code.")
        pe = clean_str(vals.get("poc_email"))
        if "poc_email" in vals and pe and not email_ok(pe):
            errs.append("Enter a valid POC email.")
        for fname, label, table in (("logo_id", "Logo", "padcare_logo"), ("ifm_id", "Client IFM", "padcare_ifm")):
            if fname in vals and vals.get(fname) not in (None, False, ""):
                rid = to_int(vals.get(fname))
                if not rid or not env.cr.execute("SELECT 1 FROM %s WHERE id=?" % table, (rid,)).fetchone():
                    errs.append("The selected %s no longer exists." % label)
        if "customer_type" in vals and clean_str(vals.get("customer_type")) and vals["customer_type"] not in CUSTOMER_TYPES:
            errs.append("Select a valid customer type.")
        if errs:
            raise ValidationError("\n".join(errs))

    def _check_write(self, vals):
        env = self.env
        if env.su or env.uid == 1:
            return
        for f in CUSTOMER_SYSTEM_FIELDS:
            if f in vals:
                raise AccessError("Field '%s' is system-managed and cannot be edited directly." % f)

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = self._normalize(dict(vals))
        self._validate_formats(vals)
        if env.su or env.uid == 1:
            if not vals.get("code"):
                vals["code"] = next_code(env, "padcare.customer")
        else:
            if vals.get("status") not in (None, False, "", "new"):
                raise AccessError("Customer status is managed by the onboarding workflow.")
            if vals.get("zoho_synced"):
                raise AccessError("Zoho sync is managed by the onboarding workflow.")
            vals["status"] = "new"
            vals["zoho_synced"] = False
            vals["code"] = next_code(env, "padcare.customer")
        if vals.get("gst_same_as_billing", True):
            vals["gst_shipping"] = vals.get("gst_billing") or ""
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        vals = self._normalize(vals)
        self._validate_formats(vals)
        if vals.get("gst_same_as_billing") is True:
            billing = vals.get("gst_billing", self.gst_billing)
            vals["gst_billing"] = billing or ""
            vals["gst_shipping"] = billing or ""
        elif "gst_billing" in vals and self.gst_same_as_billing and "gst_same_as_billing" not in vals:
            vals["gst_shipping"] = vals.get("gst_billing") or ""
        if "acquisition_type" in vals and vals["acquisition_type"] not in (False, "", None) and vals["acquisition_type"] not in ACQUISITION_TYPES:
            raise ValidationError("Select a valid acquisition type.")
        return vals

    def _after_create(self, vals):
        detail = "%s (%s) created in PadCareOne%s." % (
            self.name, self.code, " and synced to Zoho" if self.zoho_synced else "")
        self._log_event("Customer created", detail, "good")

    # ---- 7-step customer wizard (server-side validation) --------------------
    def _exists(self, table, rid):
        return bool(rid and self.env.cr.execute("SELECT 1 FROM %s WHERE id=?" % table, (rid,)).fetchone())

    def _wizard_errors(self, vals, step, docs):
        errs = []
        if step == 0:
            for fname, msg in (
                ("name", "Customer / company name is required."),
                ("legal_name", "Legal entity name is required."),
                ("industry", "Industry is required."),
                ("customer_type", "Customer type is required."),
                ("contact_name", "Primary contact name is required."),
            ):
                if not clean_str(vals.get(fname)):
                    errs.append(msg)
            if vals.get("customer_type") and vals["customer_type"] not in CUSTOMER_TYPES:
                errs.append("Select a valid customer type.")
            if not email_ok(vals.get("email")):
                errs.append("Enter a valid contact email.")
            if not phone_ok(vals.get("phone")):
                errs.append("Enter a valid 10-digit phone number.")
            lid = to_int(vals.get("logo_id"))
            if not lid:
                errs.append("Select the Logo (brand) for this customer.")
            elif not self._exists("padcare_logo", lid):
                errs.append("The selected Logo no longer exists.")
            iid = to_int(vals.get("ifm_id"))
            if not iid:
                errs.append("Select the Client IFM for this customer.")
            elif not self._exists("padcare_ifm", iid):
                errs.append("The selected Client IFM no longer exists.")
        elif step == 1:
            acq = vals.get("acquisition_type")
            if not acq or acq not in ACQUISITION_TYPES:
                errs.append("Select an Acquisition Type.")
            if acq and "Existing –" in acq and not clean_str(vals.get("acquisition_ref")):
                errs.append('Enter the existing customer reference for the "Existing" acquisition type.')
        elif step == 2:
            mode = vals.get("address_mode") or "new"
            if mode == "existing":
                aid = to_int(vals.get("address_id"))
                if not aid:
                    errs.append("Select an existing address from the Address Registry.")
                elif not self._exists("padcare_address", aid):
                    errs.append("The selected address no longer exists in the Address Registry.")
            else:
                if not clean_str(vals.get("street")):
                    errs.append("Address line 1 is required.")
                if not clean_str(vals.get("city")):
                    errs.append("City is required.")
                if vals.get("state") not in STATES:
                    errs.append("State is required.")
                if not pin_ok(vals.get("zip")):
                    errs.append("Enter a valid 6-digit PIN code.")
                if not vals.get("address_validated"):
                    errs.append('Click "Validate address" to run the address check before continuing.')
        elif step == 3:
            if not gstin_ok(vals.get("gst_billing")):
                errs.append("Billing GSTIN must be a valid 15-character GSTIN (e.g. 27AABCN1234F1Z5).")
            if vals.get("gst_treatment") not in GST_TREATMENTS:
                errs.append("Select a GST treatment.")
            if not vals.get("gst_same_as_billing", True) and not gstin_ok(vals.get("gst_shipping")):
                errs.append("Shipping GSTIN must also be a valid 15-character GSTIN when different from billing.")
        elif step == 4:
            if not clean_str(vals.get("poc_name")):
                errs.append("Client POC name is required.")
            if not clean_str(vals.get("poc_designation")):
                errs.append("POC designation is required.")
            if not email_ok(vals.get("poc_email")):
                errs.append("Enter a valid POC email.")
            if not clean_str(vals.get("poc_phone")):
                errs.append("POC phone is required.")
        elif step == 5:
            if not clean_str(vals.get("site_name")):
                errs.append("Site name is required.")
            if not clean_str(vals.get("site_address")):
                errs.append("Site address is required.")
            if not clean_str(vals.get("site_city")):
                errs.append("Site city is required.")
            if vals.get("site_state") not in STATES:
                errs.append("Site state is required.")
            if not pin_ok(vals.get("site_pincode")):
                errs.append("Enter a valid 6-digit site PIN code.")
            if not clean_str(vals.get("site_poc_name")):
                errs.append("Client site POC name is required.")
            if not clean_str(vals.get("site_poc_phone")):
                errs.append("Client site POC phone is required.")
        elif step == 6:
            if not docs:
                errs.append("Upload at least one customer document (e.g. PAN / GST certificate) before creating the customer.")
        else:
            errs.append("Unknown wizard step.")
        return errs

    @api_model
    def validate_wizard_step(self, values, step, documents=None):
        vals = self._normalize(dict(values or {}))
        docs = list(documents) if documents is not None else list(vals.get("documents") or [])
        errs = self._wizard_errors(vals, int(step), docs)
        if errs:
            raise ValidationError("\n".join(errs))
        return True

    @api_model
    def create_from_wizard(self, values, documents=None):
        env = self.env
        vals = self._normalize(dict(values or {}))
        docs = list(documents) if documents is not None else list(vals.get("documents") or [])
        for step in range(7):
            errs = self._wizard_errors(vals, step, docs)
            if errs:
                raise ValidationError("Step %d · %s\n%s" % (step + 1, WIZARD_STEPS[step], "\n".join(errs)))
        orm.check_access(env, "padcare.customer", "create")
        # -- address registry handling
        if vals.get("address_mode") == "existing":
            aid = to_int(vals.get("address_id"))
            addr = env["padcare.address"].browse([aid]).read(
                ["id", "code", "label", "line1", "line2", "city", "state", "pincode"])[0]
            addr_vals = {
                "address_id": addr["id"], "street": addr["line1"], "street2": addr["line2"] or "",
                "city": addr["city"], "state": addr["state"], "zip": addr["pincode"], "address_validated": True,
            }
        else:
            city = clean_str(vals.get("city"))
            new_addr = env["padcare.address"].create({
                "label": "%s — Billing, %s" % (clean_str(vals.get("name")), city),
                "line1": clean_str(vals.get("street")), "line2": clean_str(vals.get("street2")),
                "city": city, "state": vals.get("state"), "pincode": clean_str(vals.get("zip")),
                "validated": True,
            })
            addr_vals = {"address_id": new_addr.id, "address_validated": True}
        payload = {}
        for k in WIZARD_FIELDS:
            if k in vals:
                payload[k] = vals[k]
        payload.update(addr_vals)
        payload["address_mode"] = vals.get("address_mode") or "new"
        payload["logo_id"] = to_int(vals.get("logo_id"))
        payload["ifm_id"] = to_int(vals.get("ifm_id"))
        same = bool(vals.get("gst_same_as_billing", True))
        payload["gst_same_as_billing"] = same
        payload["gst_shipping"] = payload.get("gst_billing", "") if same else payload.get("gst_shipping", "")
        payload["gst_billing"] = payload.get("gst_billing", "")
        payload["zoho_synced"] = False
        payload["status"] = "new"
        cust = env["padcare.customer"].create(payload)
        for d in docs:
            if not isinstance(d, dict):
                continue
            kind = clean_str(d.get("kind") or d.get("type")) or "Document"
            name = clean_str(d.get("name")) or (kind.replace(" ", "_") + ".pdf")
            create_attachment(env, "padcare.customer", cust.id, "customer_doc", kind, name, d.get("datas"))
        cust.sudo().write({"zoho_synced": True})
        cust._log_event("Customer synced to Zoho", "%s (%s) synced to Zoho after creation." % (cust.name, cust.code), "good")
        return cust.id

    def action_open_so_wizard(self):
        self.ensure_one()
        if not user_has_group(self.env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can create Sales Orders.")
        return {
            "type": "ir.actions.client", "tag": "pc_so_wizard", "name": "New Sales Order",
            "params": {"customer_id": self.id, "customer_name": self.name, "customer_code": self.code},
        }
