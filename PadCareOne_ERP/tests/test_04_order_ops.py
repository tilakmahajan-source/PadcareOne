"""Customer menu + post-onboarding operations: Renewal Orders, Void Orders, Short Close."""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Client, base_url  # noqa: E402

NEW_ACTIONS = {
    "padcareone.action_renewal_orders": "padcare.renewal.order",
    "padcareone.action_void_orders": "padcare.void.order",
    "padcareone.action_short_closes": "padcare.short.close",
}
CUSTOMER_MENUS = ["Logo", "IFM", "Customer", "Sales Orders", "Renewal Orders", "Void Orders", "Short Close"]


class OrderOpsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = base_url()
        cls.c = {}
        cls.sessions = {}
        for role in ("onboarding", "legal", "cs", "finance", "ceo", "admin"):
            c = Client()
            cls.sessions[role] = c.login_ok(role)
            cls.c[role] = c
        onb = cls.c["onboarding"]
        cust = onb.search_read("padcare.customer", [["name", "ilike", "NovaTech%"]], ["id", "name"])
        assert len(cust) == 1, cust
        cls.novatech_cust = cust[0]["id"]
        cust = onb.search_read("padcare.customer", [["name", "ilike", "Orbit%"]], ["id", "name"])
        assert len(cust) == 1, cust
        cls.orbit_cust = cust[0]["id"]
        cust = onb.search_read("padcare.customer", [["name", "ilike", "Kaveri%"]], ["id", "name"])
        assert len(cust) == 1, cust
        cls.kaveri_cust = cust[0]["id"]

    # ------------------------------------------------------------------ helpers
    def one_so(self, customer_id, state="onboarded"):
        rows = self.c["onboarding"].search_read(
            "padcare.sale.order", [["customer_id", "=", customer_id], ["state", "=", state]], ["id", "name", "state"])
        self.assertEqual(len(rows), 1, rows)
        return rows[0]

    def read(self, role, model, rid, fields):
        return self.c[role].ok(model, "read", [[rid]], {"fields": fields})[0]

    def logs(self, model, rid):
        rows = self.c["onboarding"].search_read(
            "mail.message", [["model", "=", model], ["res_id", "=", rid]], ["title", "body"], order="id")
        return "\n".join(((r.get("title") or "") + " " + (r.get("body") or "")) for r in rows)

    # ------------------------------------------------------------------ tests
    def test_01_customer_menu_and_new_actions_for_every_role(self):
        for role, s in self.sessions.items():
            apps = {a["id"]: a for a in s["apps"]}
            self.assertIn("customers", apps, role)
            cust = apps["customers"]
            self.assertEqual(cust["name"], "Customer", role)
            names = [m["name"] for m in cust["menus"]]
            for label in CUSTOMER_MENUS:
                self.assertIn(label, names, "%s Customer menu missing %s" % (role, label))
            self.assertEqual(names[:3], ["Logo", "IFM", "Customer"], role)
            if role in ("onboarding", "admin"):
                self.assertIn("New Customer", names, role)
                self.assertIn("New Sales Order", names, role)
            else:
                self.assertNotIn("New Customer", names, role)
                self.assertNotIn("New Sales Order", names, role)
            groups = cust.get("menu_groups") or []
            self.assertEqual(len(groups), 1, role)
            self.assertEqual(groups[0]["name"], "Customer", role)
            self.assertEqual([m["name"] for m in groups[0]["children"]], names, role)
            acts = s["actions"]
            for xmlid, model in NEW_ACTIONS.items():
                self.assertIn(xmlid, acts, "%s session.actions missing %s" % (role, xmlid))
                st, out = self.c[role].action(xmlid)
                self.assertEqual(st, 200, out)
                self.assertIn("result", out, "%s cannot open %s" % (role, xmlid))
                self.assertEqual(out["result"]["res_model"], model, xmlid)
                self.assertEqual(len(out["result"]["views"]), 2, xmlid)

    def test_02_seed_data_acl_and_locks(self):
        onb = self.c["onboarding"]
        ren = onb.search_read("padcare.renewal.order", [], ["name", "state", "quote_sent_on", "renewal_months"])
        self.assertEqual(len(ren), 1, ren)
        self.assertRegex(ren[0]["name"], r"^REN-\d{4}$")
        self.assertEqual(ren[0]["state"], "quoted")
        self.assertTrue(ren[0]["quote_sent_on"])
        voids = onb.search_read("padcare.void.order", [], ["name", "state", "reason"])
        self.assertEqual(len(voids), 1, voids)
        self.assertRegex(voids[0]["name"], r"^VOID-\d{4}$")
        self.assertEqual(voids[0]["state"], "draft")
        scs = onb.search_read("padcare.short.close", [], ["name", "state", "effective_date", "unserved_days"])
        self.assertEqual(len(scs), 1, scs)
        self.assertRegex(scs[0]["name"], r"^SC-\d{4}$")
        self.assertEqual(scs[0]["state"], "submitted")
        self.assertEqual(scs[0]["effective_date"], "2027-06-30")
        self.assertGreater(scs[0]["unserved_days"], 0)
        model_ids = {"padcare.renewal.order": ren[0]["id"], "padcare.void.order": voids[0]["id"],
                     "padcare.short.close": scs[0]["id"]}
        create_vals = {"padcare.renewal.order": {"base_order_id": 1}, "padcare.void.order": {"sale_order_id": 1},
                       "padcare.short.close": {"sale_order_id": 1}}
        for role in ("legal", "cs", "finance", "ceo"):
            c = self.c[role]
            for model, rid in model_ids.items():
                rows = c.search_read(model, [], ["name", "state"])
                self.assertTrue(rows, "%s can read %s" % (role, model))
                self.assertEqual(c.err(model, "create", [create_vals[model]])["name"], "odoo.exceptions.AccessError",
                                 "%s create %s" % (role, model))
                self.assertEqual(c.err(model, "write", [[rid]], {"vals": {"remarks": "nope"}})["name"],
                                 "odoo.exceptions.AccessError", "%s write %s" % (role, model))
                self.assertEqual(c.err(model, "unlink", [[rid]])["name"], "odoo.exceptions.AccessError",
                                 "%s unlink %s" % (role, model))
        # Onboarding team can write draft Void remarks but never system fields.
        err = onb.err("padcare.void.order", "write", [[model_ids["padcare.void.order"]]],
                      {"vals": {"state": "voided"}})
        self.assertEqual(err["name"], "odoo.exceptions.AccessError")
        self.assertIn("system-managed", err["message"])
        self.assertEqual(onb.err("padcare.void.order", "unlink", [[model_ids["padcare.void.order"]]])["name"],
                         "odoo.exceptions.AccessError")

    def test_03_renewal_order_workflow(self):
        onb, legal = self.c["onboarding"], self.c["legal"]
        so = self.one_so(self.novatech_cust, "onboarded")
        soid = so["id"]
        # Clear the seeded quote so the full flow can be exercised.
        open_ren = onb.search_read("padcare.renewal.order",
                                   [["base_order_id", "=", soid], ["state", "in", ["draft", "quoted"]]], ["id", "state"])
        for row in open_ren:
            res = onb.ok("padcare.renewal.order", "action_cancel", [[row["id"]]])
            self.assertEqual(res["state"], "cancelled")
        base = self.read("onboarding", "padcare.sale.order", soid, ["contract_start", "contract_end", "months", "amount_total"])
        res = onb.ok("padcare.sale.order", "action_create_renewal", [[soid]])
        self.assertEqual(res["type"], "ir.actions.act_window")
        self.assertEqual(res["res_model"], "padcare.renewal.order")
        rid = res["res_id"]
        rec = self.read("onboarding", "padcare.renewal.order", rid, [
            "name", "base_order_id", "customer_id", "state", "renewal_months", "new_start_date", "new_end_date",
            "renewal_value", "payment_terms", "quote_sent_on", "renewed_order_id"])
        self.assertRegex(rec["name"], r"^REN-\d{4}$")
        self.assertEqual(rec["base_order_id"][0], soid)
        self.assertEqual(rec["customer_id"][0], self.novatech_cust)
        self.assertEqual(rec["state"], "draft")
        self.assertEqual(rec["renewal_months"], base["months"])
        expected_start = (datetime.date.fromisoformat(base["contract_end"]) + datetime.timedelta(days=1)).isoformat()
        self.assertEqual(rec["new_start_date"], expected_start)
        self.assertGreater(rec["new_end_date"], rec["new_start_date"])
        self.assertAlmostEqual(rec["renewal_value"], base["amount_total"], places=2)
        self.assertFalse(rec["quote_sent_on"])
        self.assertFalse(rec["renewed_order_id"])
        # Duplicate open renewal is blocked.
        err = onb.err("padcare.sale.order", "action_create_renewal", [[soid]])
        self.assertEqual(err["name"], "odoo.exceptions.UserError")
        self.assertIn("open renewal already exists", err["message"])
        # Only the Onboarding team may drive the workflow.
        err = legal.err("padcare.renewal.order", "action_send_quote", [[rid]])
        self.assertEqual(err["name"], "odoo.exceptions.AccessError")
        self.assertIn("Onboarding team", err["message"])
        # Draft edits are allowed, including recomputing the end date.
        new_start = (datetime.date.fromisoformat(expected_start) + datetime.timedelta(days=30)).isoformat()
        self.assertTrue(onb.ok("padcare.renewal.order", "write", [[rid]],
                               {"vals": {"new_start_date": new_start, "renewal_months": 24}}))
        upd = self.read("onboarding", "padcare.renewal.order", rid, ["renewal_months", "new_start_date", "new_end_date"])
        self.assertEqual((upd["renewal_months"], upd["new_start_date"]), (24, new_start))
        self.assertGreater(upd["new_end_date"], rec["new_end_date"])
        got = onb.ok("padcare.renewal.order", "action_send_quote", [[rid]])
        self.assertEqual((got["ok"], got["state"]), (True, "quoted"))
        rec = self.read("onboarding", "padcare.renewal.order", rid, ["state", "quote_sent_on"])
        self.assertEqual(rec["state"], "quoted")
        self.assertTrue(rec["quote_sent_on"])
        err = onb.err("padcare.renewal.order", "write", [[rid]], {"vals": {"notes": "late edit"}})
        self.assertEqual(err["name"], "odoo.exceptions.UserError")
        self.assertIn("locked", err["message"].lower())
        # Only the Onboarding team may drive the workflow; legal cannot confirm.
        self.assertEqual(legal.err("padcare.renewal.order", "action_confirm_renewal", [[rid]])["name"],
                         "odoo.exceptions.AccessError")
        res = onb.ok("padcare.renewal.order", "action_confirm_renewal", [[rid]])
        self.assertEqual(res["type"], "ir.actions.act_window")
        self.assertEqual(res["res_model"], "padcare.sale.order")
        new_so_id = res["res_id"]
        self.assertNotEqual(new_so_id, soid)
        nso = self.read("onboarding", "padcare.sale.order", new_so_id, [
            "name", "state", "is_renewal", "renewal_of_id", "contract_start", "months", "amount_total", "customer_id"])
        self.assertTrue(nso["is_renewal"])
        self.assertEqual(nso["renewal_of_id"][0], soid)
        self.assertEqual(nso["state"], "submitted")
        self.assertEqual(nso["contract_start"], upd["new_start_date"])
        self.assertEqual(nso["months"], 24)
        self.assertEqual(nso["customer_id"][0], self.novatech_cust)
        self.assertAlmostEqual(nso["amount_total"], base["amount_total"], places=2)
        base_lines = onb.ok("padcare.sale.order.line", "search_read", [[]], {
            "domain": [["order_id", "=", soid]], "fields": ["name", "qty", "rate", "billing_type"], "order": "id"})
        new_lines = onb.ok("padcare.sale.order.line", "search_read", [[]], {
            "domain": [["order_id", "=", new_so_id]], "fields": ["name", "qty", "rate", "billing_type"], "order": "id"})
        self.assertEqual(len(new_lines), len(base_lines))
        self.assertGreater(len(new_lines), 0)
        for old, new in zip(base_lines, new_lines):
            self.assertEqual((new["name"], new["qty"], new["rate"], new["billing_type"]),
                             (old["name"], old["qty"], old["rate"], old["billing_type"]))
        closed = self.read("onboarding", "padcare.renewal.order", rid, ["state", "renewed_order_id"])
        self.assertEqual(closed["state"], "renewed")
        self.assertEqual(closed["renewed_order_id"][0], new_so_id)
        self.assertEqual(self.read("onboarding", "padcare.sale.order", soid, ["state"])["state"], "onboarded")
        self.assertEqual(onb.err("padcare.renewal.order", "action_confirm_renewal", [[rid]])["name"],
                         "odoo.exceptions.UserError")
        self.assertEqual(onb.err("padcare.renewal.order", "action_cancel", [[rid]])["name"],
                         "odoo.exceptions.UserError")
        logs = self.logs("padcare.renewal.order", rid)
        for needle in ("Renewal order created", "Renewal quote sent", "Renewal confirmed"):
            self.assertIn(needle, logs)
        self.assertIn("Renewal order confirmed", self.logs("padcare.sale.order", new_so_id))

    def test_04_void_order_workflow(self):
        onb, legal = self.c["onboarding"], self.c["legal"]
        so = self.one_so(self.kaveri_cust, "submitted")
        soid = so["id"]
        open_voids = onb.search_read("padcare.void.order",
                                     [["sale_order_id", "=", soid], ["state", "=", "draft"]], ["id"])
        for row in open_voids:
            self.assertEqual(onb.ok("padcare.void.order", "action_cancel", [[row["id"]]])["state"], "cancelled")
        res = onb.ok("padcare.sale.order", "action_create_void", [[soid]])
        self.assertEqual(res["type"], "ir.actions.act_window")
        self.assertEqual(res["res_model"], "padcare.void.order")
        vid = res["res_id"]
        rec = self.read("onboarding", "padcare.void.order", vid,
                        ["name", "sale_order_id", "customer_id", "state", "reason", "void_date", "voided_by_id"])
        self.assertRegex(rec["name"], r"^VOID-\d{4}$")
        self.assertEqual(rec["sale_order_id"][0], soid)
        self.assertEqual(rec["customer_id"][0], self.kaveri_cust)
        self.assertEqual(rec["state"], "draft")
        self.assertEqual(rec["reason"], "created_mistake")
        self.assertFalse(rec["void_date"])
        self.assertFalse(rec["voided_by_id"])
        err = onb.err("padcare.sale.order", "action_create_void", [[soid]])
        self.assertEqual(err["name"], "odoo.exceptions.ValidationError")
        self.assertIn("open void request already exists", err["message"])
        err = onb.err("padcare.void.order", "write", [[vid]], {"vals": {"state": "voided"}})
        self.assertEqual(err["name"], "odoo.exceptions.AccessError")
        self.assertIn("system-managed", err["message"])
        self.assertTrue(onb.ok("padcare.void.order", "write", [[vid]],
                               {"vals": {"reason": "customer_cancelled", "remarks": "Customer confirmed cancellation by email."}}))
        err = legal.err("padcare.void.order", "action_confirm_void", [[vid]])
        self.assertEqual(err["name"], "odoo.exceptions.AccessError")
        self.assertIn("Onboarding team", err["message"])
        res = onb.ok("padcare.void.order", "action_confirm_void", [[vid]])
        self.assertEqual((res["ok"], res["state"]), (True, "voided"))
        self.assertIn("voided", res["message"].lower())
        rec = self.read("onboarding", "padcare.void.order", vid,
                        ["state", "void_date", "voided_on", "voided_by_id", "reason"])
        self.assertEqual(rec["state"], "voided")
        self.assertEqual(rec["void_date"], datetime.date.today().isoformat())
        self.assertTrue(rec["voided_on"])
        self.assertEqual(rec["voided_by_id"][0], self.sessions["onboarding"]["uid"])
        self.assertEqual(self.read("onboarding", "padcare.sale.order", soid, ["state"])["state"], "cancelled")
        logs = self.logs("padcare.void.order", vid)
        for needle in ("Void request created", "Void confirmed"):
            self.assertIn(needle, logs)
        self.assertIn("Sales Order voided", self.logs("padcare.sale.order", soid))
        self.assertEqual(onb.err("padcare.void.order", "action_confirm_void", [[vid]])["name"],
                         "odoo.exceptions.UserError")
        self.assertEqual(onb.err("padcare.void.order", "action_cancel", [[vid]])["name"],
                         "odoo.exceptions.UserError")
        err = onb.err("padcare.sale.order", "action_create_void", [[soid]])
        self.assertEqual(err["name"], "odoo.exceptions.UserError")
        self.assertIn("Only a submitted Sales Order", err["message"])
        self.assertEqual(onb.err("padcare.void.order", "create", [{"sale_order_id": soid}])["name"],
                         "odoo.exceptions.ValidationError")

    def test_05_short_close_workflow_ceo_gate(self):
        onb, legal, ceo = self.c["onboarding"], self.c["legal"], self.c["ceo"]
        so = self.one_so(self.orbit_cust, "onboarded")
        soid = so["id"]
        rows = onb.search_read("padcare.short.close",
                               [["sale_order_id", "=", soid], ["state", "in", ["draft", "submitted"]]],
                               ["id", "state"])
        self.assertEqual(len(rows), 1, rows)
        scid = rows[0]["id"]
        self.assertEqual(rows[0]["state"], "submitted")
        # Non-CEO roles can never approve/reject (even the Onboarding team or admin-adjacent roles).
        for role in ("onboarding", "legal", "cs", "finance"):
            for method in ("action_approve", "action_reject"):
                err = self.c[role].err("padcare.short.close", method, [[scid]], {"remark": "nope"})
                self.assertEqual(err["name"], "odoo.exceptions.AccessError", "%s %s" % (role, method))
                self.assertIn("Only the CEO can approve or reject short close requests.", err["message"])
        err = ceo.err("padcare.short.close", "action_reject", [[scid]], {"remark": "   "})
        self.assertEqual(err["name"], "odoo.exceptions.ValidationError")
        self.assertIn("rejection remark is required", err["message"])
        res = ceo.ok("padcare.short.close", "action_reject", [[scid]], {"remark": "Continue service until renewal review."})
        self.assertEqual((res["ok"], res["state"]), (True, "rejected"))
        rej = self.read("ceo", "padcare.short.close", scid,
                        ["state", "decision_remark", "decided_on", "decided_by_id", "submitted_on"])
        self.assertEqual(rej["state"], "rejected")
        self.assertEqual(rej["decision_remark"], "Continue service until renewal review.")
        self.assertTrue(rej["decided_on"])
        self.assertEqual(rej["decided_by_id"][0], self.sessions["ceo"]["uid"])
        self.assertEqual(self.read("onboarding", "padcare.sale.order", soid, ["state"])["state"], "onboarded")
        self.assertIn("Short close rejected", self.logs("padcare.short.close", scid))
        # Create the next short close for the same onboarded order.
        res = onb.ok("padcare.sale.order", "action_create_short_close", [[soid]])
        self.assertEqual(res["type"], "ir.actions.act_window")
        self.assertEqual(res["res_model"], "padcare.short.close")
        sc2 = res["res_id"]
        so_rec = self.read("onboarding", "padcare.sale.order", soid, ["contract_start", "contract_end"])
        rec = self.read("onboarding", "padcare.short.close", sc2, [
            "name", "sale_order_id", "customer_id", "contract_start", "contract_end", "state", "effective_date",
            "unserved_days", "reason", "submitted_on"])
        self.assertEqual(rec["sale_order_id"][0], soid)
        self.assertEqual(rec["customer_id"][0], self.orbit_cust)
        self.assertEqual((rec["contract_start"], rec["contract_end"]),
                         (so_rec["contract_start"], so_rec["contract_end"]))
        self.assertEqual(rec["state"], "draft")
        self.assertFalse(rec["effective_date"])
        self.assertEqual(rec["unserved_days"], 0)
        self.assertEqual(rec["reason"], "customer_request")
        err = onb.err("padcare.sale.order", "action_create_short_close", [[soid]])
        self.assertIn("open short close request already exists", err["message"])
        err = onb.err("padcare.short.close", "action_submit", [[sc2]])
        self.assertEqual(err["name"], "odoo.exceptions.ValidationError")
        self.assertIn("effective closure date", err["message"])
        start = datetime.date.fromisoformat(so_rec["contract_start"])
        end = datetime.date.fromisoformat(so_rec["contract_end"])
        before = (start - datetime.timedelta(days=5)).isoformat()
        after = (end + datetime.timedelta(days=5)).isoformat()
        effective = (start + datetime.timedelta(days=180)).isoformat() if (end - start).days > 180 else start.isoformat()
        err = onb.err("padcare.short.close", "write", [[sc2]], {"vals": {"effective_date": before}})
        self.assertEqual(err["name"], "odoo.exceptions.ValidationError")
        self.assertIn("before the contract start", err["message"])
        err = onb.err("padcare.short.close", "write", [[sc2]], {"vals": {"effective_date": after}})
        self.assertEqual(err["name"], "odoo.exceptions.ValidationError")
        self.assertIn("after the contract end", err["message"])
        self.assertTrue(onb.ok("padcare.short.close", "write", [[sc2]],
                               {"vals": {"effective_date": effective, "reason": "churn", "remarks": "Site consolidation."}}))
        rec = self.read("onboarding", "padcare.short.close", sc2,
                        ["effective_date", "reason", "unserved_days", "state"])
        self.assertEqual((rec["effective_date"], rec["reason"], rec["state"]), (effective, "churn", "draft"))
        self.assertEqual(rec["unserved_days"], (end - datetime.date.fromisoformat(effective)).days)
        self.assertEqual(onb.err("padcare.short.close", "write", [[sc2]],
                                 {"vals": {"state": "approved"}})["name"], "odoo.exceptions.AccessError")
        err = legal.err("padcare.short.close", "action_submit", [[sc2]])
        self.assertEqual(err["name"], "odoo.exceptions.AccessError")
        self.assertIn("Onboarding team", err["message"])
        self.assertEqual(ceo.err("padcare.short.close", "action_approve", [[sc2]])["name"],
                         "odoo.exceptions.UserError")  # draft cannot be approved yet
        got = onb.ok("padcare.short.close", "action_submit", [[sc2]])
        self.assertEqual((got["ok"], got["state"]), (True, "submitted"))
        rec = self.read("onboarding", "padcare.short.close", sc2, ["state", "submitted_on"])
        self.assertEqual(rec["state"], "submitted")
        self.assertTrue(rec["submitted_on"])
        err = onb.err("padcare.short.close", "write", [[sc2]], {"vals": {"remarks": "late edit"}})
        self.assertEqual(err["name"], "odoo.exceptions.UserError")
        err = onb.err("padcare.sale.order", "action_create_short_close", [[soid]])
        self.assertIn("open short close request already exists", err["message"])
        self.assertEqual(onb.err("padcare.short.close", "action_approve", [[sc2]])["name"],
                         "odoo.exceptions.AccessError")
        res = ceo.ok("padcare.short.close", "action_approve", [[sc2]], {"remark": "Approved by CEO."})
        self.assertEqual((res["ok"], res["state"]), (True, "approved"))
        self.assertIn("Short Closed", res["message"])
        final = self.read("ceo", "padcare.short.close", sc2,
                          ["state", "decision_remark", "decided_on", "decided_by_id"])
        self.assertEqual(final["state"], "approved")
        self.assertEqual(final["decision_remark"], "Approved by CEO.")
        self.assertTrue(final["decided_on"])
        self.assertEqual(final["decided_by_id"][0], self.sessions["ceo"]["uid"])
        self.assertEqual(self.read("onboarding", "padcare.sale.order", soid, ["state"])["state"], "short_closed")
        self.assertIn("Short close approved", self.logs("padcare.short.close", sc2))
        self.assertIn("Sales Order short closed", self.logs("padcare.sale.order", soid))
        self.assertEqual(onb.err("padcare.short.close", "action_cancel", [[sc2]])["name"],
                         "odoo.exceptions.UserError")
        err = onb.err("padcare.sale.order", "action_create_short_close", [[soid]])
        self.assertEqual(err["name"], "odoo.exceptions.UserError")
        self.assertIn("onboarded Sales Orders", err["message"])
        self.assertEqual(onb.err("padcare.short.close", "create", [{"sale_order_id": soid}])["name"],
                         "odoo.exceptions.ValidationError")
        self.assertEqual(ceo.err("padcare.short.close", "action_approve", [[sc2]], {"remark": "again"})["name"],
                         "odoo.exceptions.UserError")


if __name__ == "__main__":
    unittest.main(verbosity=2)
