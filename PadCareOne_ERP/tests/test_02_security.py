"""Security: session/roles, menu + action gating, ACLs, record rules and CEO-only decisions."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Client, PASSWORD, base_url  # noqa: E402

ADMIN_ACTIONS = ["padcareone.action_users", "padcareone.action_groups", "padcareone.action_acls",
                 "padcareone.action_rules", "padcareone.action_sequences", "padcareone.action_demo"]
ROLE_LABELS = {"onboarding": "Onboarding Team", "legal": "Legal Team", "cs": "CS Team",
               "finance": "Finance Team", "ceo": "CEO", "admin": "Administrator"}
BASE_APPS = ["onboarding", "customers", "sales", "masters"]


class SecurityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = base_url()
        cls.clients = {}
        cls.sessions = {}
        for role in ROLE_LABELS:
            c = Client()
            cls.sessions[role] = c.login_ok(role)
            cls.clients[role] = c

    def _ids(self, client, model, domain, field="id"):
        return [r[field] for r in client.search_read(model, domain, [field])]

    # ---------------------------------------------------------------- sessions & menus
    def test_01_role_sessions_and_menus(self):
        for role, expected in ROLE_LABELS.items():
            s = self.sessions[role]
            self.assertEqual(s["login"], role)
            self.assertEqual(s["role_label"], expected, role)
            apps = [a["id"] for a in s["apps"]]
            for app in BASE_APPS:
                self.assertIn(app, apps, role)
            if role == "admin":
                self.assertTrue(s["is_admin"])
                self.assertIn("settings", apps)
                menus = [m["name"] for a in s["apps"] if a["id"] == "settings" for m in a["menus"]]
                self.assertEqual(menus, ["Users & Roles", "Access Groups", "Access Rights (ACL)", "Record Rules", "Sequences", "Demo Data"])
                self.assertIn("New Customer", [m["name"] for a in s["apps"] if a["id"] == "customers" for m in a["menus"]])
            else:
                self.assertFalse(s["is_admin"], role)
                self.assertNotIn("settings", apps, role)
            acts = s.get("actions", {})
            self.assertIn("padcareone.action_dashboard", acts)
            admin_leaked = [a for a in ADMIN_ACTIONS if a in acts]
            if role == "admin":
                self.assertEqual(len(admin_leaked), len(ADMIN_ACTIONS))
            else:
                self.assertEqual(admin_leaked, [], "%s session.actions leaks admin actions" % role)
            # wizard menus: onboarding team only
            self.assertEqual("padcareone.action_customer_wizard" in acts, role in ("onboarding", "admin"), role)
            self.assertEqual("padcareone.action_so_wizard" in acts, role in ("onboarding", "admin"), role)
            # CEO inbox: CEO only (admin has global ACL bypass)
            self.assertEqual("padcareone.action_ceo_inbox" in acts, role in ("ceo", "admin"), role)

    def test_02_bad_credentials_and_logout(self):
        c = Client()
        st, out = c.login("admin", "definitely-wrong")
        self.assertEqual(st, 401, out)
        self.assertEqual(out["error"]["data"]["name"], "werkzeug.exceptions.Unauthorized")
        st, out = c.rpc("/web/session/authenticate", {"login": "no.such.user", "password": PASSWORD})
        self.assertEqual(st, 401, out)
        c.login_ok("onboarding")
        self.assertGreaterEqual(c.ok("padcare.logo", "search_count", [[]]), 7)
        st, out = c.logout()
        self.assertEqual(st, 200, out)
        st, out = c.kw("padcare.logo", "search_count", [[]])
        self.assertEqual(st, 401, out)
        self.assertEqual(out["error"]["data"]["name"], "odoo.http.SessionExpiredException")

    def test_03_action_load_gating(self):
        for role, c in self.clients.items():
            for xmlid in ADMIN_ACTIONS:
                st, out = c.action(xmlid)
                if role == "admin":
                    self.assertIn("result", out, "%s should open %s" % (role, xmlid))
                else:
                    self.assertNotIn("result", out, "%s must not open %s" % (role, xmlid))
                    self.assertEqual(out["error"]["data"]["name"], "odoo.exceptions.AccessError")
            st, out = c.action("padcareone.action_customers")
            self.assertIn("result", out, role)
            self.assertEqual(out["result"]["res_model"], "padcare.customer")
            self.assertEqual(len(out["result"]["views"]), 2)
            st, ceo = c.action("padcareone.action_ceo_inbox")
            self.assertEqual("result" in ceo, role in ("ceo", "admin"), "%s CEO inbox" % role)
            st, wiz = c.action("padcareone.action_customer_wizard")
            self.assertEqual("result" in wiz, role in ("onboarding", "admin"), "%s customer wizard" % role)

    # ---------------------------------------------------------------- ACLs
    def test_04_acl_matrix(self):
        access = self.sessions["onboarding"]["access"]
        self.assertEqual((access["padcare.logo"]["create"], access["padcare.logo"]["write"], access["padcare.logo"]["unlink"]), (True, True, False))
        self.assertFalse(access.get("ir.model.access", {}).get("read", False))
        onb = self.clients["onboarding"]
        self.assertEqual(onb.err("ir.model.access", "search_count", [[]])["name"], "odoo.exceptions.AccessError")
        self.assertEqual(onb.err("ir.sequence", "search_read", [[]], {"fields": ["id"]})["name"], "odoo.exceptions.AccessError")
        self.assertEqual(onb.err("padcare.logo", "unlink", [[1]])["name"], "odoo.exceptions.AccessError")
        self.assertEqual(self.clients["legal"].err("padcare.logo", "create", [{"name": "Legal probe"}])["name"], "odoo.exceptions.AccessError")
        self.assertEqual(self.clients["legal"].err("padcare.customer", "create", [{"name": "Legal probe"}])["name"], "odoo.exceptions.AccessError")
        self.assertEqual(self.clients["cs"].err("padcare.sale.order", "write", [[1]], {"vals": {"payment_terms": "Hacked"}})["name"], "odoo.exceptions.AccessError")
        # finance has write on padcare.onboarding (but record rules scope it); it has no write on customers
        self.assertEqual(self.clients["finance"].err("padcare.customer", "write", [[1]], {"vals": {"name": "Hacked"}})["name"], "odoo.exceptions.AccessError")
        admin = self.clients["admin"]
        self.assertGreater(admin.ok("ir.model.access", "search_count", [[]]), 50)
        self.assertEqual(admin.ok("ir.sequence", "search_count", [[]]), 22)
        self.assertEqual(admin.ok("ir.rule", "search_count", [[]]), 12)

    # ---------------------------------------------------------------- record rules
    def test_05_onboarding_record_rules(self):
        onb_rows = self.clients["onboarding"].search_read("padcare.onboarding", [], ["name", "stage", "legal_approved", "cs_approved"])
        self.assertEqual(len(onb_rows), 5)
        cs_rows = self.clients["cs"].search_read("padcare.onboarding", [], ["name", "legal_approved", "cs_approved"])
        self.assertEqual(len(cs_rows), 4, [r["name"] for r in cs_rows])
        self.assertTrue(all(r["legal_approved"] for r in cs_rows))
        self.assertEqual(self.clients["cs"].search_read("padcare.onboarding", [["stage", "=", "legal"]], ["id"]), [])
        fin_rows = self.clients["finance"].search_read("padcare.onboarding", [], ["name", "cs_approved"])
        self.assertEqual(len(fin_rows), 3, [r["name"] for r in fin_rows])
        self.assertTrue(all(r["cs_approved"] for r in fin_rows))
        onb5 = self._ids(self.clients["onboarding"], "padcare.onboarding", [["name", "=", "ONB-0005"]])[0]
        onb2 = self._ids(self.clients["onboarding"], "padcare.onboarding", [["name", "=", "ONB-0002"]])[0]
        for role in ("cs", "finance"):
            err = self.clients[role].err("padcare.onboarding", "read", [[onb5]], {"fields": ["name"]})
            self.assertEqual(err["name"], "odoo.exceptions.AccessError", role)
        self.assertEqual(self.clients["cs"].ok("padcare.onboarding", "read", [[onb2]], {"fields": ["name"]})[0]["name"], "ONB-0002")
        self.assertEqual(self.clients["admin"].ok("padcare.onboarding", "search_count", [[]]), 5)

    def test_06_exception_record_rules(self):
        legal = self.clients["legal"].search_read("padcare.exception", [], ["stage", "status"])
        self.assertEqual(len(legal), 1, legal)
        self.assertTrue(all(r["stage"] == "legal" for r in legal))
        self.assertEqual(self.clients["cs"].search_read("padcare.exception", [], ["stage"]), [])
        fin = self.clients["finance"].search_read("padcare.exception", [], ["stage"])
        self.assertTrue(all(r["stage"] == "finance" for r in fin), fin)
        ceo = self.clients["ceo"].search_read("padcare.exception", [], ["stage", "status"])
        self.assertGreaterEqual(len(ceo), 1)
        self.assertTrue(any(r["status"] == "pending" and r["stage"] == "legal" for r in ceo), ceo)

    # ---------------------------------------------------------------- CEO-only exception decision
    def test_07_only_ceo_can_decide_exceptions(self):
        ceo = self.clients["ceo"]
        pending = ceo.search_read("padcare.exception", [["status", "=", "pending"], ["stage", "=", "legal"]], ["id"])
        self.assertTrue(pending, "seed pending legal exception missing")
        eid = pending[0]["id"]
        for role in ("admin", "onboarding", "legal"):
            err = self.clients[role].err("padcare.exception", "action_decide", [[eid]], {"decision": "approve", "remark": "nope"})
            self.assertEqual(err["name"], "odoo.exceptions.AccessError", role)
            self.assertIn("Only the CEO can decide exception requests.", err["message"])
        # still pending, untouched
        row = ceo.ok("padcare.exception", "read", [[eid]], {"fields": ["status", "decided_by_id"]})[0]
        self.assertEqual(row["status"], "pending")
        self.assertFalse(row["decided_by_id"])

    def test_08_admin_security_screens_readable(self):
        admin = self.clients["admin"]
        groups = admin.search_read("res.groups", [], ["code", "name", "category"])
        self.assertEqual(sorted(g["code"] for g in groups), sorted([
            "base.group_user", "padcareone.group_onboarding", "padcareone.group_legal", "padcareone.group_cs",
            "padcareone.group_finance", "padcareone.group_ceo", "padcareone.group_admin",
            "padcareone.group_technician", "padcareone.group_supervisor", "padcareone.group_ops",
            "padcareone.group_warehouse"]))
        users = admin.search_read("res.users", [["active", "=", True]], ["login", "name", "role_summary"])
        logins = sorted(u["login"] for u in users)
        self.assertEqual(logins, sorted(["admin", "onboarding", "legal", "cs", "finance", "ceo",
                                         "technician", "supervisor", "ops", "warehouse"]))
        for a in ADMIN_ACTIONS[:5]:
            st, out = admin.action(a)
            self.assertIn("result", out, a)


if __name__ == "__main__":
    unittest.main(verbosity=2)
