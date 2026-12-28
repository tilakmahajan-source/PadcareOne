"""Onboarding workflow: padcare.onboarding and padcare.exception."""
import json

from .. import orm
from ..errors import AccessError, MissingError, UserError, ValidationError
from ..orm import (
    BaseModel, Boolean, Char, Date, Datetime, Integer, JsonList, Many2one, Selection, Text,
    VirtualField, api_model, now_str, user_has_group,
)
from .base import attachment_rows, create_attachment
from .mail import MailThreadMixin
from .padcare_common import (
    BILLING_TYPES, INSTALLATION_PLANS, INVOICE_READINESS, ONBOARDING_MODES, SUBMISSION_TYPES, TAT_OPTIONS,
    calc_end, clean_str, email_ok, get_sites, gstin_ok, next_code, pan_from_gstin, pan_ok, sel, to_int,
)

STAGES = ["legal", "cs", "finance", "done"]
STAGE_LABELS = {"legal": "Legal", "cs": "CS Team", "finance": "Finance Team", "done": "Completed"}
STAGE_TEAM = {"legal": "Legal team", "cs": "CS team", "finance": "Finance team"}

LEGAL_EDITABLE = [
    "legal_agreement_mode", "legal_existing_agreement_id", "legal_amendment_scope", "legal_new_agreement_title",
    "legal_contract_start", "legal_contract_end", "legal_poc_name", "legal_poc_email", "legal_execution_date",
    "legal_sites", "legal_tat", "legal_remarks",
]
CS_EDITABLE = [
    "cs_customer_verified", "cs_onboarding_poc_verified", "cs_kam_name", "cs_kam_email", "cs_finance_poc_name",
    "cs_finance_poc_email", "cs_finance_poc_verified", "cs_submission_type", "cs_billing_type", "cs_invoice_email",
    "cs_site_poc_name", "cs_site_poc_phone", "cs_site_details", "cs_installation_plan", "cs_onboarding_date", "cs_onboarding_mode",
    "cs_service_requirements", "cs_custom_requirements", "cs_review_confirmed", "cs_tat", "cs_notes",
]
FIN_EDITABLE = [
    "fin_initial_pocs_verified", "fin_finance_poc_name", "fin_finance_poc_email", "fin_billing_verified", "fin_gstin",
    "fin_pan", "fin_invoice_readiness", "fin_tax_remarks", "fin_tat", "fin_remarks",
]
LEGAL_FIELDS = set(LEGAL_EDITABLE)
CS_FIELDS = set(CS_EDITABLE)
FIN_FIELDS = set(FIN_EDITABLE)
SYSTEM_FIELDS = set([
    "name", "customer_id", "sale_order_id", "stage", "legal_agreement_id",
    "legal_approved", "legal_approved_by_id", "legal_approved_on", "zoho_agreement_synced",
    "cs_proof_uploaded", "cs_approved", "cs_approved_by_id", "cs_approved_on", "zoho_cs_synced",
    "fin_invoice_doc_uploaded", "fin_gst_cert_uploaded", "fin_pan_uploaded",
    "fin_approved", "fin_approved_by_id", "fin_approved_on", "zoho_finance_synced",
    "zoho_completion_synced", "completed_on",
])
ONB_TRACK = ["stage"] + LEGAL_EDITABLE + CS_EDITABLE + FIN_EDITABLE

STR_FIELDS = [
    "legal_amendment_scope", "legal_new_agreement_title", "legal_poc_name", "legal_poc_email", "legal_remarks",
    "cs_kam_name", "cs_kam_email", "cs_finance_poc_name", "cs_finance_poc_email", "cs_invoice_email",
    "cs_site_poc_name", "cs_site_poc_phone", "cs_service_requirements", "cs_custom_requirements", "cs_notes",
    "fin_finance_poc_name", "fin_finance_poc_email", "fin_gstin", "fin_pan", "fin_tax_remarks", "fin_remarks",
]
EMAIL_FIELDS = {
    "legal_poc_email": "Enter a valid Legal POC email.",
    "cs_kam_email": "Enter a valid KAM email.",
    "cs_finance_poc_email": "Enter a valid Finance POC email.",
    "cs_invoice_email": "Enter a valid invoice email.",
    "fin_finance_poc_email": "Enter a valid Finance POC email.",
}
# res_field -> (stage, flag, single allowed)
DOC_FIELDS = {
    "legal_doc": ("legal", None, False),
    "cs_proof": ("cs", "cs_proof_uploaded", False),
    "fin_invoice_doc": ("finance", "fin_invoice_doc_uploaded", False),
    "fin_gst_doc": ("finance", "fin_gst_cert_uploaded", False),
    "fin_pan_doc": ("finance", "fin_pan_uploaded", False),
}
DOC_VIRTUAL = {
    "legal_doc_ids": "legal_doc", "cs_proof_doc_ids": "cs_proof", "fin_invoice_doc_ids": "fin_invoice_doc",
    "fin_gst_doc_ids": "fin_gst_doc", "fin_pan_doc_ids": "fin_pan_doc",
}


def _fmt_dt(v):
    return (str(v).replace(" ", "T")[:19]) if v else ""


def _doc_fn(res_field):
    def fn(self):
        return attachment_rows(self.env, "padcare.onboarding", self.id, res_field) if self.id else []
    return fn


def _available_sites(self):
    if not self.id:
        return []
    env = self.env
    cust = env["padcare.customer"].sudo().browse([self.customer_id.id]) if self.customer_id else None
    so = env["padcare.sale.order"].sudo().browse([self.sale_order_id.id]) if self.sale_order_id else None
    return get_sites(cust, so)


def _exception_for(stage):
    def fn(self):
        out = {"id": False, "status": "none", "reason": "", "requested_by": "", "requested_at": "",
               "decided_by": "", "decided_at": "", "ceo_remark": ""}
        if not self.id:
            return out
        row = self.env.cr.execute(
            "SELECT e.id, e.status, e.reason, e.requested_at, e.decided_at, e.ceo_remark, "
            "ru.name AS requested_by, du.name AS decided_by FROM padcare_exception e "
            "LEFT JOIN res_users ru ON ru.id=e.requested_by_id LEFT JOIN res_users du ON du.id=e.decided_by_id "
            "WHERE e.onboarding_id=? AND e.stage=? ORDER BY e.id DESC LIMIT 1", (self.id, stage)).fetchone()
        if row:
            out.update({
                "id": row["id"], "status": row["status"] or "none", "reason": row["reason"] or "",
                "requested_by": row["requested_by"] or "", "requested_at": _fmt_dt(row["requested_at"]),
                "decided_by": row["decided_by"] or "", "decided_at": _fmt_dt(row["decided_at"]),
                "ceo_remark": row["ceo_remark"] or "",
            })
        return out
    return fn


class PadcareOnboarding(MailThreadMixin, BaseModel):
    _name = "padcare.onboarding"
    _description = "Onboarding"
    _rec_name = "name"
    _order = "id desc"
    _inherit = ["mail.thread"]
    _unique_fields = ["name"]
    _track = ONB_TRACK

    name = Char("Onboarding Reference", readonly=True)
    customer_id = Many2one("padcare.customer", string="Customer", required=True)
    sale_order_id = Many2one("padcare.sale.order", string="Sales Order", required=True)
    stage = Selection([("legal", "Legal"), ("cs", "CS Team"), ("finance", "Finance Team"), ("done", "Completed")],
                      string="Stage", default="legal", readonly=True)

    # ---- Legal stage -------------------------------------------------------
    legal_agreement_mode = Selection(
        [("existing", "Include in existing scope"), ("amendment", "Add amendment"), ("new", "Create new agreement")],
        string="Agreement Path")
    legal_existing_agreement_id = Many2one("padcare.agreement", string="Existing Agreement")
    legal_amendment_scope = Text("Amendment Scope")
    legal_new_agreement_title = Char("New Agreement Title")
    legal_agreement_id = Many2one("padcare.agreement", string="Linked Agreement", readonly=True)
    legal_contract_start = Date("Contract Start Date")
    legal_contract_end = Date("Contract End Date")
    legal_poc_name = Char("Legal POC Name")
    legal_poc_email = Char("Legal POC Email")
    legal_execution_date = Date("Agreement Execution Date")
    legal_sites = JsonList("Applicable Sites", default=list)
    legal_tat = Selection(sel(TAT_OPTIONS), string="Legal TAT")
    legal_remarks = Text("Legal Remarks")
    legal_approved = Boolean("Legal Approved", default=False, readonly=True)
    legal_approved_by_id = Many2one("res.users", string="Legal Approved By", readonly=True)
    legal_approved_on = Datetime("Legal Approved On", readonly=True)
    zoho_agreement_synced = Boolean("Agreement Synced to Zoho", default=False, readonly=True)

    # ---- CS stage ----------------------------------------------------------
    cs_customer_verified = Boolean("Customer Master Verified", default=False)
    cs_onboarding_poc_verified = Boolean("Onboarding POC Verified", default=False)
    cs_kam_name = Char("KAM POC Name")
    cs_kam_email = Char("KAM POC Email")
    cs_finance_poc_name = Char("Finance POC Name")
    cs_finance_poc_email = Char("Finance POC Email")
    cs_finance_poc_verified = Boolean("Finance POC Verified", default=False)
    cs_submission_type = Selection([("Soft_Copy_Portal", "Soft Copy — Portal"), ("Hard_Copy_Ops", "Hard Copy — Ops")],
                                   string="Submission Type", default="Soft_Copy_Portal")
    cs_billing_type = Selection(sel(BILLING_TYPES), string="Billing Type", default="Monthly")
    cs_invoice_email = Char("Invoice Email")
    cs_site_poc_name = Char("Client Site POC Name")
    cs_site_poc_phone = Char("Client Site POC Phone")
    cs_site_details = JsonList("Site-wise Installation Details", default=list)
    cs_installation_plan = Selection(sel(INSTALLATION_PLANS), string="Installation Plan", default="Standard installation")
    cs_onboarding_date = Date("Client Onboarding Date")
    cs_onboarding_mode = Selection(sel(ONBOARDING_MODES), string="Onboarding Mode", default="On-site")
    cs_proof_uploaded = Boolean("Proof of Onboarding Attached", default=False, readonly=True)
    cs_service_requirements = Text("Client-specific Service Requirements")
    cs_custom_requirements = Text("Custom Product Requirements")
    cs_review_confirmed = Boolean("Sales Order Review Confirmed", default=False)
    cs_tat = Selection(sel(TAT_OPTIONS), string="CS TAT")
    cs_notes = Text("CS Notes")
    cs_approved = Boolean("CS Approved", default=False, readonly=True)
    cs_approved_by_id = Many2one("res.users", string="CS Approved By", readonly=True)
    cs_approved_on = Datetime("CS Approved On", readonly=True)
    zoho_cs_synced = Boolean("CS Synced to Zoho", default=False, readonly=True)

    # ---- Finance stage -----------------------------------------------------
    fin_initial_pocs_verified = Boolean("Initial POCs Verified", default=False)
    fin_finance_poc_name = Char("Finance POC Name")
    fin_finance_poc_email = Char("Finance POC Email")
    fin_billing_verified = Boolean("Billing Verification Verified", default=False)
    fin_invoice_doc_uploaded = Boolean("Invoice Submission Doc Attached", default=False, readonly=True)
    fin_gstin = Char("GSTIN")
    fin_pan = Char("PAN")
    fin_gst_cert_uploaded = Boolean("GST Certificate Uploaded", default=False, readonly=True)
    fin_pan_uploaded = Boolean("PAN Details Uploaded", default=False, readonly=True)
    fin_invoice_readiness = Selection(sel(INVOICE_READINESS), string="Invoice Readiness", default="Ready for invoicing")
    fin_tax_remarks = Text("Tax Compliance Remarks")
    fin_tat = Selection(sel(TAT_OPTIONS), string="Finance TAT")
    fin_remarks = Text("Finance Remarks")
    fin_approved = Boolean("Finance Approved", default=False, readonly=True)
    fin_approved_by_id = Many2one("res.users", string="Finance Approved By", readonly=True)
    fin_approved_on = Datetime("Finance Approved On", readonly=True)
    zoho_finance_synced = Boolean("Finance Synced to Zoho", default=False, readonly=True)
    zoho_completion_synced = Boolean("Completion Synced to Zoho", default=False, readonly=True)
    completed_on = Datetime("Completed On", readonly=True)

    # ---- virtual fields ----------------------------------------------------
    available_sites = VirtualField("Available Sites", "json", _available_sites)
    legal_exception = VirtualField("Legal Exception", "json", _exception_for("legal"))
    cs_exception = VirtualField("CS Exception", "json", _exception_for("cs"))
    fin_exception = VirtualField("Finance Exception", "json", _exception_for("finance"))
    legal_doc_ids = VirtualField("Legal Documents", "json", _doc_fn("legal_doc"))
    cs_proof_doc_ids = VirtualField("Proof of Onboarding", "json", _doc_fn("cs_proof"))
    fin_invoice_doc_ids = VirtualField("Invoice Submission Documents", "json", _doc_fn("fin_invoice_doc"))
    fin_gst_doc_ids = VirtualField("GST Certificates", "json", _doc_fn("fin_gst_doc"))
    fin_pan_doc_ids = VirtualField("PAN Documents", "json", _doc_fn("fin_pan_doc"))

    def _display_name(self):
        cust = ""
        try:
            if self.id and self.customer_id:
                cust = self.customer_id.sudo().name
        except Exception:
            cust = ""
        base = self.name or ("Onboarding #%s" % self.id)
        return "%s — %s" % (base, cust) if cust else base

    # ------------------------------------------------------------------ normalise / defaults
    def _clean_sites(self, value):
        if value in (None, False, ""):
            return []
        if isinstance(value, str):
            s = value.strip()
            if not s:
                return []
            try:
                parsed = json.loads(s)
                value = parsed if isinstance(parsed, list) else [parsed]
            except Exception:
                value = s.split(",")
        if not isinstance(value, (list, tuple)):
            raise ValidationError("Applicable sites must be a list of site names.")
        out = []
        for v in value:
            name = clean_str(v)
            if name and name not in out:
                out.append(name)
        return out

    def _clean_site_details(self, value):
        """Normalise the per-site installation / POC rows to a clean list of dicts."""
        if value in (None, False, ""):
            return []
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except Exception:
                value = []
        if isinstance(value, dict):
            value = [value]
        if not isinstance(value, (list, tuple)):
            raise ValidationError("Site-wise installation details must be a list of site rows.")
        out = []
        for row in value:
            if not isinstance(row, dict):
                continue
            site = clean_str(row.get("site"))
            if not site:
                continue
            clean = {
                "site": site,
                "installation_detail": clean_str(row.get("installation_detail")),
                "poc_name": clean_str(row.get("poc_name")),
                "poc_phone": clean_str(row.get("poc_phone")),
            }
            existing = next((r for r in out if r["site"] == site), None)
            if existing:
                existing.update(clean)
            else:
                out.append(clean)
        return out

    def _normalize(self, vals):
        vals = dict(vals)
        for k in STR_FIELDS:
            if k in vals and vals[k] is not None and vals[k] is not False:
                vals[k] = str(vals[k]).strip()
        for k in ("fin_gstin", "fin_pan"):
            if isinstance(vals.get(k), str):
                vals[k] = vals[k].upper()
        for k in EMAIL_FIELDS:
            if isinstance(vals.get(k), str):
                vals[k] = vals[k].lower()
        if "legal_sites" in vals:
            vals["legal_sites"] = self._clean_sites(vals.get("legal_sites"))
        if "cs_site_details" in vals:
            vals["cs_site_details"] = self._clean_site_details(vals.get("cs_site_details"))
        return vals

    def _validate_formats(self, vals):
        errs = []
        for fname, msg in EMAIL_FIELDS.items():
            if fname in vals:
                v = clean_str(vals.get(fname))
                if v and not email_ok(v):
                    errs.append(msg)
        for row in (vals.get("cs_site_details") or []) if "cs_site_details" in vals else []:
            phone = clean_str(row.get("poc_phone"))
            if phone and sum(1 for ch in phone if ch.isdigit()) < 10:
                errs.append("Enter a valid 10-digit phone for the client site POC (%s)." % (row.get("site") or "site"))
        if "fin_gstin" in vals:
            v = clean_str(vals.get("fin_gstin")).upper()
            if v and not gstin_ok(v):
                errs.append("Enter a valid 15-character GSTIN (e.g. 27AABCN1234F1Z5).")
        if "fin_pan" in vals:
            v = clean_str(vals.get("fin_pan")).upper()
            if v and not pan_ok(v):
                errs.append("Enter a valid PAN (e.g. AABCN1234F).")
        if errs:
            raise ValidationError("\n".join(errs))

    def _prepare_create_vals(self, vals):
        env = self.env
        vals = self._normalize(dict(vals))
        cid = to_int(vals.get("customer_id"))
        soid = to_int(vals.get("sale_order_id"))
        if not cid or not soid:
            raise ValidationError("A customer and a Sales Order are required to start onboarding.")
        cust = env["padcare.customer"].sudo().browse([cid])
        so = env["padcare.sale.order"].sudo().browse([soid])
        try:
            c = cust.read(["site_name", "poc_name", "poc_email", "site_poc_name", "site_poc_phone", "gst_billing"])[0]
            s = so.read(["contract_start", "contract_end", "invoice_email"])[0]
        except (MissingError, IndexError):
            raise ValidationError("The customer or Sales Order for this onboarding no longer exists.")
        defaults = {
            "legal_contract_start": s["contract_start"] or False,
            "legal_contract_end": s["contract_end"] or (calc_end(s["contract_start"], so.months) or False),
            "legal_poc_name": c["poc_name"], "legal_poc_email": c["poc_email"],
            "legal_sites": get_sites(cust, so),
            "cs_invoice_email": s["invoice_email"],
            "cs_site_poc_name": c["site_poc_name"], "cs_site_poc_phone": c["site_poc_phone"],
            "cs_finance_poc_name": "Neha Kulkarni", "cs_finance_poc_email": "neha.kulkarni@padcareone.example",
            "fin_finance_poc_name": "Neha Kulkarni", "fin_finance_poc_email": "neha.kulkarni@padcareone.example",
            "fin_gstin": (c["gst_billing"] or "").upper(), "fin_pan": pan_from_gstin(c["gst_billing"]),
        }
        for k, v in defaults.items():
            if not vals.get(k) and v:
                vals[k] = v
        if not vals.get("name"):
            vals["name"] = next_code(env, "padcare.onboarding")
        vals["stage"] = "legal"
        for f in ("legal_approved", "cs_approved", "fin_approved", "zoho_agreement_synced", "zoho_cs_synced",
                  "zoho_finance_synced", "zoho_completion_synced", "cs_proof_uploaded", "fin_invoice_doc_uploaded",
                  "fin_gst_cert_uploaded", "fin_pan_uploaded"):
            vals[f] = False
        for f in ("legal_approved_by_id", "cs_approved_by_id", "fin_approved_by_id", "legal_agreement_id", "completed_on"):
            vals[f] = None
        return vals

    # ------------------------------------------------------------------ field guards
    def _has_stage_role(self, env, stage):
        code = {"legal": "padcareone.group_legal", "cs": "padcareone.group_cs", "finance": "padcareone.group_finance"}[stage]
        return user_has_group(env, "padcareone.group_onboarding") or user_has_group(env, code)

    def _stage_unlocked(self, stage):
        if self.stage == "done":
            return False
        if stage == "legal":
            return self.stage == "legal" and not self.legal_approved
        if stage == "cs":
            return self.stage == "cs" and self.legal_approved and not self.cs_approved
        if stage == "finance":
            return self.stage == "finance" and self.cs_approved and not self.fin_approved
        return False

    def _check_write(self, vals):
        env = self.env
        keys = set(vals.keys())
        if self.stage == "done":
            raise UserError("This onboarding is complete and can no longer be edited.")
        sys_hit = sorted(k for k in keys if k in SYSTEM_FIELDS)
        if sys_hit:
            raise AccessError("Field '%s' is system-managed and cannot be edited directly." % sys_hit[0])
        for stage, fields in (("legal", LEGAL_FIELDS), ("cs", CS_FIELDS), ("finance", FIN_FIELDS)):
            if not (keys & fields):
                continue
            if not self._has_stage_role(env, stage):
                raise AccessError("Your role cannot edit %s stage fields." % STAGE_LABELS[stage])
            if not self._stage_unlocked(stage):
                raise UserError("The %s stage is locked." % STAGE_LABELS[stage])

    def _prepare_vals(self, vals):
        vals = self._normalize(dict(vals))
        self._validate_formats(vals)
        if "legal_sites" in vals and self._ids:
            sites = vals.get("legal_sites") or []
            if not sites:
                raise ValidationError("At least one applicable site must stay checked for Legal.")
            avail = _available_sites(self)
            bad = [s for s in sites if s not in avail]
            if bad:
                raise ValidationError("These sites are not applicable to this customer: %s." % ", ".join(bad))
        if "cs_site_details" in vals and self._ids:
            avail = _available_sites(self)
            if avail:
                bad = [r["site"] for r in (vals.get("cs_site_details") or []) if r["site"] not in avail]
                if bad:
                    raise ValidationError("These sites are not applicable to this customer: %s." % ", ".join(bad))
        return vals

    # ------------------------------------------------------------------ exceptions helpers
    def _latest_exception(self, stage):
        self.ensure_one()
        return self.env.cr.execute(
            "SELECT * FROM padcare_exception WHERE onboarding_id=? AND stage=? ORDER BY id DESC LIMIT 1",
            (self.id, stage)).fetchone()

    def _exc_status(self, stage):
        """Effective exception status for validations: pending / approved or none."""
        row = self._latest_exception(stage)
        if not row:
            return "none"
        st = row["status"] or "none"
        return st if st in ("pending", "approved") else "none"

    def _agreement_exists(self, rec):
        aid = rec.id
        return bool(aid and self.env.cr.execute("SELECT 1 FROM padcare_agreement WHERE id=?", (aid,)).fetchone())

    # ------------------------------------------------------------------ checklists
    def _legal_errors(self, ov=None):
        self.ensure_one()
        L = self.sudo()
        env = self.env
        ov = ov or {}

        def g(name):
            return ov[name] if name in ov else getattr(L, name)

        mode = g("legal_agreement_mode")
        existing_ok = self._agreement_exists(g("legal_existing_agreement_id"))
        if self._exc_status("legal") == "approved":
            crit = []
            if not mode:
                crit.append("Choose an agreement path (required even under a CEO exception).")
            elif mode == "existing" and not existing_ok:
                crit.append("Select the existing agreement.")
            elif mode == "amendment" and not clean_str(g("legal_amendment_scope")):
                crit.append("Describe the amendment scope.")
            elif mode == "new" and not clean_str(g("legal_new_agreement_title")):
                crit.append("Enter the new agreement title.")
            return crit
        e = []
        if not mode:
            e.append("Choose an agreement path: Include in existing scope / Add amendment / Create new agreement.")
        elif mode == "existing" and not existing_ok:
            e.append("Select the existing agreement to include this customer in scope.")
        elif mode == "amendment" and not clean_str(g("legal_amendment_scope")):
            e.append("Describe the amendment scope.")
        elif mode == "new" and not clean_str(g("legal_new_agreement_title")):
            e.append("Enter the new agreement title.")
        cstart = g("legal_contract_start")
        cend = g("legal_contract_end")
        if not cstart or not cend:
            e.append("Verify the contract period (start and end date).")
        elif str(cend)[:10] < str(cstart)[:10]:
            e.append("Contract end date cannot be before the contract start date.")
        if not clean_str(g("legal_poc_name")) or not email_ok(g("legal_poc_email")):
            e.append("Add valid Legal POC details (name + email).")
        if not g("legal_execution_date"):
            e.append("Add the agreement execution date.")
        sites = [clean_str(s) for s in (g("legal_sites") or []) if clean_str(s)]
        avail = _available_sites(L)
        if not sites:
            e.append("Check at least one applicable site.")
        elif avail and any(s not in avail for s in sites):
            e.append("Selected applicable sites must be chosen from this customer's sites (%s)." % ", ".join(avail))
        if not attachment_rows(env, "padcare.onboarding", self.id, "legal_doc"):
            e.append("Upload at least one relevant legal document.")
        if not g("legal_tat"):
            e.append("Select the TAT.")
        return e

    def _site_poc_gaps(self, C, ov=None):
        """Return per-site POC gaps from cs_site_details (None when the legacy single POC applies)."""
        g = lambda name: ov[name] if ov and name in ov else getattr(C, name)
        details = [d for d in (g("cs_site_details") or []) if isinstance(d, dict) and clean_str(d.get("site"))]
        if not details:
            return None
        sites = [clean_str(s) for s in (g("legal_sites") or []) if clean_str(s)] or _available_sites(C)
        by_site = {clean_str(d.get("site")): d for d in details}
        gaps = []
        for s in sites:
            row = by_site.get(s) or {}
            if not clean_str(row.get("poc_name")) or not clean_str(row.get("poc_phone")):
                gaps.append(s)
        return gaps

    def _cs_errors(self, ov=None):
        self.ensure_one()
        C = self.sudo()
        ov = ov or {}

        def g(name):
            return ov[name] if name in ov else getattr(C, name)

        crit = []
        if not clean_str(g("cs_finance_poc_name")) or not email_ok(g("cs_finance_poc_email")):
            crit.append("Finance POC must be added (name + valid email) — hard gate before moving ahead.")
        if not g("cs_finance_poc_verified"):
            crit.append("Finance POC must be verified before moving ahead — hard gate.")
        if self._exc_status("cs") == "approved":
            return crit
        e = []
        if not g("cs_customer_verified"):
            e.append("Verify the customer master details.")
        if not g("cs_onboarding_poc_verified"):
            e.append("Verify the onboarding POC.")
        if not clean_str(g("cs_kam_name")) or not email_ok(g("cs_kam_email")):
            e.append("Add the KAM POC (name + valid email).")
        if not clean_str(g("cs_finance_poc_name")) or not email_ok(g("cs_finance_poc_email")):
            e.append("Add the Finance POC (name + valid email).")
        if not g("cs_finance_poc_verified"):
            e.append("Finance POC must be verified before moving ahead.")
        if not g("cs_submission_type") or not g("cs_billing_type"):
            e.append("Set invoice preferences (submission type + billing type).")
        if clean_str(g("cs_invoice_email")) and not email_ok(g("cs_invoice_email")):
            e.append("Enter a valid invoice email.")
        gaps = self._site_poc_gaps(C, ov)
        if gaps is None:
            if not clean_str(g("cs_site_poc_name")) or not clean_str(g("cs_site_poc_phone")):
                e.append("Add the client site POC (name + phone) for site-wise installation.")
        elif gaps:
            e.append("Add the client site POC (name + phone) for: %s." % ", ".join(gaps))
        if not g("cs_onboarding_date"):
            e.append("Enter the client onboarding date.")
        if not g("cs_proof_uploaded") or not attachment_rows(self.env, "padcare.onboarding", self.id, "cs_proof"):
            e.append("Attach proof of onboarding.")
        if not clean_str(g("cs_service_requirements")):
            e.append("Fill client-specific service requirements.")
        if not g("cs_review_confirmed"):
            e.append("Review and confirm the SO before hand-off.")
        if not g("cs_tat"):
            e.append("Verify the TAT.")
        return e

    def _fin_errors(self, ov=None):
        self.ensure_one()
        F = self.sudo()
        ov = ov or {}

        def g(name):
            return ov[name] if name in ov else getattr(F, name)

        if self._exc_status("finance") == "approved":
            crit = []
            if not clean_str(g("fin_finance_poc_name")) or not email_ok(g("fin_finance_poc_email")):
                crit.append("Finance POC details are required.")
            if not gstin_ok(g("fin_gstin")):
                crit.append("A valid GSTIN is required in tax compliance.")
            if not pan_ok(g("fin_pan")):
                crit.append("A valid PAN is required in tax compliance.")
            if not g("fin_invoice_readiness"):
                crit.append("Select invoice readiness.")
            return crit
        e = []
        if not g("fin_initial_pocs_verified"):
            e.append("Verify the initial POCs.")
        if not clean_str(g("fin_finance_poc_name")) or not email_ok(g("fin_finance_poc_email")):
            e.append("Fill Finance POC details (name + valid email).")
        if not g("fin_billing_verified"):
            e.append("Verify the billing verification details.")
        if not g("fin_invoice_doc_uploaded") or not attachment_rows(self.env, "padcare.onboarding", self.id, "fin_invoice_doc"):
            e.append("Attach the document for invoice submission.")
        if not gstin_ok(g("fin_gstin")):
            e.append("Enter a valid GSTIN in tax compliance.")
        if not pan_ok(g("fin_pan")):
            e.append("Enter a valid PAN (e.g. AABCN1234F).")
        if not g("fin_gst_cert_uploaded") or not attachment_rows(self.env, "padcare.onboarding", self.id, "fin_gst_doc"):
            e.append("Upload the GST certificate.")
        if not g("fin_pan_uploaded") or not attachment_rows(self.env, "padcare.onboarding", self.id, "fin_pan_doc"):
            e.append("Upload the PAN details.")
        if not g("fin_invoice_readiness"):
            e.append("Select invoice readiness.")
        if not g("fin_tat"):
            e.append("Verify the TAT.")
        return e

    def _checklist_overrides(self, vals):
        """Filter and normalise partial form values passed for a live checklist preview."""
        out = {}
        if not isinstance(vals, dict):
            return out
        allowed = set(LEGAL_EDITABLE) | set(CS_EDITABLE) | set(FIN_EDITABLE)
        for k in allowed:
            if k not in vals:
                continue
            v = vals[k]
            if k == "legal_existing_agreement_id":
                if isinstance(v, (list, tuple)):
                    v = v[0] if v else None
                elif isinstance(v, dict):
                    v = v.get("id")
                try:
                    v = int(v) if v else None
                except (TypeError, ValueError):
                    v = None
            elif k == "legal_sites":
                v = self._clean_sites(v)
            elif k == "cs_site_details":
                v = self._clean_site_details(v)
            out[k] = v
        return out

    def get_checklists(self, vals=None):
        """Live checklist payload for the onboarding form UI.

        When ``vals`` is supplied the checklist is evaluated against those (possibly
        unsaved) form values so the UI can preview requirements while the user types.
        """
        self.ensure_one()
        ov = self._checklist_overrides(vals)
        return {
            "errors": {"legal": self._legal_errors(ov), "cs": self._cs_errors(ov), "finance": self._fin_errors(ov)},
            "waived": {s: self._exc_status(s) == "approved" for s in ("legal", "cs", "finance")},
            "stage": self.sudo().stage,
            "preview": bool(ov),
        }

    # ------------------------------------------------------------------ approvals
    def action_approve(self, stage=None):
        self.ensure_one()
        env = self.env
        L = self.sudo()
        if L.stage == "done":
            raise UserError("This onboarding is already complete.")
        stage = (stage or L.stage or "").strip().lower()
        if stage not in ("legal", "cs", "finance"):
            raise UserError("Unknown onboarding stage: %r" % stage)
        if stage != L.stage:
            raise UserError("The %s stage is locked. Only the active stage (%s) can be approved." % (
                STAGE_LABELS.get(stage, stage), STAGE_LABELS.get(L.stage, L.stage)))
        if not self._has_stage_role(env, stage):
            raise AccessError("Only the Onboarding team or the %s can approve the %s stage." % (
                STAGE_TEAM[stage], STAGE_LABELS[stage]))
        exc = self._latest_exception(stage)
        if exc and exc["status"] == "pending":
            raise UserError(
                "An exception request for the %s stage is pending with the CEO. Wait for the CEO's decision "
                "or withdraw the request before approving." % STAGE_LABELS[stage])
        errors = self._legal_errors() if stage == "legal" else self._cs_errors() if stage == "cs" else self._fin_errors()
        if errors:
            raise ValidationError("\n".join(errors))
        now = now_str()
        exc_approved = bool(exc and exc["status"] == "approved")
        if stage == "legal":
            return self._approve_legal(L, now, exc_approved)
        if stage == "cs":
            return self._approve_cs(L, now)
        return self._approve_finance(L, now)

    def _approve_legal(self, L, now, exc_approved):
        env = self.env
        customer = env["padcare.customer"].sudo().browse([L.customer_id.id])
        mode = L.legal_agreement_mode
        agreement = None
        extra_log = None
        if mode == "existing":
            agreement = env["padcare.agreement"].sudo().browse([L.legal_existing_agreement_id.id])
            extra_log = ("Existing agreement linked",
                         "%s added to the scope of %s." % (customer.name, agreement.sudo().display_name))
        elif mode == "amendment":
            base = None
            if L.legal_existing_agreement_id.id:
                cand = env["padcare.agreement"].sudo().browse([L.legal_existing_agreement_id.id]).exists()
                base = cand if cand else None
            if not base:
                cand = env["padcare.agreement"].sudo().search(
                    [("customer_id", "=", customer.id), ("agreement_type", "=", "master")], order="id desc", limit=1)
                if not cand:
                    cand = env["padcare.agreement"].sudo().search([("agreement_type", "=", "master")], order="id desc", limit=1)
                base = cand if cand else None
            code = env["padcare.agreement"].generate_amendment_code(env)
            base_code = base.sudo().code if base else ""
            title = "Amendment to %s" % (base_code or customer.name)
            agreement = env["padcare.agreement"].sudo().create({
                "code": code, "name": title, "customer_id": customer.id, "agreement_type": "amendment",
                "base_agreement_id": base.id if base else None, "scope": clean_str(L.legal_amendment_scope),
                "start_date": L.legal_contract_start or False, "end_date": L.legal_contract_end or False,
                "state": "active", "signed_on": L.legal_execution_date or False, "onboarding_id": self.id,
            })
            extra_log = ("Agreement amendment generated",
                         "%s — %s%s for %s." % (code, title, (" (base %s)" % base_code) if base_code else "", customer.name))
        else:
            code = env["padcare.agreement"].generate_new_code(env, customer)
            title = clean_str(L.legal_new_agreement_title)
            agreement = env["padcare.agreement"].sudo().create({
                "code": code, "name": title, "customer_id": customer.id, "agreement_type": "master",
                "scope": "", "start_date": L.legal_contract_start or False,
                "end_date": L.legal_contract_end or False, "state": "active",
                "signed_on": L.legal_execution_date or False, "onboarding_id": self.id,
            })
            extra_log = ("New agreement generated", "%s — %s for %s." % (code, title, customer.name))
        L.write({
            "legal_agreement_id": agreement.id, "legal_approved": True, "legal_approved_by_id": env.uid,
            "legal_approved_on": now, "zoho_agreement_synced": True, "stage": "cs",
        })
        detail = "Agreement path: %s%s. Customer details synced to Zoho." % (
            mode, " (CEO exception approved)" if exc_approved else "")
        L._log_event("Legal approved", detail, "good")
        if extra_log:
            L._log_event(extra_log[0], extra_log[1], "good")
        return {
            "ok": True, "stage": "cs", "agreement_id": agreement.id,
            "agreement_code": agreement.sudo().code, "agreement_name": agreement.sudo().display_name,
        }

    def _approve_cs(self, L, now):
        env = self.env
        customer = env["padcare.customer"].sudo().browse([L.customer_id.id])
        so = env["padcare.sale.order"].sudo().browse([L.sale_order_id.id])
        L.write({
            "cs_approved": True, "cs_approved_by_id": env.uid, "cs_approved_on": now,
            "zoho_cs_synced": True, "stage": "finance",
        })
        L._log_event("CS stage approved", "Onboarding verified for %s; Sales Order %s confirmed in Zoho." % (
            customer.name, so.name), "good")
        return {"ok": True, "stage": "finance"}

    def _approve_finance(self, L, now):
        env = self.env
        customer = env["padcare.customer"].sudo().browse([L.customer_id.id])
        so = env["padcare.sale.order"].sudo().browse([L.sale_order_id.id])
        L.write({
            "fin_approved": True, "fin_approved_by_id": env.uid, "fin_approved_on": now,
            "zoho_finance_synced": True, "zoho_completion_synced": True, "completed_on": now, "stage": "done",
        })
        customer.write({"status": "onboarded"})
        so.write({"state": "onboarded"})
        L._log_event("Finance approved", "Billing & tax compliance verified. Customer successfully onboarded.", "good")
        L._log_event("Customer onboarded",
                     "%s completed onboarding; status visible on the RHS / Completions tab." % customer.name, "good")
        return {"ok": True, "stage": "done", "completed_on": now}

    # ------------------------------------------------------------------ CEO exceptions
    def action_request_exception(self, stage, reason):
        self.ensure_one()
        env = self.env
        L = self.sudo()
        if L.stage == "done":
            raise UserError("This onboarding is already complete.")
        stage = (stage or "").strip().lower()
        if stage not in ("legal", "cs", "finance"):
            raise UserError("Exceptions can only be requested for the Legal, CS or Finance stage.")
        if stage != L.stage:
            raise UserError("Exceptions can only be requested for the active stage (%s)." % STAGE_LABELS.get(L.stage, L.stage))
        if not self._has_stage_role(env, stage):
            raise AccessError("Only the Onboarding team or the %s can request a %s exception." % (
                STAGE_TEAM[stage], STAGE_LABELS[stage]))
        reason = clean_str(reason)
        if len(reason) < 5:
            raise ValidationError("Describe the exception reason (at least 5 characters) before sending it to the CEO.")
        latest = self._latest_exception(stage)
        if latest and latest["status"] == "pending":
            raise UserError("An exception request for the %s stage is already pending with the CEO." % STAGE_LABELS[stage])
        if latest and latest["status"] == "approved":
            raise UserError("The CEO has already approved an exception for the %s stage." % STAGE_LABELS[stage])
        exc = env["padcare.exception"].sudo().create({
            "onboarding_id": self.id, "stage": stage, "reason": reason, "status": "pending",
            "requested_by_id": env.uid, "requested_at": now_str(),
        })
        L._log_event("CEO exception requested", "%s: %s" % (stage.upper(), reason), "warn")
        return {"id": exc.id, "status": "pending", "stage": stage}

    def action_withdraw_exception(self, stage):
        self.ensure_one()
        env = self.env
        L = self.sudo()
        stage = (stage or "").strip().lower()
        if stage not in ("legal", "cs", "finance"):
            raise UserError("Unknown exception stage.")
        if stage != L.stage:
            raise UserError("Only the exception request of the active stage can be withdrawn.")
        if not self._has_stage_role(env, stage):
            raise AccessError("Only the Onboarding team or the %s can withdraw a %s exception." % (
                STAGE_TEAM[stage], STAGE_LABELS[stage]))
        latest = self._latest_exception(stage)
        if not latest or latest["status"] != "pending":
            raise UserError("There is no pending exception request for the %s stage." % STAGE_LABELS[stage])
        env["padcare.exception"].sudo().browse([latest["id"]]).write({"status": "cancelled", "decided_at": now_str()})
        L._log_event("CEO exception withdrawn", "%s exception request withdrawn." % stage.upper(), "info")
        return True

    # ------------------------------------------------------------------ documents
    def _doc_stage(self, res_field):
        self.ensure_one()
        if res_field not in DOC_FIELDS:
            raise UserError("Unsupported document type for onboarding.")
        stage = DOC_FIELDS[res_field][0]
        env = self.env
        if not self._has_stage_role(env, stage):
            raise AccessError("Only the Onboarding team or the %s can manage %s documents." % (
                STAGE_TEAM[stage], STAGE_LABELS[stage]))
        if not self._stage_unlocked(stage):
            raise UserError("The %s stage is locked." % STAGE_LABELS[stage])
        return stage

    def add_document(self, res_field, kind="Document", name="", datas=None):
        self.ensure_one()
        env = self.env
        self._doc_stage(res_field)
        kind = clean_str(kind) or "Document"
        name = clean_str(name) or ("%s.pdf" % kind.replace(" ", "_").replace("/", "_"))
        att_id = create_attachment(env, self._name, self.id, res_field, kind, name, datas)
        flag = DOC_FIELDS[res_field][1]
        if flag:
            self.sudo().write({flag: True})
        detail_map = {
            "legal_doc": ("Legal document attached", "%s (%s) added to the Legal onboarding details." % (name, kind)),
            "cs_proof": ("Proof of onboarding attached", "%s attached in CS onboarding details." % name),
            "fin_invoice_doc": ("Invoice submission document attached", "%s attached after billing verification." % name),
            "fin_gst_doc": ("GST certificate uploaded", "%s uploaded in tax compliance." % name),
            "fin_pan_doc": ("PAN details uploaded", "%s uploaded in tax compliance." % name),
        }
        title, detail = detail_map[res_field]
        self._log_event(title, detail, "good")
        return att_id

    def remove_document(self, attachment_id):
        self.ensure_one()
        env = self.env
        aid = to_int(attachment_id)
        row = env.cr.execute(
            "SELECT id, name, kind, res_field FROM ir_attachment WHERE id=? AND res_model=? AND res_id=?",
            (aid or 0, self._name, self.id)).fetchone()
        if not row or row["res_field"] not in DOC_FIELDS:
            raise MissingError("The document was not found on this onboarding record.")
        res_field = row["res_field"]
        self._doc_stage(res_field)
        env.cr.execute("DELETE FROM ir_attachment WHERE id=?", (row["id"],))
        flag = DOC_FIELDS[res_field][1]
        if flag:
            remaining = attachment_rows(env, self._name, self.id, res_field)
            self.sudo().write({flag: bool(remaining)})
        labels = {"legal_doc": "Legal document removed", "cs_proof": "Proof of onboarding removed",
                  "fin_invoice_doc": "Invoice submission document removed", "fin_gst_doc": "GST certificate removed",
                  "fin_pan_doc": "PAN details removed"}
        self._log_event(labels[res_field], "%s removed from the onboarding record." % row["name"], "warn")
        return True


def _exc_customer_name(self):
    try:
        if self.id and self.onboarding_id:
            return self.onboarding_id.sudo().customer_id.sudo().name or ""
    except Exception:
        pass
    return ""


def _exc_onboarding_name(self):
    try:
        if self.id and self.onboarding_id:
            return self.onboarding_id.sudo().name or ""
    except Exception:
        pass
    return ""


class PadcareException(BaseModel):
    _name = "padcare.exception"
    _description = "CEO Exception Request"
    _rec_name = "stage"
    _order = "id desc"

    onboarding_id = Many2one("padcare.onboarding", string="Onboarding", required=True)
    stage = Selection([("legal", "Legal"), ("cs", "CS Team"), ("finance", "Finance Team")],
                      string="Stage", required=True)
    reason = Text("Exception Reason", required=True)
    status = Selection([("pending", "Pending CEO Decision"), ("approved", "Approved"), ("rejected", "Rejected"),
                        ("cancelled", "Withdrawn")], string="Status", default="pending")
    requested_by_id = Many2one("res.users", string="Requested By")
    requested_at = Datetime("Requested On")
    decided_by_id = Many2one("res.users", string="Decided By")
    decided_at = Datetime("Decided On")
    ceo_remark = Text("CEO Remark")
    onboarding_name = VirtualField("Onboarding", "char", _exc_onboarding_name)
    customer_name = VirtualField("Customer", "char", _exc_customer_name)

    def _display_name(self):
        onb = _exc_onboarding_name(self) if self.id else ""
        return "%s · %s exception (%s)" % (onb or "Onboarding", STAGE_LABELS.get(self.stage, self.stage), self.status)

    def action_decide(self, decision, remark=""):
        """CEO decision on a pending exception request. Strictly CEO-only (admin is not bypassed)."""
        self.ensure_one()
        env = self.env
        is_ceo = env.su or env.uid == 1 or user_has_group(env, "padcareone.group_ceo", allow_admin=False)
        if not is_ceo:
            raise AccessError("Only the CEO can decide exception requests.")
        self.read(["id"])  # ACL + record rules
        dec = (decision or "").strip().lower()
        dec = {"approve": "approved", "approved": "approved", "reject": "rejected", "rejected": "rejected"}.get(dec)
        if not dec:
            raise UserError("Decision must be 'approve' or 'reject'.")
        row = env.cr.execute(
            "SELECT id, onboarding_id, stage, reason, status FROM padcare_exception WHERE id=?", (self.id,)).fetchone()
        if not row:
            raise MissingError("The exception request no longer exists.")
        if row["status"] != "pending":
            raise UserError("This exception request has already been decided.")
        remark = clean_str(remark)
        self.sudo().write({"status": dec, "decided_by_id": env.uid, "decided_at": now_str(), "ceo_remark": remark})
        onb = env["padcare.onboarding"].sudo().browse([row["onboarding_id"]])
        approved = dec == "approved"
        title = "CEO exception approved" if approved else "CEO exception rejected"
        detail = "%s exception: %s%s" % (row["stage"].upper(), row["reason"] or "",
                                         (" · Remark: " + remark) if remark else "")
        onb._log_event(title, detail, "warn" if approved else "bad")
        return True
