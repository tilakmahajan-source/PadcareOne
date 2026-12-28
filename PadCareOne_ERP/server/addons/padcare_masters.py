"""Master data models: Logo, IFM, Address Registry, Product and Agreement."""
import datetime
import re

from ..errors import AccessError, UserError, ValidationError
from ..orm import (
    BaseModel, Boolean, Char, Date, Datetime, Float, Integer, JsonList, Many2one, Monetary,
    Selection, Text, api_model,
)
from .base import attachment_rows, create_attachment  # noqa: F401  (re-exported for other addons)
from .mail import MailThreadMixin
from .padcare_common import (
    BILLING_TYPES_PRODUCT, STATES, clean_str, email_ok, gstin_ok, next_code, pan_from_gstin,
    pin_ok, sel, to_int,
)


class PadcareLogo(MailThreadMixin, BaseModel):
    _name = "padcare.logo"
    _description = "Logo"
    _rec_name = "name"
    _order = "name, id"
    _inherit = ["mail.thread"]
    _unique_fields = ["code"]
    _track = ["name", "version", "industry", "status", "account_manager_id", "notes", "active"]

    name = Char("Logo / Brand Name", required=True)
    code = Char("Logo ID")
    version = Char("Version", default="v1")
    industry = Char("Industry")
    account_manager_id = Many2one("res.users", string="Account Manager")
    status = Selection([("active", "Active"), ("prospect", "Prospect"), ("inactive", "Inactive")], default="active")
    notes = Text("Notes")
    active = Boolean("Active", default=True)
    create_date = Datetime("Created On", readonly=True) if False else None

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        for k in ("name", "code", "version", "industry"):
            if k in vals:
                vals[k] = clean_str(vals[k])
        if not vals.get("name"):
            raise ValidationError("Logo / brand name is required.")
        if not vals.get("code"):
            vals["code"] = next_code(self.env, "padcare.logo")
        if not vals.get("version"):
            vals["version"] = "v1"
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        for k in ("name", "code", "version", "industry"):
            if k in vals:
                vals[k] = clean_str(vals[k])
        if "name" in vals and not vals["name"]:
            raise ValidationError("Logo / brand name is required.")
        if "code" in vals and not vals["code"]:
            raise ValidationError("Logo ID cannot be empty.")
        return vals

    def _after_create(self, vals):
        self._log_event("Logo created", "%s (%s) added to the Logo Master." % (self.name, self.version or "v1"), "good")


class PadcareIfm(MailThreadMixin, BaseModel):
    _name = "padcare.ifm"
    _description = "Client IFM"
    _rec_name = "name"
    _order = "name, id"
    _inherit = ["mail.thread"]
    _unique_fields = ["code"]
    _track = ["name", "logo_id", "email", "region", "phone", "notes", "active"]

    name = Char("IFM Name", required=True)
    code = Char("IFM ID")
    logo_id = Many2one("padcare.logo", string="Logo", required=True)
    email = Char("IFM Manager Email", required=True)
    region = Char("Region")
    phone = Char("Phone")
    notes = Text("Notes")
    active = Boolean("Active", default=True)

    def _validate(self, vals, partial=False):
        env = self.env
        if not partial or "name" in vals:
            if not clean_str(vals.get("name")):
                raise ValidationError("IFM name is required.")
        if not partial or "logo_id" in vals:
            lid = to_int(vals.get("logo_id"))
            if not lid:
                raise ValidationError("Select the Logo this IFM belongs to.")
            if not env.cr.execute("SELECT 1 FROM padcare_logo WHERE id=?", (lid,)).fetchone():
                raise ValidationError("The selected Logo no longer exists.")
        if not partial or "email" in vals:
            em = clean_str(vals.get("email"))
            if not email_ok(em):
                raise ValidationError("Enter a valid IFM manager email.")

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        for k in ("name", "code", "email", "region", "phone"):
            if k in vals:
                vals[k] = clean_str(vals[k])
        vals["email"] = vals.get("email", "").lower()
        self._validate(vals, partial=False)
        if not vals.get("code"):
            vals["code"] = next_code(self.env, "padcare.ifm")
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        for k in ("name", "code", "email", "region", "phone"):
            if k in vals:
                vals[k] = clean_str(vals[k])
        if "email" in vals:
            vals["email"] = vals["email"].lower()
        self._validate(vals, partial=True)
        if "code" in vals and not vals["code"]:
            raise ValidationError("IFM ID cannot be empty.")
        return vals

    def _after_create(self, vals):
        self._log_event("Client IFM created", "%s (%s) added to the IFM Master for %s." % (
            self.name, self.region or "region not set", self.logo_id.display_name if self.logo_id else "logo"), "good")


class PadcareAddress(MailThreadMixin, BaseModel):
    _name = "padcare.address"
    _description = "Address"
    _rec_name = "label"
    _order = "code, id"
    _inherit = ["mail.thread"]
    _unique_fields = ["code"]
    _track = ["label", "line1", "line2", "city", "state", "pincode", "validated", "active"]

    code = Char("Address ID")
    label = Char("Label", required=True)
    line1 = Char("Address Line 1", required=True)
    line2 = Char("Address Line 2")
    city = Char("City", required=True)
    state = Selection(sel(STATES), string="State", required=True, default="Maharashtra")
    pincode = Char("PIN Code", required=True)
    validated = Boolean("Validated", default=False)
    active = Boolean("Active", default=True)

    def _display_name(self):
        if self.code and self.label and not self.label.startswith(self.code):
            return "%s · %s" % (self.code, self.label)
        return self.code or self.label or ""

    def _validate(self, vals, partial=False):
        if not partial or "label" in vals:
            if not clean_str(vals.get("label")):
                raise ValidationError("Address label is required.")
        if not partial or "line1" in vals:
            if not clean_str(vals.get("line1")):
                raise ValidationError("Address line 1 is required.")
        if not partial or "city" in vals:
            if not clean_str(vals.get("city")):
                raise ValidationError("City is required.")
        if not partial or "pincode" in vals:
            if not pin_ok(vals.get("pincode")):
                raise ValidationError("Enter a valid 6-digit PIN code.")
        if not partial or "state" in vals:
            if vals.get("state") not in STATES:
                raise ValidationError("State is required.")

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        for k in ("code", "label", "line1", "line2", "city", "pincode", "state"):
            if k in vals:
                vals[k] = clean_str(vals[k])
        self._validate(vals, partial=False)
        if not vals.get("code"):
            vals["code"] = next_code(self.env, "padcare.address")
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        for k in ("code", "label", "line1", "line2", "city", "pincode", "state"):
            if k in vals:
                vals[k] = clean_str(vals[k])
        self._validate(vals, partial=True)
        if "code" in vals and not vals["code"]:
            raise ValidationError("Address ID cannot be empty.")
        return vals

    def _after_create(self, vals):
        detail = "%s added to the Address Registry%s." % (
            self.display_name, " and validated" if self.validated else "")
        self._log_event("Address added", detail, "good")

    def action_validate(self):
        self.ensure_one()
        self._validate({
            "label": self.label, "line1": self.line1, "city": self.city,
            "state": self.state, "pincode": self.pincode,
        }, partial=False)
        if not self.validated:
            self.write({"validated": True})
        self._log_event("Address validated", "%s, %s — %s %s" % (self.line1, self.city, self.state, self.pincode), "good")
        return True


class PadcareProduct(MailThreadMixin, BaseModel):
    _name = "padcare.product"
    _description = "Product"
    _rec_name = "name"
    _order = "name, id"
    _inherit = ["mail.thread"]
    _unique_fields = ["code"]
    _track = ["name", "category", "billing_type", "default_rate", "description", "active"]

    code = Char("Product Code")
    name = Char("Product Name", required=True)
    category = Char("Category")
    billing_type = Selection(sel(BILLING_TYPES_PRODUCT), string="Billing Type", required=True, default="Rental")
    default_rate = Monetary("Default Rate", default=0.0)
    description = Text("Description")
    active = Boolean("Active", default=True)

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        for k in ("code", "name", "category"):
            if k in vals:
                vals[k] = clean_str(vals[k])
        if not vals.get("name"):
            raise ValidationError("Product name is required.")
        try:
            if float(vals.get("default_rate") or 0) < 0:
                raise ValidationError("Default rate cannot be negative.")
        except (TypeError, ValueError):
            raise ValidationError("Enter a valid default rate.")
        if not vals.get("code"):
            vals["code"] = next_code(self.env, "padcare.product")
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        for k in ("code", "name", "category"):
            if k in vals:
                vals[k] = clean_str(vals[k])
        if "name" in vals and not vals["name"]:
            raise ValidationError("Product name is required.")
        if "default_rate" in vals:
            try:
                if float(vals.get("default_rate") or 0) < 0:
                    raise ValidationError("Default rate cannot be negative.")
            except (TypeError, ValueError):
                raise ValidationError("Enter a valid default rate.")
        return vals

    def _after_create(self, vals):
        self._log_event("Product created", "%s (%s) added to the Product Master with default rate ₹%s." % (
            self.name, self.code, ("%g" % float(self.default_rate or 0))), "good")


class PadcareAgreement(MailThreadMixin, BaseModel):
    _name = "padcare.agreement"
    _description = "Agreement"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["code"]
    _track = ["name", "customer_id", "agreement_type", "base_agreement_id", "scope",
              "start_date", "end_date", "state", "signed_on"]

    code = Char("Agreement ID")
    name = Char("Agreement Title", required=True)
    customer_id = Many2one("padcare.customer", string="Customer")
    agreement_type = Selection([("master", "Master Agreement"), ("amendment", "Amendment")], default="master")
    base_agreement_id = Many2one("padcare.agreement", string="Base Agreement")
    scope = Text("Scope")
    start_date = Date("Start Date")
    end_date = Date("End Date")
    state = Selection([("draft", "Draft"), ("active", "Active"), ("expired", "Expired")], default="active")
    signed_on = Date("Signed On")
    onboarding_id = Many2one("padcare.onboarding", string="Onboarding")
    notes = Text("Notes")
    active = Boolean("Active", default=True)

    def _display_name(self):
        if self.code and self.name:
            if self.name.startswith(self.code):
                return self.name
            return "%s — %s" % (self.code, self.name)
        return self.code or self.name or ""

    def generate_new_code(self, env, customer):
        now = datetime.date.today()
        short = re.sub(r"[^A-Z0-9]", "", (getattr(customer, "name", "") or "NEW")[:8].upper()) or "NEW"
        seq = next_code(env, "padcare.agreement.new")
        return "AGR-%04d%02d_%s_%s" % (now.year, now.month, short, seq)

    def generate_amendment_code(self, env):
        return next_code(env, "padcare.agreement.amendment")

    def _validate_dates(self, start, end):
        if start and end:
            try:
                if str(end)[:10] < str(start)[:10]:
                    raise ValidationError("Agreement end date cannot be before the start date.")
            except ValidationError:
                raise
            except Exception:
                pass

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = dict(vals)
        if "name" in vals:
            vals["name"] = clean_str(vals["name"])
        if not vals.get("name"):
            raise ValidationError("Agreement title is required.")
        if not vals.get("code"):
            vals["code"] = next_code(env, "padcare.agreement.manual")
        self._validate_dates(vals.get("start_date"), vals.get("end_date"))
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        if "name" in vals:
            vals["name"] = clean_str(vals["name"])
        if "name" in vals and not vals["name"]:
            raise ValidationError("Agreement title is required.")
        start = vals.get("start_date", self.start_date)
        end = vals.get("end_date", self.end_date)
        self._validate_dates(start, end)
        return vals

    def _after_create(self, vals):
        label = "Amendment created" if self.agreement_type == "amendment" else "Agreement created"
        cust = self.customer_id.name if self.customer_id else ""
        detail = "%s (%s)%s." % (self.code, self.name, (" for %s" % cust) if cust else "")
        self._log_event(label, detail, "good")
