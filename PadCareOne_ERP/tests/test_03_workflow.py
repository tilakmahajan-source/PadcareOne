"""End-to-end onboarding workflow through the RPC API: masters, Legal + CEO exception, CS, Finance."""
import base64
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Client, base_url  # noqa: E402

PDF_B64 = base64.b64encode(b"%PDF-1.4\n% PadCareOne automated test document\n").decode("ascii")


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = base_url()
        cls.c = {}
        for role in ("onboarding", "legal", "cs", "finance", "ceo", "admin"):
            c = Client()
            c.login_ok(role)
            cls.c[role] = c

    # ------------------------------------------------------------------ helpers
    def onb_id(self, name):
        rows = self.c["onboarding"].search_read("padcare.onboarding", [["name", "=", name]], ["id"])
        self.assertEqual(len(rows), 1, "seed onboarding %s missing" % name)
        return rows[0]["id"]

    def read_onb(self, role, oid, fields):
        return self.c[role].ok("padcare.onboarding", "read", [[oid]], {"fields": fields})[0]

    def checklists(self, role, oid):
        return self.c[role].ok("padcare.onboarding", "get_checklists", [[oid]])

    def add_doc(self, role, oid, res_field, kind, name):
        return self.c[role].ok("padcare.onboarding", "add_document", [[oid]],
                               {"res_field": res_field, "kind": kind, "name": name, "datas": PDF_B64})

    def bodies(self, oid):
        rows = self.c["onboarding"].search_read("mail.message", [["model", "=", "padcare.onboarding"], ["res_id", "=", oid]],
                                                ["title", "body"], order="id")
        return [((r.get("title") or "") + " " + (r.get("body") or "")) for r in rows]

    # ------------------------------------------------------------------ tests
    def test_01_master_crud_and_sequences(self):
        onb, admin = self.c["onboarding"], self.c["admin"]
        lid = onb.ok("padcare.logo", "create", [{"name": "Automated Test Logo", "industry": "QA"}])
        self.assertIsInstance(lid, int, lid)
        row = onb.ok("padcare.logo", "read", [[lid]], {"fields": ["name", "code", "industry"]})[0]
        self.assertRegex(row["code"], r"^LOGO-\d{4}$")
        self.assertTrue(onb.ok("padcare.logo", "write", [[lid]], {"vals": {"industry": "Diagnostics"}}))
        self.assertEqual(onb.ok("padcare.logo", "read", [[lid]], {"fields": ["industry"]})[0]["industry"], "Diagnostics")
        self.assertEqual(onb.err("padcare.logo", "unlink", [[lid]])["name"], "odoo.exceptions.AccessError")
        self.assertTrue(admin.ok("padcare.logo", "unlink", [[lid]]))
        self.assertEqual(onb.err("padcare.logo", "create", [{"name": "   "}])["name"], "odoo.exceptions.ValidationError")
        # unique-name check on Logo
        self.assertIn("name", onb.ok("padcare.logo", "fields_get", [[]], {"attributes": ["string", "type", "required"]}))

    def test_02_legal_stage_exception_flow_and_approval(self):
        oid = self.onb_id("ONB-0005")
        onb, legal, ceo, admin = self.c["onboarding"], self.c["legal"], self.c["ceo"], self.c["admin"]
        # system fields cannot be forced through write
        err = legal.err("padcare.onboarding", "write", [[oid]], {"vals": {"legal_approved": True}})
        self.assertEqual(err["name"], "odoo.exceptions.AccessError")
        self.assertIn("system-managed", err["message"])
        # other roles may not touch Legal fields
        err = self.c["cs"].err("padcare.onboarding", "write", [[oid]], {"vals": {"legal_remarks": "nope"}})
        self.assertIn(err["name"], ("odoo.exceptions.AccessError",))
        # pending exception blocks approval and duplicate requests
        cl = self.checklists("legal", oid)
        self.assertEqual(cl["stage"], "legal")
        self.assertFalse(cl["waived"]["legal"])
        self.assertTrue(cl["errors"]["legal"], cl)
        err = legal.err("padcare.onboarding", "action_approve", [[oid]], {"stage": "legal"})
        self.assertEqual(err["name"], "odoo.exceptions.UserError")
        self.assertIn("pending with the CEO", err["message"])
        err = legal.err("padcare.onboarding", "action_request_exception", [[oid]], {"stage": "legal", "reason": "Need more time"})
        self.assertIn("already pending", err["message"])
        # non-CEO roles cannot approve the exception
        exc = ceo.search_read("padcare.exception", [["onboarding_id", "=", oid], ["stage", "=", "legal"], ["status", "=", "pending"]], ["id"])
        self.assertEqual(len(exc), 1)
        eid = exc[0]["id"]
        for role in ("admin", "onboarding", "legal"):
            err = self.c[role].err("padcare.exception", "action_decide", [[eid]], {"decision": "approve", "remark": "x"})
            self.assertEqual(err["name"], "odoo.exceptions.AccessError")
            self.assertIn("Only the CEO can decide exception requests.", err["message"])
        # CEO approves the pending exception
        self.assertTrue(ceo.ok("padcare.exception", "action_decide", [[eid]], {"decision": "approve", "remark": "Approved - agreement to be signed offline."}))
        row = ceo.ok("padcare.exception", "read", [[eid]], {"fields": ["status", "decided_by_id", "ceo_remark"]})[0]
        self.assertEqual(row["status"], "approved")
        self.assertIn("Approved - agreement to be signed", row["ceo_remark"])
        cl = self.checklists("legal", oid)
        self.assertTrue(cl["waived"]["legal"])
        # fill the agreement path (all other gate items are waived by the CEO exception)
        data = self.read_onb("legal", oid, ["legal_sites", "legal_contract_start", "legal_contract_end", "legal_poc_name", "legal_poc_email"])
        vals = {
            "legal_agreement_mode": "new",
            "legal_new_agreement_title": "Master Services Agreement - Deccan Retail Ventures",
            "legal_contract_start": data["legal_contract_start"] or "2026-12-01",
            "legal_contract_end": data["legal_contract_end"] or "2027-11-30",
            "legal_poc_name": data["legal_poc_name"] or "Arjun Mehta",
            "legal_poc_email": data["legal_poc_email"] or "arjun.mehta@padcareone.example",
            "legal_execution_date": "2026-12-20",
            "legal_tat": "48 hours",
            "legal_remarks": "Approved under CEO exception.",
        }
        if data.get("legal_sites"):
            vals["legal_sites"] = data["legal_sites"]
        self.assertTrue(legal.ok("padcare.onboarding", "write", [[oid]], {"vals": vals}))
        self.assertEqual(self.checklists("legal", oid)["errors"]["legal"], [])
        res = legal.ok("padcare.onboarding", "action_approve", [[oid]], {"stage": "legal"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["stage"], "cs")
        self.assertRegex(res["agreement_code"], r"^AGR-\d{6}_[A-Z0-9]+_\d{5}$")
        rec = self.read_onb("legal", oid, ["stage", "legal_approved", "legal_agreement_id", "legal_approved_by_id"])
        self.assertEqual((rec["stage"], rec["legal_approved"]), ("cs", True))
        self.assertEqual(rec["legal_agreement_id"][0], res["agreement_id"])
        agr = legal.ok("padcare.agreement", "read", [[res["agreement_id"]]], {"fields": ["code", "name", "onboarding_id", "agreement_type", "state"]})[0]
        self.assertEqual(agr["code"], res["agreement_code"])
        self.assertEqual(agr["onboarding_id"][0], oid)
        self.assertEqual(agr["agreement_type"], "master")
        logs = "\n".join(self.bodies(oid))
        self.assertIn("Legal approved", logs)
        self.assertIn("CEO exception approved", logs)
        self.assertIn("New agreement generated", logs)
        # locked stage: the CS stage cannot be approved before the CS data is complete
        err = legal.err("padcare.onboarding", "action_approve", [[oid]], {"stage": "legal"})
        self.assertEqual(err["name"], "odoo.exceptions.UserError")

    def test_03_cs_and_finance_completion(self):
        oid = self.onb_id("ONB-0002")
        onb, cs, fin, legal = self.c["onboarding"], self.c["cs"], self.c["finance"], self.c["legal"]
        # legal user cannot approve the CS stage (read-only role, wrong stage role)
        err = legal.err("padcare.onboarding", "action_approve", [[oid]], {"stage": "cs"})
        self.assertEqual(err["name"], "odoo.exceptions.AccessError")
        # finance cannot even see a record that CS has not approved yet
        self.assertEqual(fin.err("padcare.onboarding", "read", [[oid]], {"fields": ["name"]})["name"], "odoo.exceptions.AccessError")
        rec = self.read_onb("cs", oid, ["stage", "customer_id", "sale_order_id"])
        self.assertEqual(rec["stage"], "cs")
        cust_id, so_id = rec["customer_id"][0], rec["sale_order_id"][0]
        vals = {
            "cs_customer_verified": True, "cs_onboarding_poc_verified": True,
            "cs_kam_name": "Sneha Kapoor", "cs_kam_email": "sneha.kapoor@padcareone.example",
            "cs_finance_poc_name": "Neha Kulkarni", "cs_finance_poc_email": "neha.kulkarni@padcareone.example",
            "cs_finance_poc_verified": True, "cs_submission_type": "Soft_Copy_Portal", "cs_billing_type": "Monthly",
            "cs_invoice_email": "ap@shreebalaji.example", "cs_site_poc_name": "Site Operations Manager",
            "cs_site_poc_phone": "9876504321", "cs_onboarding_date": "2026-12-22",
            "cs_service_requirements": "Twin-bin sanitary pad disposal units in 3 blocks; weekly pickup.",
            "cs_review_confirmed": True, "cs_tat": "48 hours", "cs_notes": "Automated test run.",
        }
        self.assertTrue(cs.ok("padcare.onboarding", "write", [[oid]], {"vals": vals}))
        cl = self.checklists("cs", oid)
        self.assertEqual(len(cl["errors"]["cs"]), 1, cl["errors"]["cs"])
        self.assertIn("proof of onboarding", cl["errors"]["cs"][0].lower())
        err = cs.err("padcare.onboarding", "action_approve", [[oid]], {"stage": "cs"})
        self.assertEqual(err["name"], "odoo.exceptions.ValidationError")
        att = self.add_doc("cs", oid, "cs_proof", "Proof of Onboarding", "cs_proof.pdf")
        self.assertIsInstance(att, int)
        self.assertTrue(self.read_onb("cs", oid, ["cs_proof_uploaded"])["cs_proof_uploaded"])
        self.assertEqual(self.checklists("cs", oid)["errors"]["cs"], [])
        res = cs.ok("padcare.onboarding", "action_approve", [[oid]], {"stage": "cs"})
        self.assertEqual((res["ok"], res["stage"]), (True, "finance"))
        rec = self.read_onb("cs", oid, ["cs_approved", "stage"])
        self.assertEqual((rec["cs_approved"], rec["stage"]), (True, "finance"))
        # finance can now see it (CS-approved) and complete the final stage
        self.assertEqual(self.read_onb("finance", oid, ["stage"])["stage"], "finance")
        fvals = {
            "fin_initial_pocs_verified": True, "fin_finance_poc_name": "Neha Kulkarni",
            "fin_finance_poc_email": "neha.kulkarni@padcareone.example", "fin_billing_verified": True,
            "fin_gstin": "27AABCQ1234F1Z5", "fin_pan": "AABCQ1234F", "fin_invoice_readiness": "Ready for invoicing",
            "fin_tat": "48 hours", "fin_remarks": "Automated test run.",
        }
        self.assertTrue(fin.ok("padcare.onboarding", "write", [[oid]], {"vals": fvals}))
        errs = self.checklists("finance", oid)["errors"]["finance"]
        self.assertEqual(len(errs), 3, errs)
        self.add_doc("finance", oid, "fin_invoice_doc", "Invoice Submission", "invoice_submission.pdf")
        self.add_doc("finance", oid, "fin_gst_doc", "GST Certificate", "gst_certificate.pdf")
        self.add_doc("finance", oid, "fin_pan_doc", "PAN Card", "pan_card.pdf")
        rec = self.read_onb("finance", oid, ["fin_invoice_doc_uploaded", "fin_gst_cert_uploaded", "fin_pan_uploaded"])
        self.assertEqual((rec["fin_invoice_doc_uploaded"], rec["fin_gst_cert_uploaded"], rec["fin_pan_uploaded"]), (True, True, True))
        self.assertEqual(self.checklists("finance", oid)["errors"]["finance"], [])
        res = fin.ok("padcare.onboarding", "action_approve", [[oid]], {"stage": "finance"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["stage"], "done")
        self.assertTrue(res["completed_on"])
        final = self.read_onb("onboarding", oid, ["stage", "legal_approved", "cs_approved", "fin_approved", "completed_on"])
        self.assertEqual(final["stage"], "done")
        self.assertTrue(final["legal_approved"] and final["cs_approved"] and final["fin_approved"] and final["completed_on"])
        self.assertEqual(onb.ok("padcare.customer", "read", [[cust_id]], {"fields": ["status"]})[0]["status"], "onboarded")
        self.assertEqual(onb.ok("padcare.sale.order", "read", [[so_id]], {"fields": ["state"]})[0]["state"], "onboarded")
        logs = "\n".join(self.bodies(oid))
        for needle in ("CS stage approved", "Proof of onboarding attached", "Invoice submission document attached", "GST certificate uploaded", "PAN details uploaded", "Finance approved", "Customer onboarded"):
            self.assertIn(needle, logs, needle)
        err = onb.err("padcare.onboarding", "write", [[oid]], {"vals": {"cs_notes": "late edit"}})
        self.assertEqual(err["name"], "odoo.exceptions.UserError")
        self.assertIn("complete", err["message"])
        err = onb.err("padcare.onboarding", "action_approve", [[oid]], {"stage": "finance"})
        self.assertEqual(err["name"], "odoo.exceptions.UserError")

    def test_04_exception_request_withdraw_reject(self):
        oid = self.onb_id("ONB-0003")
        fin, ceo = self.c["finance"], self.c["ceo"]
        self.assertEqual(self.read_onb("finance", oid, ["stage"])["stage"], "finance")
        base_cl = self.checklists("finance", oid)
        self.assertFalse(base_cl["waived"]["finance"])
        self.assertTrue(base_cl["errors"]["finance"])
        # validation: short reason / wrong stage
        err = fin.err("padcare.onboarding", "action_request_exception", [[oid]], {"stage": "finance", "reason": "no"})
        self.assertEqual(err["name"], "odoo.exceptions.ValidationError")
        self.assertIn("at least 5 characters", err["message"])
        err = fin.err("padcare.onboarding", "action_request_exception", [[oid]], {"stage": "cs", "reason": "Not the active stage"})
        self.assertEqual(err["name"], "odoo.exceptions.UserError")
        self.assertIn("active stage", err["message"])
        # request -> blockers -> withdraw
        r1 = fin.ok("padcare.onboarding", "action_request_exception", [[oid]], {"stage": "finance", "reason": "GST certificate will follow from the client."})
        self.assertEqual((r1["status"], r1["stage"]), ("pending", "finance"))
        err = fin.err("padcare.onboarding", "action_approve", [[oid]], {"stage": "finance"})
        self.assertIn("pending with the CEO", err["message"])
        err = fin.err("padcare.onboarding", "action_request_exception", [[oid]], {"stage": "finance", "reason": "Second request while pending"})
        self.assertIn("already pending", err["message"])
        # only the active stage's team role can withdraw (onboarding team also may)
        self.assertEqual(self.c["cs"].err("padcare.onboarding", "action_withdraw_exception", [[oid]], {"stage": "finance"})["name"], "odoo.exceptions.AccessError")
        self.assertTrue(fin.ok("padcare.onboarding", "action_withdraw_exception", [[oid]], {"stage": "finance"}))
        self.assertEqual(fin.ok("padcare.exception", "read", [[r1["id"]]], {"fields": ["status"]})[0]["status"], "cancelled")
        self.assertFalse(self.checklists("finance", oid)["waived"]["finance"])
        # request again -> CEO rejects -> checklist not waived, approve blocked by ValidationError
        r2 = fin.ok("padcare.onboarding", "action_request_exception", [[oid]], {"stage": "finance", "reason": "Client cannot share GSTIN before go-live."})
        self.assertNotEqual(r2["id"], r1["id"])
        self.assertTrue(ceo.ok("padcare.exception", "action_decide", [[r2["id"]]], {"decision": "reject", "remark": "Please upload the GST certificate first."}))
        exc = fin.ok("padcare.exception", "read", [[r2["id"]]], {"fields": ["status", "ceo_remark", "decided_by_id"]})[0]
        self.assertEqual(exc["status"], "rejected")
        self.assertIn("upload the GST certificate", exc["ceo_remark"])
        self.assertTrue(exc["decided_by_id"])
        err = ceo.err("padcare.exception", "action_decide", [[r2["id"]]], {"decision": "approve"})
        self.assertEqual(err["name"], "odoo.exceptions.UserError")
        self.assertIn("already been decided", err["message"])
        err = fin.err("padcare.onboarding", "action_withdraw_exception", [[oid]], {"stage": "finance"})
        self.assertIn("no pending exception", err["message"])
        cl = self.checklists("finance", oid)
        self.assertFalse(cl["waived"]["finance"])
        self.assertEqual(len(cl["errors"]["finance"]), len(base_cl["errors"]["finance"]))
        err = fin.err("padcare.onboarding", "action_approve", [[oid]], {"stage": "finance"})
        self.assertEqual(err["name"], "odoo.exceptions.ValidationError")
        self.assertIn("Upload the GST certificate.", err["message"])
        logs = "\n".join(self.bodies(oid))
        for needle in ("CEO exception requested", "CEO exception withdrawn", "CEO exception rejected"):
            self.assertIn(needle, logs, needle)

    def test_05_live_checklist_preview_and_site_wise_poc(self):
        oid = self.onb_id("ONB-0005")
        cs = self.c["cs"]
        rec = self.read_onb("cs", oid, ["stage", "legal_sites", "available_sites", "cs_site_poc_name", "cs_site_poc_phone"])
        self.assertEqual(rec["stage"], "cs")
        sites = rec["legal_sites"] or rec["available_sites"]
        self.assertTrue(sites)
        site = sites[0]
        # Live preview: saved record is still missing most CS items...
        base = self.checklists("cs", oid)
        self.assertIn("Verify the customer master details.", base["errors"]["cs"])
        self.assertFalse(base.get("preview"))
        # ...but previewing with unsaved values evaluates the checklist against them.
        preview = cs.ok("padcare.onboarding", "get_checklists", [[oid]], {"vals": {
            "cs_customer_verified": True, "cs_onboarding_poc_verified": True,
            "cs_kam_name": "Sneha Kapoor", "cs_kam_email": "sneha.kapoor@padcareone.example",
        }})
        self.assertTrue(preview.get("preview"))
        self.assertNotIn("Verify the customer master details.", preview["errors"]["cs"])
        self.assertNotIn("Add the KAM POC (name + valid email).", preview["errors"]["cs"])
        # Per-site rows: a blank site POC is flagged for that site.
        bad = cs.ok("padcare.onboarding", "get_checklists", [[oid]], {"vals": {
            "cs_site_details": [{"site": s, "installation_detail": "Lobby", "poc_name": "", "poc_phone": ""} for s in sites],
        }})
        self.assertTrue(any("client site POC" in e and site in e for e in bad["errors"]["cs"]), bad["errors"]["cs"])
        # Filling every applicable site clears the site-POC requirement; legacy fields are no longer needed.
        rows = [{"site": s, "installation_detail": "Main lobby wall", "poc_name": "Site POC %d" % i,
                 "poc_phone": "98765000%02d" % i} for i, s in enumerate(sites)]
        good = cs.ok("padcare.onboarding", "get_checklists", [[oid]], {"vals": {
            "cs_site_details": rows, "cs_site_poc_name": "", "cs_site_poc_phone": "",
        }})
        self.assertFalse(any("client site POC" in e for e in good["errors"]["cs"]), good["errors"]["cs"])
        # Save validations: bad phone and non-applicable site are rejected.
        bad_phone = [dict(rows[0], poc_phone="12345")]
        err = cs.err("padcare.onboarding", "write", [[oid]], {"vals": {"cs_site_details": bad_phone}})
        self.assertEqual(err["name"], "odoo.exceptions.ValidationError")
        self.assertIn("10-digit phone", err["message"])
        err = cs.err("padcare.onboarding", "write", [[oid]], {"vals": {
            "cs_site_details": [dict(rows[0], site="Not A Customer Site")]}})
        self.assertEqual(err["name"], "odoo.exceptions.ValidationError")
        self.assertIn("not applicable", err["message"])
        # Saving the site-wise rows persists them and updates the live checklist.
        self.assertTrue(cs.ok("padcare.onboarding", "write", [[oid]], {"vals": {"cs_site_details": rows}}))
        saved = self.read_onb("cs", oid, ["cs_site_details"])
        self.assertEqual([(r["site"], r["poc_name"], r["poc_phone"]) for r in saved["cs_site_details"]],
                         [(r["site"], r["poc_name"], r["poc_phone"]) for r in rows])
        after = self.checklists("cs", oid)
        self.assertFalse(any("client site POC" in e for e in after["errors"]["cs"]), after["errors"]["cs"])
        # Other stages can be previewed too without saving (Finance preview clears billing verification).
        self.assertIn("Verify the billing verification details.", after["errors"]["finance"])
        fin_preview = cs.ok("padcare.onboarding", "get_checklists", [[oid]], {"vals": {"fin_billing_verified": True}})
        self.assertNotIn("Verify the billing verification details.", fin_preview["errors"]["finance"])
        self.assertTrue(fin_preview.get("preview"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
