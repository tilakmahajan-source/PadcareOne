"""Sales Order, order lines and sub-site allocations (padcare.sale.order*)."""
from decimal import Decimal, ROUND_HALF_UP

from .. import orm
from ..errors import AccessError, MissingError, UserError, ValidationError
from ..orm import (
    BaseModel, Boolean, Char, Date, Datetime, Float, Integer, Many2one, Monetary, One2many,
    Selection, Text, VirtualField, api_model, now_str, user_has_group,
)
from .base import attachment_rows, create_attachment
from .mail import MailThreadMixin
from .padcare_common import (
    BILLING_TYPES_PRODUCT, GST_RATES, PAYMENT_TERMS, STATES, calc_end, clean_str, email_ok,
    next_code, sel, to_int,
)

SO_STEPS = ["SO Details", "Product Details", "Preview"]
SO_SYSTEM_FIELDS = ("name", "state", "submitted_on", "zoho_synced", "amount_untaxed", "amount_tax",
                    "amount_total", "contract_end", "is_renewal", "renewal_of_id")
SO_HEADER_FIELDS = [
    "customer_id", "po_received", "po_number", "po_date", "po_amount", "payment_terms", "invoice_email",
    "cc_email", "place_of_supply", "gst_rate", "reverse_charge", "contract_start", "months",
]
SO_TRACK = [
    "customer_id", "state", "po_received", "po_number", "po_date", "po_amount", "payment_terms",
    "invoice_email", "cc_email", "place_of_supply", "gst_rate", "reverse_charge", "contract_start",
    "months", "contract_end", "subsite_enabled", "amount_total",
]


def _fmt_num(v):
    try:
        f = float(v or 0)
    except (TypeError, ValueError):
        return "0"
    return ("%d" % f) if f == int(f) else ("%.2f" % f).rstrip("0").rstrip(".")


def _so_docs(self):
    return attachment_rows(self.env, "padcare.sale.order", self.id, "so_doc") if self.id else []


def _po_status(self):
    return "PO Received" if (self and self.po_received) else "Draft Order"


def _line_count(self):
    return len(self.line_ids) if self else 0


class PadcareSaleOrderLine(BaseModel):
    _name = "padcare.sale.order.line"
    _description = "Sales Order Line"
    _rec_name = "name"
    _order = "sequence, id"
    _log_access = False

    order_id = Many2one("padcare.sale.order", string="Sales Order", required=True)
    sequence = Integer("Sequence", default=10)
    product_id = Many2one("padcare.product", string="Product Preset")
    name = Char("Product Name", required=True)
    billing_type = Selection(sel(BILLING_TYPES_PRODUCT), string="Billing Type", default="Rental")
    qty = Float("Quantity", default=1.0)
    rate = Monetary("Rate", default=0.0)
    price_subtotal = Monetary("Line Total", default=0.0, readonly=True)

    def _display_name(self):
        return self.name or ("Line %s" % self.id)

    def _apply_product(self, vals):
        env = self.env
        pid = to_int(vals.get("product_id"))
        if not pid:
            return vals
        row = env.cr.execute(
            "SELECT id, name, billing_type, default_rate FROM padcare_product WHERE id=?", (pid,)).fetchone()
        if not row:
            raise ValidationError("The selected product preset no longer exists.")
        if not clean_str(vals.get("name")):
            vals["name"] = row["name"]
        if not vals.get("billing_type"):
            vals["billing_type"] = row["billing_type"] or "Rental"
        if vals.get("rate") in (None, False, ""):
            vals["rate"] = float(row["default_rate"] or 0.0)
        return vals

    def _validate(self, vals, partial=False):
        errs = []
        if not partial or "name" in vals:
            if not clean_str(vals.get("name")):
                errs.append("Product name is required.")
        if "billing_type" in vals and vals.get("billing_type") not in BILLING_TYPES_PRODUCT:
            errs.append("Select a valid billing type.")
        if not partial or "qty" in vals:
            try:
                if float(vals.get("qty") if vals.get("qty") not in (None, False, "") else 0) <= 0:
                    errs.append("Quantity must be greater than 0.")
            except (TypeError, ValueError):
                errs.append("Quantity must be greater than 0.")
        if not partial or "rate" in vals:
            try:
                rate = float(vals.get("rate") if vals.get("rate") not in (None, False, "") else 0)
                if rate < 0:
                    errs.append("Rate cannot be negative.")
            except (TypeError, ValueError):
                errs.append("Rate cannot be negative.")
        if errs:
            raise ValidationError("\n".join(errs))

    def _prepare_create_vals(self, vals):
        vals = dict(vals)
        if "name" in vals:
            vals["name"] = clean_str(vals["name"])
        vals = self._apply_product(vals)
        if not vals.get("billing_type"):
            vals["billing_type"] = "Rental"
        self._validate(vals, partial=False)
        qty = float(vals.get("qty") or 0)
        rate = float(vals.get("rate") or 0)
        vals["price_subtotal"] = qty * rate
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        if "name" in vals:
            vals["name"] = clean_str(vals["name"])
        vals = self._apply_product(vals)
        self._validate(vals, partial=True)
        qty = vals.get("qty", self.qty)
        rate = vals.get("rate", self.rate)
        vals["price_subtotal"] = float(qty or 0) * float(rate or 0)
        return vals


class PadcareSoAllocation(BaseModel):
    _name = "padcare.so.allocation"
    _description = "Sub-site Allocation"
    _rec_name = "site"
    _order = "id"
    _log_access = False

    order_id = Many2one("padcare.sale.order", string="Sales Order", required=True)
    line_id = Many2one("padcare.sale.order.line", string="Order Line", required=True)
    site = Char("Site Name", required=True)
    qty = Float("Allocated Quantity", default=0.0)

    def _display_name(self):
        return "%s · qty %s" % (self.site or "Site", _fmt_num(self.qty))


class PadcareSaleOrder(MailThreadMixin, BaseModel):
    _name = "padcare.sale.order"
    _description = "Sales Order"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]
    _track = SO_TRACK

    name = Char("Sales Order", readonly=True)
    customer_id = Many2one("padcare.customer", string="Customer", required=True)
    state = Selection([("submitted", "Submitted"), ("onboarding", "In Onboarding"), ("onboarded", "Onboarded"),
                       ("installed", "Installed"), ("in_service", "In Service"),
                       ("short_closed", "Short Closed"), ("cancelled", "Cancelled")],
                      string="Status", default="submitted", readonly=True)
    po_received = Boolean("Customer PO Received", default=True)
    po_number = Char("Customer PO Number")
    po_date = Date("PO Date")
    po_amount = Monetary("PO Amount", default=0.0)
    payment_terms = Selection(sel(PAYMENT_TERMS), string="Payment Terms", default="Net 30")
    invoice_email = Char("Invoice Confirmation Email")
    cc_email = Char("CC Email")
    place_of_supply = Selection(sel(STATES), string="Place of Supply")
    gst_rate = Selection([("0", "0%"), ("5", "5%"), ("12", "12%"), ("18", "18%"), ("28", "28%")],
                         string="GST Rate", default="18")
    reverse_charge = Boolean("Reverse Charge Applicable", default=False)
    contract_start = Date("Contract Start Date")
    months = Integer("Contract Period (Months)", default=12)
    contract_end = Date("Contract End Date", readonly=True)
    amount_untaxed = Monetary("Untaxed Amount", default=0.0, readonly=True)
    amount_tax = Monetary("GST", default=0.0, readonly=True)
    amount_total = Monetary("Total", default=0.0, readonly=True)
    subsite_enabled = Boolean("Sub-site Division Enabled", default=False)
    submitted_on = Datetime("Submitted On", readonly=True)
    zoho_synced = Boolean("Synced to Zoho", default=False, readonly=True)
    is_renewal = Boolean("Renewal Order", default=False, readonly=True)
    renewal_of_id = Many2one("padcare.sale.order", string="Renewal of", readonly=True)
    line_ids = One2many("padcare.sale.order.line", "order_id", string="Order Lines")
    allocation_ids = One2many("padcare.so.allocation", "order_id", string="Sub-site Allocations")
    doc_ids = VirtualField("Supporting Documents", "json", _so_docs)
    po_status = VirtualField("PO Status", "char", _po_status)
    line_count = VirtualField("Lines", "integer", _line_count)

    def _display_name(self):
        base = self.name or ("SO #%s" % self.id)
        cust = self.customer_id
        if cust:
            try:
                return "%s — %s" % (base, cust.sudo().name)
            except Exception:
                pass
        return base

    # ---- helpers ------------------------------------------------------------
    def _customer_exists(self, cid):
        return bool(cid and self.env.cr.execute("SELECT 1 FROM padcare_customer WHERE id=?", (cid,)).fetchone())

    def _validate_so(self, vals, partial=False):
        errs = []
        if not partial or "customer_id" in vals:
            cid = to_int(vals.get("customer_id"))
            if not cid:
                if partial:
                    errs.append("Select a customer.")
            elif not self._customer_exists(cid):
                errs.append("The selected customer no longer exists.")
        if not partial or "invoice_email" in vals:
            em = clean_str(vals.get("invoice_email"))
            if em and not email_ok(em):
                errs.append("Enter a valid invoice confirmation email.")
        if "cc_email" in vals:
            cc = clean_str(vals.get("cc_email"))
            if cc and not email_ok(cc):
                errs.append("CC email is not valid.")
        if "po_amount" in vals:
            try:
                if float(vals.get("po_amount") or 0) < 0:
                    errs.append("PO amount cannot be negative.")
            except (TypeError, ValueError):
                errs.append("Enter a valid PO amount.")
        if "months" in vals:
            mo = to_int(vals.get("months"))
            if not mo or mo <= 0:
                errs.append("Contract period (months) must be greater than 0.")
        if "gst_rate" in vals:
            gr = str(vals.get("gst_rate") if vals.get("gst_rate") not in (None, False) else "")
            if gr not in GST_RATES:
                errs.append("Select a GST rate.")
            vals["gst_rate"] = gr
        if "place_of_supply" in vals and vals.get("place_of_supply") not in (None, False, "") and vals["place_of_supply"] not in STATES:
            errs.append("Select a valid place of supply.")
        if errs:
            raise ValidationError("\n".join(errs))
        return vals

    def _has_onboarding(self):
        return bool(self.env["padcare.onboarding"].sudo().search_count([("sale_order_id", "=", self.id)]))

    def _check_write(self, vals):
        env = self.env
        if env.su or env.uid == 1:
            return
        if self.state != "submitted" or self._has_onboarding():
            raise UserError("This Sales Order is locked because onboarding has already started.")
        for f in SO_SYSTEM_FIELDS:
            if f in vals:
                raise AccessError("Field '%s' is system-managed and cannot be edited directly." % f)

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = dict(vals)
        for k in ("po_number", "invoice_email", "cc_email", "place_of_supply"):
            if k in vals and vals[k] is not None and vals[k] is not False:
                vals[k] = clean_str(vals[k])
        if "gst_rate" in vals and vals["gst_rate"] is not None and vals["gst_rate"] is not False:
            vals["gst_rate"] = str(vals["gst_rate"])
        self._validate_so(vals, partial=False)
        if not vals.get("gst_rate"):
            vals["gst_rate"] = "18"
        if env.su or env.uid == 1:
            if not vals.get("name"):
                vals["name"] = next_code(env, "padcare.sale.order")
            if not vals.get("state"):
                vals["state"] = "submitted"
        else:
            vals["name"] = next_code(env, "padcare.sale.order")
            if vals.get("state") not in (None, False, "", "submitted"):
                raise AccessError("Sales Order status is managed by the workflow.")
            if vals.get("zoho_synced"):
                raise AccessError("Zoho sync is managed by the workflow.")
            vals["state"] = "submitted"
            vals["zoho_synced"] = False
        vals["contract_end"] = calc_end(vals.get("contract_start"), vals.get("months") or 12)
        vals["submitted_on"] = now_str()
        vals["amount_untaxed"] = 0.0
        vals["amount_tax"] = 0.0
        vals["amount_total"] = 0.0
        return vals

    def _prepare_vals(self, vals):
        vals = dict(vals)
        for k in ("po_number", "invoice_email", "cc_email", "place_of_supply"):
            if k in vals and vals[k] is not None and vals[k] is not False:
                vals[k] = clean_str(vals[k])
        if "gst_rate" in vals and vals["gst_rate"] is not None and vals["gst_rate"] is not False:
            vals["gst_rate"] = str(vals["gst_rate"])
        self._validate_so(vals, partial=True)
        if any(k in vals for k in ("contract_start", "months")):
            start = vals.get("contract_start", self.contract_start)
            months = vals.get("months", self.months)
            vals["contract_end"] = calc_end(start, months or 0)
        return vals

    def _after_create(self, vals):
        cust = self.customer_id.name if self.customer_id else ""
        self._log_event("Sales Order created",
                        "%s created for %s · status %s." % (self.name, cust, self.po_status), "good")

    def _after_write(self, vals):
        if "gst_rate" in vals:
            self.sudo().recompute_totals()

    # ---- totals & locking ---------------------------------------------------
    def recompute_totals(self):
        self.ensure_one()
        env = self.env
        if not self.id:
            return 0.0, 0.0, 0.0
        row = env.cr.execute(
            "SELECT COALESCE(SUM(qty*rate),0) FROM padcare_sale_order_line WHERE order_id=?", (self.id,)).fetchone()
        subtotal = round(float(row[0] or 0.0), 2)
        rate = float(self.gst_rate or 0)
        tax = float((Decimal(str(subtotal)) * Decimal(str(rate))).quantize(Decimal("1"), rounding=ROUND_HALF_UP) / Decimal("100"))
        tax = round(tax, 2)
        total = round(subtotal + tax, 2)
        env.cr.execute(
            "UPDATE padcare_sale_order SET amount_untaxed=?, amount_tax=?, amount_total=? WHERE id=?",
            (subtotal, tax, total, self.id))
        self._cache.clear()
        return subtotal, tax, total

    def _ensure_editable(self):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can edit Sales Orders.")
        if self.state != "submitted" or self._has_onboarding():
            raise UserError("This Sales Order is locked because onboarding has already started.")

    def _find_line(self, line_id):
        env = self.env
        lid = to_int(line_id)
        if not lid or not env.cr.execute(
                "SELECT 1 FROM padcare_sale_order_line WHERE id=? AND order_id=?", (lid, self.id)).fetchone():
            raise UserError("Product line not found on this Sales Order.")
        return env["padcare.sale.order.line"].sudo().browse([lid])

    # ---- order lines --------------------------------------------------------
    def add_line(self, vals):
        self._ensure_editable()
        env = self.env
        vals = dict(vals or {})
        pid = to_int(vals.get("product_id"))
        name = clean_str(vals.get("name"))
        billing = vals.get("billing_type") or ""
        rate = vals.get("rate")
        if pid:
            row = env.cr.execute("SELECT name, billing_type, default_rate FROM padcare_product WHERE id=?", (pid,)).fetchone()
            if not row:
                raise ValidationError("The selected product preset no longer exists.")
            if not name:
                name = row["name"]
            if not billing:
                billing = row["billing_type"] or "Rental"
            if rate in (None, False, ""):
                rate = float(row["default_rate"] or 0.0)
        if not billing:
            billing = "Rental"
        errs = []
        if not name:
            errs.append("Product name is required.")
        if billing not in BILLING_TYPES_PRODUCT:
            errs.append("Select a valid billing type.")
        try:
            qty = float(vals.get("qty") if vals.get("qty") not in (None, False, "") else 0)
            if qty <= 0:
                errs.append("Quantity must be greater than 0.")
        except (TypeError, ValueError):
            qty = 0
            errs.append("Quantity must be greater than 0.")
        try:
            rate_f = float(rate if rate not in (None, False, "") else 0)
            if rate_f < 0:
                errs.append("Rate cannot be negative.")
        except (TypeError, ValueError):
            rate_f = 0
            errs.append("Rate cannot be negative.")
        if errs:
            raise ValidationError("\n".join(errs))
        seq_row = env.cr.execute(
            "SELECT COALESCE(MAX(sequence),0) FROM padcare_sale_order_line WHERE order_id=?", (self.id,)).fetchone()
        line = env["padcare.sale.order.line"].sudo().create({
            "order_id": self.id, "sequence": int(seq_row[0] or 0) + 10, "product_id": pid or None,
            "name": name, "billing_type": billing, "qty": qty, "rate": rate_f,
        })
        self.sudo().recompute_totals()
        self._log_event("Product line added", "%s · %s · qty %s @ ₹%s added to the Sales Order." % (
            name, billing, _fmt_num(qty), _fmt_num(rate_f)), "info")
        return line.id

    def update_line(self, line_id, vals):
        self._ensure_editable()
        vals = dict(vals or {})
        line = self._find_line(line_id)
        clean = {}
        if "product_id" in vals:
            clean["product_id"] = to_int(vals.get("product_id"))
        for k in ("name", "billing_type", "qty", "rate"):
            if k in vals:
                clean[k] = vals[k]
        if not clean:
            return True
        line.write(clean)  # validates quantities / rate and recomputes line subtotal
        self.sudo().recompute_totals()
        fresh = self.env["padcare.sale.order.line"].sudo().browse([line.id])
        self._log_event("Product line updated", "%s updated (qty %s @ ₹%s)." % (
            fresh.name, _fmt_num(fresh.qty), _fmt_num(fresh.rate)), "info")
        return True

    def remove_line(self, line_id):
        self._ensure_editable()
        env = self.env
        line = self._find_line(line_id)
        lname = line.name
        env.cr.execute("DELETE FROM padcare_so_allocation WHERE line_id=?", (line.id,))
        env.cr.execute("DELETE FROM padcare_sale_order_line WHERE id=?", (line.id,))
        self.sudo().recompute_totals()
        self._log_event("Product line removed", "%s removed from the Sales Order." % (lname or "Unnamed product"), "warn")
        return True

    # ---- sub-site division & onboarding hand-off ----------------------------
    def _validate_allocations(self, rows):
        self.ensure_one()
        lines = list(self.line_ids)
        if not rows:
            raise ValidationError("Add sub-site allocation rows.")
        errs = []
        clean = []
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                errs.append("Allocation row %d is invalid." % (i + 1))
                continue
            line = None
            lid = to_int(row.get("line_id"))
            if lid:
                line = next((l for l in lines if l.id == lid), None)
            elif row.get("product_index") not in (None, ""):
                try:
                    idx = int(row.get("product_index"))
                except (TypeError, ValueError):
                    idx = -1
                if 0 <= idx < len(lines):
                    line = lines[idx]
            site = clean_str(row.get("site"))
            try:
                qty = float(row.get("qty"))
                if qty <= 0:
                    qty = None
            except (TypeError, ValueError):
                qty = None
            if not site:
                errs.append("Every allocation row needs a site name.")
            if qty is None:
                errs.append("Every allocation row needs a quantity greater than 0.")
            if line is None:
                errs.append("Allocation row %d: select the product line being allocated." % (i + 1))
            clean.append({"line_id": line.id if line else None, "site": site, "qty": qty})
        site_set = {r["site"] for r in clean if r["site"]}
        if len(site_set) < 2:
            errs.append("Sub-site division needs at least 2 different sites.")
        for line in lines:
            alloc_total = sum(float(r["qty"] or 0) for r in clean if r["line_id"] == line.id)
            if abs(alloc_total - float(line.qty or 0)) > 1e-6:
                errs.append('Allocation for "%s" is %s but product quantity is %s. Quantities must match exactly.' % (
                    line.name, _fmt_num(alloc_total), _fmt_num(line.qty)))
        errs = list(dict.fromkeys(errs))
        if errs:
            raise ValidationError("\n".join(errs))
        return clean

    def action_set_allocations(self, enabled=False, rows=None):
        self._ensure_editable()
        env = self.env
        if not enabled:
            env.cr.execute("DELETE FROM padcare_so_allocation WHERE order_id=?", (self.id,))
            self.sudo().write({"subsite_enabled": False})
            self._log_event("Sub-site division skipped", "Single-site order — no split required.", "good")
            return True
        clean = self._validate_allocations(rows or [])
        env.cr.execute("DELETE FROM padcare_so_allocation WHERE order_id=?", (self.id,))
        for r in clean:
            env["padcare.so.allocation"].sudo().create({
                "order_id": self.id, "line_id": r["line_id"], "site": r["site"], "qty": r["qty"],
            })
        self.sudo().write({"subsite_enabled": True})
        sites = sorted({r["site"] for r in clean})
        self._log_event("Sub-site division completed", "%d allocation row(s) across %d site(s): %s." % (
            len(clean), len(sites), ", ".join(sites)), "good")
        return True

    def action_start_onboarding(self):
        self._ensure_editable()
        env = self.env
        if self.subsite_enabled:
            rows = [{"line_id": a.line_id.id, "site": a.site, "qty": a.qty} for a in self.allocation_ids]
            self._validate_allocations(rows)
        customer = self.customer_id
        onb = env["padcare.onboarding"].create({"customer_id": customer.id, "sale_order_id": self.id})
        self.sudo().write({"state": "onboarding"})
        if customer and customer.sudo().status == "new":
            customer.sudo().write({"status": "in_progress"})
        self._log_event("Onboarding started", "Onboarding %s created; Legal stage unlocked." % onb.sudo().name, "good")
        return {
            "type": "ir.actions.act_window", "name": "Onboarding", "res_model": "padcare.onboarding",
            "res_id": onb.id, "view_mode": "form", "target": "current",
        }

    def action_open_onboarding(self):
        self.ensure_one()
        onb = self.env["padcare.onboarding"].search([("sale_order_id", "=", self.id)], order="id desc", limit=1)
        if not onb:
            raise UserError("No onboarding record exists yet for this Sales Order.")
        return {
            "type": "ir.actions.act_window", "name": "Onboarding", "res_model": "padcare.onboarding",
            "res_id": onb.id, "view_mode": "form", "target": "current",
        }

    # ---- post-onboarding order operations -----------------------------------
    def _require_order_ops_role(self, action_label):
        env = self.env
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can %s." % action_label)

    def action_create_renewal(self):
        self.ensure_one()
        env = self.env
        self._require_order_ops_role("create renewal orders")
        if self.state != "onboarded":
            raise UserError("Renewal orders can only be created for onboarded Sales Orders.")
        existing = env["padcare.renewal.order"].sudo().search(
            [("base_order_id", "=", self.id), ("state", "in", ["draft", "quoted"])], limit=1)
        if existing:
            raise UserError("An open renewal already exists for this Sales Order (%s)." % existing.name)
        ren = env["padcare.renewal.order"].create({"base_order_id": self.id})
        return {
            "type": "ir.actions.act_window", "name": "Renewal Order", "res_model": "padcare.renewal.order",
            "res_id": ren.id, "view_mode": "form", "target": "current",
        }

    def action_create_void(self):
        self.ensure_one()
        env = self.env
        self._require_order_ops_role("create void orders")
        if self.state != "submitted":
            raise UserError("Only a submitted Sales Order can be voided.")
        if self._has_onboarding():
            raise UserError("This Sales Order has an onboarding record and cannot be voided.")
        void = env["padcare.void.order"].create({"sale_order_id": self.id})
        return {
            "type": "ir.actions.act_window", "name": "Void Order", "res_model": "padcare.void.order",
            "res_id": void.id, "view_mode": "form", "target": "current",
        }

    def action_create_short_close(self):
        self.ensure_one()
        env = self.env
        self._require_order_ops_role("create short close requests")
        if self.state != "onboarded":
            raise UserError("Short close can only be requested for onboarded Sales Orders.")
        sc = env["padcare.short.close"].create({"sale_order_id": self.id})
        return {
            "type": "ir.actions.act_window", "name": "Short Close", "res_model": "padcare.short.close",
            "res_id": sc.id, "view_mode": "form", "target": "current",
        }

    # ---- Sales Order wizard (4 states) --------------------------------------
    def _normalize_so_vals(self, values):
        vals = dict(values or {})
        if vals.get("gst_rate") not in (None, False):
            vals["gst_rate"] = str(vals["gst_rate"])
        for k in ("po_number", "invoice_email", "cc_email", "place_of_supply"):
            if k in vals and vals[k] is not None and vals[k] is not False:
                vals[k] = clean_str(vals[k])
        return vals

    def _so_wizard_errors(self, vals, step, docs):
        errs = []
        if step == 0:
            po_received = vals.get("po_received", True)
            if po_received:
                if not clean_str(vals.get("po_number")):
                    errs.append("Customer PO number is required when a PO is received.")
                if not vals.get("po_date"):
                    errs.append("PO date is required when a PO is received.")
                try:
                    if not float(vals.get("po_amount") or 0) > 0:
                        errs.append("Enter a valid PO amount.")
                except (TypeError, ValueError):
                    errs.append("Enter a valid PO amount.")
            if not email_ok(vals.get("invoice_email")):
                errs.append("Enter a valid invoice confirmation email.")
            cc = clean_str(vals.get("cc_email"))
            if cc and not email_ok(cc):
                errs.append("CC email is not valid.")
            if vals.get("place_of_supply") not in STATES:
                errs.append("Select place of supply for GST details.")
            if str(vals.get("gst_rate")) not in GST_RATES:
                errs.append("Select a GST rate.")
            if not docs:
                errs.append("Upload at least one supporting document.")
            elif po_received and not any(clean_str(d.get("kind") or d.get("type")) == "PO" for d in docs if isinstance(d, dict)):
                errs.append("Attach the customer PO document.")
        elif step == 1:
            if not vals.get("contract_start"):
                errs.append("Contract start date is required.")
            try:
                if not int(to_int(vals.get("months")) or 0) > 0:
                    errs.append("Select a contract period.")
            except (TypeError, ValueError):
                errs.append("Select a contract period.")
            products = vals.get("products") or []
            if not products:
                errs.append("Add at least one product.")
            for idx, p in enumerate(products):
                if not isinstance(p, dict):
                    continue
                if not clean_str(p.get("name")):
                    errs.append("Product %d: name is required." % (idx + 1))
                try:
                    if not float(p.get("qty") or 0) > 0:
                        errs.append("Product %d: quantity must be greater than 0." % (idx + 1))
                except (TypeError, ValueError):
                    errs.append("Product %d: quantity must be greater than 0." % (idx + 1))
                try:
                    if not float(p.get("rate") if p.get("rate") not in (None, False, "") else 0) >= 0:
                        errs.append("Product %d: rate cannot be negative." % (idx + 1))
                except (TypeError, ValueError):
                    errs.append("Product %d: rate cannot be negative." % (idx + 1))
                if p.get("billing_type") and p.get("billing_type") not in BILLING_TYPES_PRODUCT:
                    errs.append("Product %d: select a valid billing type." % (idx + 1))
        elif step == 2:
            if not vals.get("verified"):
                errs.append('Tick "I have verified the Sales Order" before submitting.')
        else:
            errs.append("Unknown wizard step.")
        return errs

    @api_model
    def wizard_validate_step(self, values, step, documents=None):
        vals = self._normalize_so_vals(values)
        docs = list(documents) if documents is not None else list(vals.get("docs") or vals.get("documents") or [])
        errs = self._so_wizard_errors(vals, int(step), docs)
        if errs:
            raise ValidationError("\n".join(errs))
        return True

    @api_model
    def create_from_wizard(self, values, documents=None):
        env = self.env
        vals = self._normalize_so_vals(values)
        docs = list(documents) if documents is not None else list(vals.get("docs") or vals.get("documents") or [])
        for step in range(3):
            errs = self._so_wizard_errors(vals, step, docs)
            if errs:
                raise ValidationError("Step %d · %s\n%s" % (step + 1, SO_STEPS[step], "\n".join(errs)))
        orm.check_access(env, "padcare.sale.order", "create")
        cid = to_int(vals.get("customer_id"))
        if not cid or not self._customer_exists(cid):
            raise ValidationError("Select a valid customer for this Sales Order.")
        if not vals.get("po_received", True):
            vals["po_received"] = False
        same = {
            "customer_id": cid, "po_received": bool(vals.get("po_received", True)),
            "po_number": vals.get("po_number") or "", "po_date": vals.get("po_date") or False,
            "po_amount": float(vals.get("po_amount") or 0) if vals.get("po_received", True) else 0.0,
            "payment_terms": vals.get("payment_terms") or "Net 30",
            "invoice_email": (vals.get("invoice_email") or "").lower(),
            "cc_email": (vals.get("cc_email") or "").lower(),
            "place_of_supply": vals.get("place_of_supply"),
            "gst_rate": vals.get("gst_rate") or "18",
            "reverse_charge": bool(vals.get("reverse_charge")),
            "contract_start": vals.get("contract_start"), "months": int(to_int(vals.get("months")) or 0),
            "subsite_enabled": False, "state": "submitted", "zoho_synced": False,
        }
        so = env["padcare.sale.order"].create(same)
        for idx, p in enumerate(vals.get("products") or []):
            pid = to_int(p.get("product_id"))
            name = clean_str(p.get("name"))
            billing = p.get("billing_type") or "Rental"
            rate = float(p.get("rate") if p.get("rate") not in (None, False, "") else 0)
            if pid:
                row = env.cr.execute("SELECT name, billing_type, default_rate FROM padcare_product WHERE id=?", (pid,)).fetchone()
                if row:
                    name = name or row["name"]
                    if not p.get("billing_type"):
                        billing = row["billing_type"] or "Rental"
                    if p.get("rate") in (None, False, ""):
                        rate = float(row["default_rate"] or 0.0)
            env["padcare.sale.order.line"].sudo().create({
                "order_id": so.id, "sequence": (idx + 1) * 10, "product_id": pid,
                "name": name, "billing_type": billing, "qty": float(p.get("qty") or 0), "rate": rate,
            })
        for d in docs:
            if not isinstance(d, dict):
                continue
            kind = clean_str(d.get("kind") or d.get("type")) or "Supporting Document"
            name = clean_str(d.get("name")) or (kind.replace(" ", "_") + ".pdf")
            create_attachment(env, "padcare.sale.order", so.id, "so_doc", kind, name, d.get("datas"))
        so.sudo().recompute_totals()
        so.sudo().write({"zoho_synced": True})
        so._log_event("Sales Order submitted", "%s submitted with status %s — Sales Order created in Zoho." % (
            so.sudo().name, so.sudo().po_status), "good")
        return so.id

    # ---- documents ----------------------------------------------------------
    def add_document(self, res_field, kind, name, datas=None):
        self.ensure_one()
        env = self.env
        if res_field != "so_doc":
            raise UserError("Unsupported document type for Sales Orders.")
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can attach Sales Order documents.")
        if self.state != "submitted" or self._has_onboarding():
            raise UserError("This Sales Order is locked because onboarding has already started.")
        kind = clean_str(kind) or "Supporting Document"
        att_id = create_attachment(env, self._name, self.id, "so_doc", kind, clean_str(name) or (kind + ".pdf"), datas)
        self._log_event("SO document attached", "%s (%s) added to the Sales Order record." % (name or kind, kind), "info")
        return att_id

    def remove_document(self, attachment_id):
        self.ensure_one()
        env = self.env
        if not user_has_group(env, "padcareone.group_onboarding"):
            raise AccessError("Only the Onboarding team can remove Sales Order documents.")
        if self.state != "submitted" or self._has_onboarding():
            raise UserError("This Sales Order is locked because onboarding has already started.")
        att_id = to_int(attachment_id)
        row = env.cr.execute(
            "SELECT id, name FROM ir_attachment WHERE id=? AND res_model=? AND res_id=? AND res_field='so_doc'",
            (att_id or 0, self._name, self.id)).fetchone()
        if not row:
            raise MissingError("The document was not found on this Sales Order.")
        env.cr.execute("DELETE FROM ir_attachment WHERE id=?", (row["id"],))
        self._log_event("SO document removed", "%s removed from the Sales Order record." % row["name"], "warn")
        return True
