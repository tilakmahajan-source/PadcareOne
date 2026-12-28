"""External JSON-2 API: POST /json/2/<model>/<method> with Authorization: bearer <api_key>."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Client, base_url, json2  # noqa: E402


class Json2ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = base_url()
        cls.onb = Client()
        sess = cls.onb.login_ok("onboarding")
        cls.onb_uid = sess["uid"]
        cls.onb_key = cls.onb.ok("res.users", "action_generate_api_key", [[cls.onb_uid]],
                                 {"name": "Automated tests (onboarding)", "duration_days": 2})["key"]
        cls.admin = Client()
        admin_sess = cls.admin.login_ok("admin")
        cls.admin_key = cls.admin.ok("res.users", "action_generate_api_key", [[admin_sess["uid"]]],
                                     {"name": "Automated tests (admin)", "duration_days": 2})["key"]

    def test_01_authentication_errors(self):
        st, out = json2(self.base, None, "padcare.logo", "search_read", {"domain": [], "fields": ["name"]})
        self.assertEqual(st, 401)
        self.assertIn("name", out)
        self.assertIn("Missing API key", out["message"])
        st, out = json2(self.base, "pc_not_a_real_key", "padcare.logo", "search_read", {"domain": []})
        self.assertEqual(st, 401)
        self.assertEqual(out["name"], "werkzeug.exceptions.Unauthorized")
        for k in ("name", "message", "arguments", "context", "debug"):
            self.assertIn(k, out)

    def test_02_search_read_and_count(self):
        st, out = json2(self.base, self.onb_key, "padcare.logo", "search_read",
                        {"domain": [], "fields": ["name", "code"], "order": "id"})
        self.assertEqual(st, 200, out)
        self.assertIsInstance(out, list)
        self.assertGreaterEqual(len(out), 7)
        self.assertTrue(all("code" in r and "name" in r for r in out))
        st, cnt = json2(self.base, self.onb_key, "padcare.logo", "search_count", {"domain": []})
        self.assertEqual(st, 200)
        self.assertEqual(cnt, len(out))
        # dotted / operator domains work through JSON-2 too
        st, out = json2(self.base, self.onb_key, "padcare.customer", "search_read",
                        {"domain": [["name", "ilike", "nova"]], "fields": ["name"]})
        self.assertEqual(st, 200)
        self.assertTrue(any("NovaTech" in r["name"] for r in out), out)

    def test_03_record_crud_roundtrip(self):
        logo = {"name": "JSON-2 Test Logo", "industry": "QA"}
        st, out = json2(self.base, self.onb_key, "padcare.logo", "create", {"vals_list": [logo]})
        self.assertEqual(st, 200, out)
        self.assertEqual(len(out), 1)
        lid = out[0]
        st, rows = json2(self.base, self.onb_key, "padcare.logo", "read", {"ids": [lid], "fields": ["name", "code", "industry"]})
        self.assertEqual(st, 200, rows)
        self.assertEqual(rows[0]["name"], logo["name"])
        self.assertTrue(rows[0]["code"].startswith("LOGO-"), rows)
        st, out = json2(self.base, self.onb_key, "padcare.logo", "write", {"ids": [lid], "vals": {"industry": "Diagnostics"}})
        self.assertEqual((st, out), (200, True))
        st, rows = json2(self.base, self.onb_key, "padcare.logo", "search_read",
                         {"domain": [["id", "=", lid]], "fields": ["industry"]})
        self.assertEqual(rows[0]["industry"], "Diagnostics")
        # onboarding team can create but not delete -> ACL denied as AccessError
        st, out = json2(self.base, self.onb_key, "padcare.logo", "unlink", {"ids": [lid]})
        self.assertEqual(st, 403, out)
        self.assertEqual(out["name"], "odoo.exceptions.AccessError")
        # admin key may delete
        st, out = json2(self.base, self.admin_key, "padcare.logo", "unlink", {"ids": [lid]})
        self.assertEqual((st, out), (200, True))

    def test_04_errors_and_admin_only_models(self):
        st, out = json2(self.base, self.onb_key, "padcare.logo", "create", {"vals_list": [{"name": ""}]})
        self.assertEqual(st, 422, out)
        self.assertEqual(out["name"], "odoo.exceptions.ValidationError")
        st, out = json2(self.base, self.onb_key, "padcare.logo", "no_such_method", {})
        self.assertEqual(st, 404, out)
        self.assertEqual(out["name"], "werkzeug.exceptions.NotFound")
        for model in ("ir.model.access", "res.groups", "ir.rule"):
            st, out = json2(self.base, self.onb_key, model, "search_read", {"domain": [], "fields": ["id"], "limit": 1})
            self.assertEqual(st, 403, (model, out))
            self.assertEqual(out["name"], "odoo.exceptions.AccessError")
        st, out = json2(self.base, self.admin_key, "res.groups", "search_read", {"domain": [], "fields": ["code", "name"]})
        self.assertEqual(st, 200, out)
        self.assertEqual(len(out), 11)  # 7 functional + base + 4 FieldOS roles
        # JSON-2 can call model methods too (ids + named params)
        st, out = json2(self.base, self.onb_key, "padcare.onboarding", "get_checklists",
                        {"ids": [self._onb_id("ONB-0002")]})
        self.assertEqual(st, 200, out)
        self.assertIn("errors", out)
        self.assertIn("cs", out["errors"])

    def test_05_key_list_scope_and_revoke(self):
        # onboarding user cannot generate a key for somebody else
        err = self.onb.err("res.users", "action_generate_api_key", [[self.onb_uid + 1]], {"name": "Sneaky", "duration_days": 2})
        self.assertEqual(err["name"], "odoo.exceptions.AccessError")
        keys = self.onb.ok("res.users", "get_my_api_keys", [[self.onb_uid]])
        mine = [k for k in keys if k["name"] == "Automated tests (onboarding)"]
        self.assertEqual(len(mine), 1, keys)
        self.assertEqual(mine[0]["scope"], "rpc")
        self.assertFalse(mine[0]["expired"])
        # a short-lived key that we revoke immediately
        temp = self.onb.ok("res.users", "action_generate_api_key", [[self.onb_uid]], {"name": "Revoke me", "duration_days": 1})
        st, out = json2(self.base, temp["key"], "padcare.logo", "search_count", {"domain": []})
        self.assertEqual(st, 200, out)
        keys = self.onb.ok("res.users", "get_my_api_keys", [[self.onb_uid]])
        kid = next(k["id"] for k in keys if k["name"] == "Revoke me")
        self.assertTrue(self.onb.ok("res.users", "action_revoke_api_key", [[self.onb_uid]], {"key_id": kid}))
        st, out = json2(self.base, temp["key"], "padcare.logo", "search_count", {"domain": []})
        self.assertEqual(st, 401, out)
        self.assertIn("Invalid or expired API key", out["message"])
        # duration bounds
        err = self.onb.err("res.users", "action_generate_api_key", [[self.onb_uid]], {"name": "Too long", "duration_days": 365})
        self.assertEqual(err["name"], "odoo.exceptions.UserError")

    def _onb_id(self, name):
        rows = self.onb.search_read("padcare.onboarding", [["name", "=", name]], ["id"], limit=1)
        self.assertTrue(rows, "seed onboarding %s missing" % name)
        return rows[0]["id"]


if __name__ == "__main__":
    unittest.main(verbosity=2)
