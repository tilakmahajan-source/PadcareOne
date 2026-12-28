"""Sales Order post-onboarding operations: Renewal Orders, Void Orders, Short Close.

Mirrors Odoo-style workflow models with chatter, field tracking, ACLs and
approval gates (Renewal quote -> confirm, Void -> cancel Sales Order,
Short Close -> CEO approval -> Sales Order becomes Short Closed).
"""
import datetime

from ..errors import AccessError, UserError, ValidationError
from ..orm import (
    BaseModel, Boolean, Char, Date, Datetime, Integer, Many2one, Monetary, Selection, Text,
    VirtualField, now_str, user_has_group,
)
from .mail import MailThreadMixin
from .padcare_common import PAYMENT_TERMS, calc_end, clean_str, next_code, sel, to_int

VOID_REASONS = [
    ("created_mistake", "Created by mistake"),
    ("duplicate", "Duplicate order"),
    ("customer_cancelled", "Customer cancelled"),
    ("other", "Other"),
]
VOID_REASON_LABELS = dict(VOID_REASONS)
VOID_SYSTEM_FIELDS = ("name", "sale_order_id", "customer_id", "state", "void_date", "voided_on", "voided_by_id")

SHORT_CLOSE_REASONS = [
    ("customer_request", "Customer requested closure"),
    ("churn", "Customer churned"),
    ("service_concern", "Service concern"),
    ("site_relocation", "Site relocation"),
    ("other", "Other"),
]
SHORT_CLOSE_SYSTEM_FIELDS = (
    "name", "sale_order_id", "customer_id", "contract_start", "contract_end", "state",
    "submitted_on", "decision_remark", "decided_on", "decided_by_id",
)
RENEWAL_SYSTEM_FIELDS = (
    "name", "base_order_id", "customer_id", "new_end_date", "quote_sent_on", "state", "renewed_order_id",
)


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


def _next_day(value):
    iso = _iso_date(value)
    if not iso:
        return ""
    return (datetime.date.fromisoformat(iso) + datetime.timedelta(days=1)).isoformat()


def _clean_optional_str(vals, *keys):
    for k in keys:
        if k in vals and vals[k] is not None and vals[k] is not False:
            vals[k] = clean_str(vals[k])
    return vals


# ---------------------------------------------------------------------------
# Renewal Order
# ---------------------------------------------------------------------------
class PadcareRenewalOrder(MailThreadMixin, BaseModel):
    _name = "padcare.renewal.order"
    _description = "Renewal Order"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]
    _track = [
        "renewal_months", "new_start_date", "new_end_date", "po_received", "po_number", "po_date",
        "po_amount", "payment_terms", "renewal_value",
    ]

    name = Char("Renewal Order", readonly=True)
    base_order_id = Many2one("padcare.sale.order", string="Base Sales Order", required=True, readonly=True)
    customer_id = Many2one("padcare.customer", string="Customer", readonly=True)
    renewal_months = Integer("Renewal Period (Months)", default=0)
    new_start_date = Date("New Contract Start")
    new_end_date = Date("New Contract End", readonly=True)
    po_received = Boolean("Customer PO Received", default=False)
    po_number = Char("Customer PO Number")
    po_date = Date("PO Date")
    po_amount = Monetary("PO Amount", default=0.0)
    payment_terms = Selection(sel(PAYMENT_TERMS), string="Payment Terms", default=None)
    renewal_value = Monetary("Renewal Value", default=0.0)
    quote_sent_on = Date("Quote Sent On", readonly=True)
    state = Selection(
        [("draft", "Draft"), ("quoted", "Quote Sent"), ("renewed", "Renewed"), ("cancelled", "Cancelled")],
        string="Status", default="draft", readonly=True,
    )
    renewed_order_id = Many2one("padcare.sale.order", string="Renewed Sales Order", readonly=True)
    notes = Text("Renewal Notes")

    def _display_name(self):
        base = self.name or ("Renewal #%s" % self.id)
        try:
            if self.base_order_id:
                return "%s — %s" % (base, self.base_order_id.sudo().name)
        except Exception:
            pass
        return base

    def _check_write(self, vals):
        env = self.env
        if env.su or env.uid == 1:
            return
        if self.state != "draft":
            raise UserError("This Renewal Order is locked because it is no longer in draft.")
        for f in RENEWAL_SYSTEM_FIELDS:
            if f in vals:
                raise AccessError("Field '%s' is system-managed and cannot be edited directly." % f)

    def _validate_amounts(self, vals):
        if "po_amount" in vals:
            try:
                if float(vals.get("po_amount") or 0) < 0:
                    raise ValidationError("PO amount cannot be negative.")
            except (TypeError, ValueError):
                raise ValidationError("Enter a valid PO amount.")
        if "renewal_value" in vals:
            try:
                if float(vals.get("renewal_value") or 0) < 0:
                    raise ValidationError("Renewal value cannot be negative.")
            except (TypeError, ValueError):
                raise ValidationError("Enter a valid renewal value.")

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = _clean_optional_str(dict(vals), "po_number", "notes")
        bid = to_int(vals.get("base_order_id"))
        if not bid:
            raise ValidationError("Select the base Sales Order to renew.")
        base = env["padcare.sale.order"].sudo().browse([bid])
        if not base:
            raise ValidationError("The selected Sales Order no longer exists.")
        if base.state != "onboarded":
            raise ValidationError("Only an onboarded Sales Order can be renewed.")
        dup = env["padcare.renewal.order"].sudo().search(
            [("base_order_id", "=", bid), ("state", "in", ["draft", "quoted"])], limit=1)
        if dup:
            raise ValidationError("An open renewal already exists for Sales Order %s (%s)." % (base.name, dup.name))

        if env.su or env.uid == 1:
            if not vals.get("name"):
                vals["name"] = next_code(env, "padcare.renewal.order")
        else:
            if vals.get("state") not in (None, False, "", "draft"):
                raise AccessError("Renewal status is managed by the workflow.")
            vals["state"] = "draft"
            vals["name"] = next_code(env, "padcare.renewal.order")

        vals["customer_id"] = base.customer_id.id if base.customer_id else None
        raw_months = vals.get("renewal_months")
        months = to_int(raw_months) if raw_months not in (None, False, "") else None
        if months is None or months == 0:
            months = to_int(base.months) or 12
        if months < 0:
            raise ValidationError("Renewal period (months) must be greater than 0.")
        vals["renewal_months"] = months

        raw_start = vals.get("new_start_date")
        start = _iso_date(raw_start)
        if raw_start not in (None, False, "") and not start:
            raise ValidationError("Enter a valid renewal start date.")
        if not start:
            start = _next_day(base.contract_end)
        if not start:
            raise ValidationError("Enter a valid renewal start date.")
        vals["new_start_date"] = start
        end = calc_end(start, months)
        if not end:
            raise ValidationError("Unable to compute the renewal end date for the selected start date and period.")
        vals["new_end_date"] = end

        if not vals.get("payment_terms"):
            vals["payment_terms"] = base.payment_terms or "Net 30"
        if not vals.get("renewal_value"):
            vals["renewal_value"] = float(base.amount_total or 0.0)
        self._validate_amounts(vals)
        vals["quote_sent_on"] = None
        vals["renewed_order_id"] = None
        if not vals.get("state"):
            vals["state"] = "draft"
        return vals

    def _prepare_vals(self, vals):
        vals = _clean_optional_str(dict(vals), "po_number", "notes")
        if "renewal_months" in vals:
            months = to_int(vals.get("renewal_months"))
            if not months or months < 1:
                raise ValidationError("Renewal period (months) must be greater than 0.")
            vals["renewal_months"] = months
        if "new_start_date" in vals:
            raw = vals.get("new_start_date")
            start = _iso_date(raw)
            if raw not in (None, False, "") and not start:
                raise ValidationError("Enter a valid renewal start date.")
            vals["new_start_date"] = start or None
        if any(k in vals for k in ("renewal_months", "new_start_date")):
            start = _iso_date(vals.get("new_start_date", self.new_start_date))
            months = to_int(vals.get("renewal_months", self.renewal_months)) or 0
            if not start:
                raise ValidationError("Enter a valid renewal start date.")
            if months <= 0:
                raise ValidationError("Renewal period (months) must be greater than 0.")
            vals["new_end_date"] = calc_end(start, months)
        self._validate_amounts(vals)
        return vals

    def _after_create(self, vals):
        base = self.base_order_id
        detail = "%s created for %s — %s month(s), %s to %s, value ₹%s." % (
            self.name, base.name if base else "Sales Order", self.renewal_months or 0,
            _iso_date(self.new_start_date), _iso_date(self.new_end_date),
            ("%.2f" % float(self.renewal_value or 0.0)).rstrip("0").rstrip("."),
        )
        self._log_event("Renewal order created", detail, "good")
        if base:
            base.sudo()._log_event("Renewal order created", "%s raised to renew %s." % (self.name, base.name), "info")

    def action_send_quote(self):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can send renewal quotes.")
        fresh = self.sudo()
        if fresh.state != "draft":
            raise UserError("Only a draft renewal order can send a quote.")
        today = datetime.date.today().isoformat()
        fresh.write({"state": "quoted", "quote_sent_on": today})
        base = fresh.base_order_id
        self._log_event(
            "Renewal quote sent",
            "Renewal quote %s sent for %s — %s month(s) from %s to %s, value ₹%s." % (
                fresh.name, base.name if base else "Sales Order", fresh.renewal_months or 0,
                _iso_date(fresh.new_start_date), _iso_date(fresh.new_end_date),
                ("%.2f" % float(fresh.renewal_value or 0.0)).rstrip("0").rstrip("."),
            ), "good")
        if base:
            base.sudo()._log_event("Renewal quote sent", "%s sent for renewal of %s." % (fresh.name, base.name), "info")
        return {"ok": True, "message": "Renewal quote %s sent for %s." % (fresh.name, base.name if base else "the Sales Order"),
                "state": "quoted"}

    def action_confirm_renewal(self):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can confirm renewal orders.")
        fresh = self.sudo()
        if fresh.state != "quoted":
            raise UserError("Send the renewal quote before confirming the renewal.")
        base = fresh.base_order_id
        if not base or base.state != "onboarded":
            raise UserError("Only an onboarded Sales Order can be renewed.")
        start = _iso_date(fresh.new_start_date)
        end = _iso_date(fresh.new_end_date)
        months = to_int(fresh.renewal_months) or 0
        if not start or not end or months <= 0:
            raise ValidationError("Renewal start date, end date and period are required to confirm the renewal.")
        payload = {
            "customer_id": base.customer_id.id if base.customer_id else None,
            "po_received": bool(fresh.po_received),
            "po_number": clean_str(fresh.po_number),
            "po_date": _iso_date(fresh.po_date) or False,
            "po_amount": float(fresh.po_amount or 0.0) if fresh.po_received else 0.0,
            "payment_terms": fresh.payment_terms or base.payment_terms or "Net 30",
            "invoice_email": clean_str(base.invoice_email),
            "cc_email": clean_str(base.cc_email),
            "place_of_supply": base.place_of_supply or False,
            "gst_rate": base.gst_rate or "18",
            "reverse_charge": bool(base.reverse_charge),
            "contract_start": start,
            "months": months,
            "is_renewal": True,
            "renewal_of_id": base.id,
        }
        so = env["padcare.sale.order"].create(payload)
        seq = 0
        for line in base.line_ids:
            seq += 10
            env["padcare.sale.order.line"].sudo().create({
                "order_id": so.id, "sequence": line.sequence or seq,
                "product_id": line.product_id.id if line.product_id else None,
                "name": line.name, "billing_type": line.billing_type or "Rental",
                "qty": line.qty, "rate": line.rate,
            })
        so.sudo().recompute_totals()
        fresh.write({"state": "renewed", "renewed_order_id": so.id})
        fresh._log_event(
            "Renewal confirmed",
            "Renewal %s confirmed — new Sales Order %s created for %s to %s." % (fresh.name, so.name, start, end),
            "good")
        so._log_event("Renewal order confirmed", "Renewal of %s — contract extended %s to %s." % (base.name, start, end), "good")
        base.sudo()._log_event("Renewal confirmed", "Renewal %s confirmed; new Sales Order %s created." % (fresh.name, so.name), "good")
        return {
            "type": "ir.actions.act_window", "name": "Sales Order", "res_model": "padcare.sale.order",
            "res_id": so.id, "view_mode": "form", "target": "current",
        }

    def action_cancel(self):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can cancel renewal orders.")
        fresh = self.sudo()
        if fresh.state == "renewed":
            raise UserError("A confirmed renewal order cannot be cancelled.")
        if fresh.state == "cancelled":
            raise UserError("This renewal order is already cancelled.")
        fresh.write({"state": "cancelled"})
        self._log_event("Renewal order cancelled", "Renewal %s cancelled before confirmation." % fresh.name, "warn")
        return {"ok": True, "message": "Renewal order %s cancelled." % fresh.name, "state": "cancelled"}


# ---------------------------------------------------------------------------
# Void Order
# ---------------------------------------------------------------------------
class PadcareVoidOrder(MailThreadMixin, BaseModel):
    _name = "padcare.void.order"
    _description = "Void Order"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]
    _track = ["reason", "remarks"]

    name = Char("Void Order", readonly=True)
    sale_order_id = Many2one("padcare.sale.order", string="Sales Order", required=True, readonly=True)
    customer_id = Many2one("padcare.customer", string="Customer", readonly=True)
    reason = Selection(VOID_REASONS, string="Void Reason", default="created_mistake", required=True)
    remarks = Text("Remarks")
    void_date = Date("Void Date", readonly=True)
    state = Selection(
        [("draft", "Draft"), ("voided", "Voided"), ("cancelled", "Cancelled")],
        string="Status", default="draft", readonly=True,
    )
    voided_on = Datetime("Voided On", readonly=True)
    voided_by_id = Many2one("res.users", string="Voided By", readonly=True)

    def _display_name(self):
        base = self.name or ("Void #%s" % self.id)
        try:
            if self.sale_order_id:
                return "%s — %s" % (base, self.sale_order_id.sudo().name)
        except Exception:
            pass
        return base

    def _check_write(self, vals):
        env = self.env
        if env.su or env.uid == 1:
            return
        if self.state != "draft":
            raise UserError("This Void Order request is locked because it has already been processed.")
        for f in VOID_SYSTEM_FIELDS:
            if f in vals:
                raise AccessError("Field '%s' is system-managed and cannot be edited directly." % f)

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = _clean_optional_str(dict(vals), "remarks")
        sid = to_int(vals.get("sale_order_id"))
        if not sid:
            raise ValidationError("Select the Sales Order to void.")
        so = env["padcare.sale.order"].sudo().browse([sid])
        if not so:
            raise ValidationError("The selected Sales Order no longer exists.")
        if so.state != "submitted":
            raise ValidationError("Only a submitted Sales Order that has not started onboarding can be voided.")
        if so._has_onboarding():
            raise ValidationError("This Sales Order has an onboarding record and cannot be voided.")
        dup = env["padcare.void.order"].sudo().search(
            [("sale_order_id", "=", sid), ("state", "=", "draft")], limit=1)
        if dup:
            raise ValidationError("An open void request already exists for Sales Order %s (%s)." % (so.name, dup.name))
        if env.su or env.uid == 1:
            if not vals.get("name"):
                vals["name"] = next_code(env, "padcare.void.order")
        else:
            if vals.get("state") not in (None, False, "", "draft"):
                raise AccessError("Void status is managed by the workflow.")
            vals["state"] = "draft"
            vals["name"] = next_code(env, "padcare.void.order")
        if vals.get("reason") not in VOID_REASON_LABELS:
            raise ValidationError("Select a valid void reason.")
        vals["customer_id"] = so.customer_id.id if so.customer_id else None
        vals["void_date"] = None
        vals["voided_on"] = None
        vals["voided_by_id"] = None
        if not vals.get("state"):
            vals["state"] = "draft"
        return vals

    def _prepare_vals(self, vals):
        vals = _clean_optional_str(dict(vals), "remarks")
        if "reason" in vals and vals.get("reason") not in VOID_REASON_LABELS:
            raise ValidationError("Select a valid void reason.")
        return vals

    def _after_create(self, vals):
        so = self.sale_order_id
        label = VOID_REASON_LABELS.get(self.reason, self.reason or "")
        detail = "%s raised for %s — %s." % (self.name, so.name if so else "Sales Order", label)
        self._log_event("Void request created", detail, "warn")
        if so:
            so.sudo()._log_event("Void request created", "%s raised to void %s (%s)." % (self.name, so.name, label), "warn")

    def action_confirm_void(self):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can void Sales Orders.")
        fresh = self.sudo()
        if fresh.state != "draft":
            raise UserError("Only a draft void request can be confirmed.")
        so = fresh.sale_order_id
        if not so or so.state != "submitted":
            raise UserError("Only a submitted Sales Order can be voided.")
        if so._has_onboarding():
            raise UserError("This Sales Order has an onboarding record and cannot be voided.")
        now = now_str()
        today = datetime.date.today().isoformat()
        label = VOID_REASON_LABELS.get(fresh.reason, fresh.reason or "")
        so.sudo().write({"state": "cancelled"})
        so.sudo()._log_event("Sales Order voided", "Sales Order %s voided via %s — %s." % (so.name, fresh.name, label), "warn")
        fresh.write({"state": "voided", "void_date": today, "voided_on": now, "voided_by_id": env.uid})
        self._log_event("Void confirmed", "Sales Order %s voided on %s — %s." % (so.name, today, label), "warn")
        return {"ok": True, "message": "Sales Order %s voided." % so.name, "state": "voided"}

    def action_cancel(self):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can cancel void requests.")
        fresh = self.sudo()
        if fresh.state == "voided":
            raise UserError("A confirmed void request cannot be cancelled.")
        if fresh.state == "cancelled":
            raise UserError("This void request is already cancelled.")
        fresh.write({"state": "cancelled"})
        self._log_event("Void request cancelled", "Void request %s cancelled." % fresh.name, "info")
        return {"ok": True, "message": "Void request %s cancelled." % fresh.name, "state": "cancelled"}


# ---------------------------------------------------------------------------
# Short Close
# ---------------------------------------------------------------------------
def _unserved_days(self):
    eff = _iso_date(self.effective_date)
    end = _iso_date(self.contract_end)
    if not eff or not end:
        return 0
    return max(0, (datetime.date.fromisoformat(end) - datetime.date.fromisoformat(eff)).days)


class PadcareShortClose(MailThreadMixin, BaseModel):
    _name = "padcare.short.close"
    _description = "Short Close Request"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]
    _track = ["effective_date", "reason", "remarks"]

    name = Char("Short Close", readonly=True)
    sale_order_id = Many2one("padcare.sale.order", string="Sales Order", required=True, readonly=True)
    customer_id = Many2one("padcare.customer", string="Customer", readonly=True)
    contract_start = Date("Contract Start", readonly=True)
    contract_end = Date("Contract End", readonly=True)
    effective_date = Date("Effective Closure Date")
    reason = Selection(SHORT_CLOSE_REASONS, string="Closure Reason", default="customer_request", required=True)
    remarks = Text("Remarks")
    unserved_days = VirtualField("Unserved Days", "integer", _unserved_days)
    state = Selection(
        [("draft", "Draft"), ("submitted", "Pending Approval"), ("approved", "Approved"),
         ("rejected", "Rejected"), ("cancelled", "Cancelled")],
        string="Status", default="draft", readonly=True,
    )
    submitted_on = Datetime("Submitted On", readonly=True)
    decision_remark = Text("CEO Decision Remark", readonly=True)
    decided_on = Datetime("Decided On", readonly=True)
    decided_by_id = Many2one("res.users", string="Decided By", readonly=True)

    def _display_name(self):
        base = self.name or ("Short Close #%s" % self.id)
        try:
            if self.sale_order_id:
                return "%s — %s" % (base, self.sale_order_id.sudo().name)
        except Exception:
            pass
        return base

    def _check_write(self, vals):
        env = self.env
        if env.su or env.uid == 1:
            return
        if self.state != "draft":
            raise UserError("This Short Close request is locked because it has already been submitted.")
        for f in SHORT_CLOSE_SYSTEM_FIELDS:
            if f in vals:
                raise AccessError("Field '%s' is system-managed and cannot be edited directly." % f)

    def _check_effective(self, value, start, end):
        raw = value
        eff = _iso_date(raw)
        if raw not in (None, False, "") and not eff:
            raise ValidationError("Enter a valid effective closure date.")
        if not eff:
            return ""
        s, e = _iso_date(start), _iso_date(end)
        if s and eff < s:
            raise ValidationError("Effective closure date cannot be before the contract start date (%s)." % s)
        if e and eff > e:
            raise ValidationError("Effective closure date cannot be after the contract end date (%s)." % e)
        return eff

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = _clean_optional_str(dict(vals), "remarks")
        sid = to_int(vals.get("sale_order_id"))
        if not sid:
            raise ValidationError("Select the Sales Order to short close.")
        so = env["padcare.sale.order"].sudo().browse([sid])
        if not so:
            raise ValidationError("The selected Sales Order no longer exists.")
        if so.state != "onboarded":
            raise ValidationError("Only an onboarded Sales Order can be short closed.")
        dup = env["padcare.short.close"].sudo().search(
            [("sale_order_id", "=", sid), ("state", "in", ["draft", "submitted"])], limit=1)
        if dup:
            raise ValidationError("An open short close request already exists for Sales Order %s (%s)." % (so.name, dup.name))
        if env.su or env.uid == 1:
            if not vals.get("name"):
                vals["name"] = next_code(env, "padcare.short.close")
        else:
            if vals.get("state") not in (None, False, "", "draft"):
                raise AccessError("Short close status is managed by the workflow.")
            vals["state"] = "draft"
            vals["name"] = next_code(env, "padcare.short.close")
        if vals.get("reason") not in dict(SHORT_CLOSE_REASONS):
            raise ValidationError("Select a valid closure reason.")
        vals["customer_id"] = so.customer_id.id if so.customer_id else None
        vals["contract_start"] = _iso_date(so.contract_start) or None
        vals["contract_end"] = _iso_date(so.contract_end) or None
        if vals.get("effective_date") not in (None, False, ""):
            vals["effective_date"] = self._check_effective(vals.get("effective_date"), vals["contract_start"], vals["contract_end"])
        else:
            vals["effective_date"] = None
        vals["submitted_on"] = None
        vals["decision_remark"] = ""
        vals["decided_on"] = None
        vals["decided_by_id"] = None
        if not vals.get("state"):
            vals["state"] = "draft"
        return vals

    def _prepare_vals(self, vals):
        vals = _clean_optional_str(dict(vals), "remarks")
        if "reason" in vals and vals.get("reason") not in dict(SHORT_CLOSE_REASONS):
            raise ValidationError("Select a valid closure reason.")
        if "effective_date" in vals:
            if vals.get("effective_date") in (None, False, ""):
                vals["effective_date"] = None
            else:
                vals["effective_date"] = self._check_effective(
                    vals.get("effective_date"), self.contract_start, self.contract_end)
        return vals

    def _after_create(self, vals):
        so = self.sale_order_id
        detail = "%s raised for %s — %s." % (
            self.name, so.name if so else "Sales Order",
            dict(SHORT_CLOSE_REASONS).get(self.reason, self.reason or ""),
        )
        self._log_event("Short close requested", detail, "warn")
        if so:
            so.sudo()._log_event("Short close requested", "%s raised for %s." % (self.name, so.name), "warn")

    def action_submit(self):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can submit short close requests.")
        fresh = self.sudo()
        if fresh.state != "draft":
            raise UserError("Only a draft short close request can be submitted.")
        so = fresh.sale_order_id
        if not so or so.state != "onboarded":
            raise UserError("Only an onboarded Sales Order can be short closed.")
        eff = fresh._check_effective(fresh.effective_date, fresh.contract_start, fresh.contract_end)
        if not eff:
            raise ValidationError("Enter the effective closure date before submitting.")
        fresh.write({"state": "submitted", "submitted_on": now_str(), "effective_date": eff})
        self._log_event(
            "Short close submitted",
            "Short close %s submitted for %s — effective %s, %s unserved day(s)." % (
                fresh.name, so.name, eff, fresh.unserved_days), "warn")
        so.sudo()._log_event(
            "Short close requested",
            "Short close %s submitted — effective closure date %s." % (fresh.name, eff), "warn")
        return {"ok": True, "message": "Short close request %s submitted for CEO approval." % fresh.name,
                "state": "submitted"}

    def action_approve(self, remark=""):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_ceo"):
            raise AccessError("Only the CEO can approve or reject short close requests.")
        fresh = self.sudo()
        if fresh.state != "submitted":
            raise UserError("Only a submitted short close request can be approved.")
        so = fresh.sale_order_id
        if not so or so.state != "onboarded":
            raise UserError("The Sales Order is no longer onboarded and cannot be short closed.")
        note = clean_str(remark)
        fresh.write({"state": "approved", "decision_remark": note, "decided_on": now_str(),
                     "decided_by_id": env.uid})
        so.sudo().write({"state": "short_closed"})
        self._log_event(
            "Short close approved",
            "Short close %s approved — effective %s.%s" % (
                fresh.name, _iso_date(fresh.effective_date), (" " + note) if note else ""), "good")
        so.sudo()._log_event(
            "Sales Order short closed",
            "Sales Order %s short closed via %s effective %s." % (so.name, fresh.name, _iso_date(fresh.effective_date)),
            "warn")
        return {"ok": True, "message": "Short close approved — %s is now Short Closed." % so.name,
                "state": "approved"}

    def action_reject(self, remark=""):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_ceo"):
            raise AccessError("Only the CEO can approve or reject short close requests.")
        fresh = self.sudo()
        if fresh.state != "submitted":
            raise UserError("Only a submitted short close request can be rejected.")
        note = clean_str(remark) or clean_str(fresh.decision_remark)
        if not note:
            raise ValidationError("A rejection remark is required.")
        fresh.write({"state": "rejected", "decision_remark": note, "decided_on": now_str(),
                     "decided_by_id": env.uid})
        self._log_event("Short close rejected", "Short close %s rejected — %s" % (fresh.name, note), "warn")
        so = fresh.sale_order_id
        if so:
            so.sudo()._log_event("Short close rejected", "Short close %s rejected by CEO — %s" % (fresh.name, note), "info")
        return {"ok": True, "message": "Short close request %s rejected." % fresh.name, "state": "rejected"}

    def action_cancel(self):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can cancel short close requests.")
        fresh = self.sudo()
        if fresh.state == "approved":
            raise UserError("An approved short close cannot be cancelled.")
        if fresh.state == "cancelled":
            raise UserError("This short close request is already cancelled.")
        if fresh.state != "draft":
            raise UserError("Only a draft short close request can be cancelled.")
        fresh.write({"state": "cancelled"})
        self._log_event("Short close cancelled", "Short close %s cancelled before submission." % fresh.name, "info")
        return {"ok": True, "message": "Short close request %s cancelled." % fresh.name, "state": "cancelled"}
