"""FieldOS field operations: WF-03 installations, WF-07 service tickets, WF-09 field days."""
import datetime
import os
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Client, base_url  # noqa: E402

FIELD_LOGINS = ("technician", "supervisor", "ops", "warehouse")
ALL_LOGINS = ("admin", "onboarding", "legal", "cs", "finance", "ceo") + FIELD_LOGINS
AE = "odoo.exceptions.AccessError"
UE = "odoo.exceptions.UserError"
VE = "odoo.exceptions.ValidationError"

FIELD_MODELS = [
    "padcare.field.technician", "padcare.field.vehicle", "padcare.field.beat", "padcare.field.beat.line",
    "padcare.installation", "padcare.service.ticket", "padcare.field.day", "padcare.field.stop",
    "padcare.service.card", "padcare.waste.bag", "padcare.trip.log",
]
FIELD_ACTIONS = {
    "padcareone.action_installations": "padcare.installation",
    "padcareone.action_service_tickets": "padcare.service.ticket",
    "padcareone.action_field_days": "padcare.field.day",
    "padcareone.action_field_stops": "padcare.field.stop",
    "padcareone.action_service_cards": "padcare.service.card",
    "padcareone.action_waste_bags": "padcare.waste.bag",
    "padcareone.action_trip_logs": "padcare.trip.log",
    "padcareone.action_field_beats": "padcare.field.beat",
    "padcareone.action_field_beat_lines": "padcare.field.beat.line",
    "padcareone.action_field_technicians": "padcare.field.technician",
    "padcareone.action_field_vehicles": "padcare.field.vehicle",
}


def iso(offset=0):
    return (datetime.date.today() + datetime.timedelta(days=offset)).isoformat()


def dt(offset_days=0, offset_minutes=0):
    d = datetime.datetime.now().replace(microsecond=0) + datetime.timedelta(days=offset_days, minutes=offset_minutes)
    return d.strftime("%Y-%m-%d %H:%M:%S")


def parse_dt(value):
    return datetime.datetime.strptime(str(value)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")


class FieldOpsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = base_url()
        cls.c = {}
        cls.sessions = {}
        for login in ALL_LOGINS:
            c = Client()
            cls.sessions[login] = c.login_ok(login)
            cls.c[login] = c
        adm = cls.c["admin"]
        cls.uids = {u["login"]: u["id"] for u in adm.search_read("res.users", [], ["login"])}
        cls.customers = {}
        for key, prefix in (("novatech", "NovaTech%"), ("orbit", "Orbit%"), ("kaveri", "Kaveri%"),
                            ("greenleaf", "GreenLeaf%"), ("balaji", "Shree Balaji%"), ("deccan", "Deccan%")):
            rows = adm.search_read("padcare.customer", [["name", "ilike", prefix]], ["id", "name"])
            assert len(rows) == 1, (prefix, rows)
            cls.customers[key] = rows[0]["id"]
        cls.technicians = {t["name"]: t for t in adm.search_read(
            "padcare.field.technician", [], ["id", "name", "user_id", "active"])}
        cls.ashish = next(t for t in cls.technicians.values() if t["user_id"] and t["user_id"][0] == cls.uids["technician"])
        cls.rahul = next(t for t in cls.technicians.values() if t["name"] == "Rahul Jadhav")
        cls.vehicles = adm.search_read("padcare.field.vehicle", [], ["id", "name"])

    # ------------------------------------------------------------------ helpers
    def act(self, login, model, rid, method, **kw):
        return self.c[login].ok(model, method, [[rid]], kw)

    def act_err(self, login, model, rid, method, **kw):
        return self.c[login].err(model, method, [[rid]], kw)

    def read(self, login, model, rid, fields):
        return self.c[login].ok(model, "read", [[rid]], {"fields": fields})[0]

    def search(self, login, model, domain, fields):
        return self.c[login].search_read(model, domain, fields)

    def sale_order_for(self, customer_id):
        rows = self.c["admin"].search_read(
            "padcare.sale.order", [["customer_id", "=", customer_id]], ["id", "name", "state"], order="id desc")
        self.assertTrue(rows, "no sale order for customer %s" % customer_id)
        return rows[0]

    # ================================================================== 01 menus
    def test_01_fieldos_app_menus_and_client_actions(self):
        base_groups = ["Workspace", "Installation & Service"]
        base_leaves = ["Dashboard", "Service Calendar", "Trackers & Audit", "Installations", "Service Tickets",
                       "Field Days", "Field Stops", "Service Cards"]
        for login, s in self.sessions.items():
            apps = {a["id"]: a for a in s["apps"]}
            self.assertIn("fieldos", apps, login)
            app = apps["fieldos"]
            self.assertEqual(app["name"], "FieldOS", login)
            groups = [g["name"] for g in (app.get("menu_groups") or [])]
            names = [m["name"] for m in app["menus"]]
            expect_groups = list(base_groups)
            expect_leaves = list(base_leaves)
            if login in ("admin", "technician", "supervisor", "ops"):
                expect_leaves.append("My Day")
            if login in ("admin", "onboarding", "supervisor", "ops", "warehouse"):
                expect_groups.append("Field Setup")
            if login in ("admin", "supervisor", "ops"):
                expect_leaves += ["Beat Plans", "Beat Stops", "Technicians", "Vehicles"]
            elif login == "onboarding":
                expect_leaves += ["Technicians"]
            elif login == "warehouse":
                expect_leaves += ["Vehicles"]
            if login in ("admin", "cs", "finance", "technician", "supervisor", "ops", "warehouse"):
                expect_groups.append("Waste & Fleet")
                expect_leaves.append("Waste Bags")
            if login in ("admin", "finance", "technician", "supervisor", "ops", "warehouse"):
                expect_leaves.append("Trip Logs")
            self.assertEqual(groups, expect_groups, login)
            self.assertEqual(sorted(names), sorted(expect_leaves), login)
            # Workspace leaves and client actions
            for xmlid in ("padcareone.action_fieldos", "padcareone.action_fieldos_calendar",
                          "padcareone.action_fieldos_trackers"):
                self.assertIn(xmlid, s["actions"], "%s missing %s" % (login, xmlid))
            if login in ("technician", "supervisor", "ops", "admin"):
                self.assertIn("My Day", names, login)
                self.assertIn("padcareone.action_fieldos_myday", s["actions"], login)
            else:
                self.assertNotIn("My Day", names, login)
            if login == "technician":
                for hidden in ("Beat Plans", "Beat Stops", "Technicians", "Vehicles"):
                    self.assertNotIn(hidden, names, login)
            if login in ("supervisor", "ops"):
                for label in ("Beat Plans", "Beat Stops", "Technicians", "Vehicles"):
                    self.assertIn(label, names, login)
            if login == "warehouse":
                self.assertIn("Vehicles", names)
                self.assertNotIn("Beat Plans", names)
                self.assertNotIn("My Day", names)
        # Client actions load with params and window actions expose list+form views
        adm = self.c["admin"]
        st, out = adm.action("padcareone.action_fieldos")
        self.assertEqual(st, 200, out)
        res = out["result"]
        self.assertEqual(res["tag"], "pc_fieldos")
        self.assertEqual(res["params"].get("page"), "dashboard")
        for xmlid, page in (("padcareone.action_fieldos_calendar", "calendar"),
                            ("padcareone.action_fieldos_myday", "myday"),
                            ("padcareone.action_fieldos_trackers", "trackers")):
            res = adm.action(xmlid)[1]["result"]
            self.assertEqual(res["tag"], "pc_fieldos", xmlid)
            self.assertEqual(res["params"].get("page"), page, xmlid)
        for xmlid, model in FIELD_ACTIONS.items():
            st, out = adm.action(xmlid)
            self.assertEqual(st, 200, out)
            res = out["result"]
            self.assertEqual(res["res_model"], model, xmlid)
            types = [v["type"] for v in res["views"]]
            self.assertIn("list", types, xmlid)
            self.assertIn("form", types, xmlid)

    # ================================================================== 02 seed + ACL
    def test_02_seed_data_and_acl_matrix(self):
        adm = self.c["admin"]
        counts = {
            "padcare.field.technician": 2, "padcare.field.vehicle": 2, "padcare.field.beat": 1,
            "padcare.field.beat.line": 5, "padcare.installation": 3, "padcare.service.ticket": 3,
            "padcare.field.day": 1, "padcare.field.stop": 4, "padcare.service.card": 1,
            "padcare.waste.bag": 2, "padcare.trip.log": 1,
        }
        for model, n in counts.items():
            got = adm.ok(model, "search_count", [], {"domain": []})
            self.assertEqual(got, n, "%s seed count" % model)
        inst = self.search("admin", "padcare.installation", [], ["id", "state", "reservation_ref", "challan_no", "invoice_exception_approved"])
        states = sorted(r["state"] for r in inst)
        self.assertEqual(states, ["draft", "technician_assigned", "verified"], states)
        tk = self.search("admin", "padcare.service.ticket", [], ["id", "state", "category", "queue", "requester_verified", "unlinked_flag", "tat_status", "due_on", "created_on"])
        self.assertEqual(sorted(r["state"] for r in tk), ["open", "open", "resolved"])
        unverified = [r for r in tk if not r["requester_verified"]]
        self.assertEqual(len(unverified), 1)
        self.assertEqual(unverified[0]["queue"], "kam")
        self.assertTrue(unverified[0]["unlinked_flag"])
        refill = [r for r in tk if r["category"] == "refill"][0]
        self.assertEqual((parse_dt(refill["due_on"]) - parse_dt(refill["created_on"])).total_seconds(), 24 * 3600)
        missed = [r for r in tk if r["category"] == "missed_visit"][0]
        self.assertEqual((parse_dt(missed["due_on"]) - parse_dt(missed["created_on"])).total_seconds(), 48 * 3600)
        self.assertEqual(missed["queue"], "kam")
        day = adm.search_read("padcare.field.day", [], ["id", "state", "planned_stops", "completed_stops", "missed_stops", "billable_stops", "loaded_liner_qty"])[0]
        self.assertEqual(day["state"], "in_field")
        self.assertEqual((day["planned_stops"], day["completed_stops"], day["missed_stops"], day["billable_stops"]), (4, 1, 1, 1))
        card = adm.search_read("padcare.service.card", [], ["name", "complete", "stop_id", "technician_id"])[0]
        self.assertTrue(card["complete"])
        self.assertRegex(card["name"], r"^SC-\d{4,5}$")
        bags = self.search("admin", "padcare.waste.bag", [], ["tag", "weight_kg", "weighed_at_warehouse", "overweight", "secondary_transport", "mixed_rejected"])
        self.assertEqual(sorted(round(b["weight_kg"], 1) for b in bags), [12.4, 21.5])
        for b in bags:
            self.assertTrue(b["weighed_at_warehouse"])
            self.assertTrue(b["tag"].startswith("WB-"))
            self.assertEqual(b["overweight"], b["weight_kg"] > 20)
            self.assertEqual(b["secondary_transport"], b["weight_kg"] > 20)
        trip = adm.search_read("padcare.trip.log", [], ["name", "receipt_flagged", "mode", "end_at", "purpose"])[0]
        self.assertTrue(trip["receipt_flagged"])
        self.assertTrue(trip["end_at"])
        self.assertRegex(trip["name"], r"^TRIP-\d{5}$")
        beat = adm.search_read("padcare.field.beat", [], ["id", "state", "name"])[0]
        self.assertEqual(beat["state"], "published")

        # ---- ACL matrix (create/write/unlink by role) ----
        inst_id = inst[0]["id"]
        draft_inst = [r for r in inst if r["state"] == "draft"][0]
        ticket_id = tk[0]["id"]
        # technician: read-only on installations; cannot create
        self.assertEqual(self.c["technician"].err("padcare.installation", "create", [{"sale_order_id": 1}])["name"], AE)
        self.assertTrue(self.c["technician"].search_read("padcare.installation", [], ["id"]))
        # finance and CEO: read-only write attempts fail
        for login in ("finance", "ceo"):
            self.assertTrue(self.c[login].search_read("padcare.installation", [], ["id"]))
            self.assertEqual(self.c[login].err("padcare.installation", "write", [[inst_id]], {"vals": {"remarks": "x"}})["name"], AE)
        # supervisor can create/write installation but cannot unlink
        self.assertEqual(self.c["supervisor"].err("padcare.installation", "unlink", [[inst_id]])["name"], AE)
        self.assertEqual(self.c["ops"].err("padcare.installation", "unlink", [[inst_id]])["name"], AE)
        # onboarding & warehouse cannot write tickets
        for login in ("onboarding", "warehouse", "technician", "finance"):
            self.assertEqual(self.c[login].err("padcare.service.ticket", "write", [[ticket_id]], {"vals": {"priority": "low"}})["name"],
                             AE, "%s write ticket" % login)
        # onboarding cannot create tickets (read-only)
        self.assertEqual(self.c["onboarding"].err("padcare.service.ticket", "create", [{"customer_id": self.customers["novatech"], "category": "other", "description": "should not be allowed"}])["name"], AE)
        # CS cannot create beat plans
        self.assertEqual(self.c["cs"].err("padcare.field.beat", "create", [{"beat_date": iso(1), "zone": "Test"}])["name"], AE)
        # direct system field writes on seeded draft installation are rejected
        err = self.c["ops"].err("padcare.installation", "write", [[draft_inst["id"]]], {"vals": {"state": "scheduled"}})
        self.assertEqual(err["name"], AE)
        self.assertIn("system managed", err["message"].lower())

    # ================================================================== 03 isolation
    def test_03_technician_record_isolation(self):
        adm = self.c["admin"]
        tech = self.c["technician"]
        ashish_id = self.ashish["id"]
        # A field day assigned to the other technician must be invisible to Ashish.
        rahul_day = adm.ok("padcare.field.day", "create", [{"day_date": iso(1), "technician_id": self.rahul["id"]}])
        rahul_stop = adm.ok("padcare.field.stop", "create", [{"day_id": rahul_day, "site_name": "Rahul Only Site", "sequence": 1}])
        try:
            all_inst = self.search("admin", "padcare.installation", [], ["id", "technician_id", "state"])
            draft = [r for r in all_inst if r["state"] == "draft"][0]
            rows = self.search("technician", "padcare.installation", [], ["id", "technician_id", "state"])
            self.assertTrue(rows)
            for r in rows:
                self.assertTrue(r["technician_id"] and r["technician_id"][0] == ashish_id, r)
                self.assertNotEqual(r["state"], "draft")
            self.assertNotIn(draft["id"], [r["id"] for r in rows])
            err = tech.err("padcare.installation", "read", [[draft["id"]]], {"fields": ["id", "name"]})
            self.assertIn(err["name"], (AE, "odoo.exceptions.MissingError"))

            tks = self.search("technician", "padcare.service.ticket", [], ["id", "assigned_technician_id", "state"])
            self.assertTrue(tks)
            for r in tks:
                self.assertTrue(r["assigned_technician_id"] and r["assigned_technician_id"][0] == ashish_id, r)
            unassigned = adm.search_read("padcare.service.ticket", [["assigned_technician_id", "=", False]], ["id"])
            self.assertTrue(unassigned)
            visible_t = set(r["id"] for r in tks)
            for u in unassigned:
                self.assertNotIn(u["id"], visible_t, "unassigned ticket visible to technician")

            days = self.search("technician", "padcare.field.day", [], ["id", "technician_id", "state"])
            self.assertTrue(days)
            day_ids = set(r["id"] for r in days)
            for r in days:
                self.assertEqual(r["technician_id"][0], ashish_id)
            self.assertNotIn(rahul_day, day_ids)
            # 2-hop rule on stops
            stops = self.search("technician", "padcare.field.stop", [], ["id", "day_id"])
            self.assertTrue(stops)
            stop_ids = set(r["id"] for r in stops)
            self.assertNotIn(rahul_stop, stop_ids)
            for r in stops:
                self.assertIn(r["day_id"][0], day_ids)
            # cards, trip logs and 3-hop waste bags belong to Ashish's work only
            cards = self.search("technician", "padcare.service.card", [], ["id", "technician_id"])
            self.assertTrue(cards)
            for r in cards:
                self.assertIn(r["technician_id"][0], (ashish_id, False))
            trips = self.search("technician", "padcare.trip.log", [], ["id", "technician_id"])
            self.assertTrue(trips)
            for r in trips:
                self.assertEqual(r["technician_id"][0], ashish_id)
            bags = self.search("technician", "padcare.waste.bag", [], ["id", "stop_id", "day_id"])
            self.assertEqual(len(bags), 2)
            for r in bags:
                self.assertIn(r["stop_id"][0], stop_ids)
            err = tech.err("padcare.field.stop", "read", [[rahul_stop]], {"fields": ["id"]})
            self.assertIn(err["name"], (AE, "odoo.exceptions.MissingError"))
        finally:
            try:
                adm.ok("padcare.field.stop", "unlink", [[rahul_stop]])
                adm.ok("padcare.field.day", "unlink", [[rahul_day]])
            except Exception:
                pass
        # Supervisors are not restricted by the technician rules.
        sup_rows = self.search("supervisor", "padcare.installation", [], ["id"])
        self.assertEqual(len(sup_rows), len(all_inst))

    # ================================================================== 04 WF-03
    def test_04_installation_workflow_gates(self):
        ops, sup, whs, tech = (self.c[k] for k in ("ops", "supervisor", "warehouse", "technician"))
        so = self.sale_order_for(self.customers["novatech"])
        inst = ops.ok("padcare.installation", "create", [{
            "sale_order_id": so["id"], "site_name": "NovaTech - Phase 2 Floor 3", "required_date": iso(4),
            "required_qty": 2, "vm_required": True, "agreed_position": "Lobby - North wall",
            "invoice_required": True,
        }])
        rid = inst if isinstance(inst, int) else inst["id"]
        rec = self.read("admin", "padcare.installation", rid, ["state", "reservation_active", "name", "sale_order_id"])
        self.assertEqual(rec["state"], "draft")
        self.assertFalse(rec["reservation_active"])
        self.assertRegex(rec["name"], r"^INST-\d{4}$")
        # Gates: no scheduling / dispatch without an active reservation
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_schedule", install_date=iso(2), install_time_slot="10:00 - 12:00")["name"], UE)
        self.assertEqual(self.act_err("warehouse", "padcare.installation", rid, "action_dispatch", challan_no="DC-X", challan_qty=1)["name"], UE)
        # S1 reservation: short stock without reason fails, with reason is partial
        self.assertEqual(self.act_err("warehouse", "padcare.installation", rid, "action_reserve", reservation_ref="RES-T-1", reserved_qty=1, reserved_serials="VM-TST-001", reservation_valid_till=iso(5))["name"], VE)
        res = self.act("warehouse", "padcare.installation", rid, "action_reserve", reservation_ref="RES-T-1", reserved_qty=1, reserved_serials="VM-TST-001", reservation_valid_till=iso(5), shortage_reason="Only one VM in stock; second follows in next lot.")
        self.assertTrue(res["shortage"])
        # VM serial required on reservation when vm_required
        self.assertEqual(self.act_err("warehouse", "padcare.installation", rid, "action_reserve", reservation_ref="RES-T-0", reserved_qty=2, reservation_valid_till=iso(5))["name"], VE)
        res = self.act("warehouse", "padcare.installation", rid, "action_reserve", reservation_ref="RES-T-1", reserved_qty=2, reserved_serials="VM-TST-001, VM-TST-002", reservation_valid_till=iso(5))
        self.assertFalse(res["shortage"])
        rec = self.read("admin", "padcare.installation", rid, ["reservation_active", "reserved_qty", "reserved_serials"])
        self.assertTrue(rec["reservation_active"])
        self.assertEqual(rec["reserved_qty"], 2.0)
        # S2 dispatch gates
        self.assertEqual(self.act_err("warehouse", "padcare.installation", rid, "action_dispatch", challan_no="DC-T-1", challan_qty=3, challan_serials="VM-TST-001, VM-TST-002")["name"], VE)
        self.assertEqual(self.act_err("warehouse", "padcare.installation", rid, "action_dispatch", challan_no="DC-T-1", challan_qty=2, challan_serials="VM-OTHER-1")["name"], VE)
        # invoice copy required unless supervisor override with reason
        self.assertEqual(self.act_err("warehouse", "padcare.installation", rid, "action_dispatch", challan_no="DC-T-1", challan_qty=2, challan_serials="VM-TST-001, VM-TST-002")["name"], UE)
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_override_invoice_exception", reason="")["name"], VE)
        self.assertEqual(self.act_err("technician", "padcare.installation", rid, "action_override_invoice_exception", reason="not allowed")["name"], AE)
        res = self.act("supervisor", "padcare.installation", rid, "action_override_invoice_exception", reason="Invoice emailed to client; physical copy follows.")
        self.assertTrue(res["ok"])
        res = self.act("warehouse", "padcare.installation", rid, "action_dispatch", challan_no="DC-T-1", challan_qty=2, challan_serials="VM-TST-001, VM-TST-002", challan_date=iso(0), invoice_copy_attached=False)
        self.assertTrue(res["ok"])
        # S3 survey gates
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_record_survey", mounting_space=False, power=True, network="Airtel")["name"], VE)
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_record_survey", mounting_space=True, power=False, network="Airtel")["name"], VE)
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_record_survey", mounting_space=True, power=True, network="")["name"], VE)
        # only Supervisor can record the survey
        self.assertEqual(self.act_err("technician", "padcare.installation", rid, "action_record_survey", mounting_space=True, power=True, network="Airtel")["name"], AE)
        survey_kw = dict(mounting_space=True, power=True, network="Airtel", network_type="Broadband", extra_locations=1,
                         gate_pass_required=True, survey_date=iso(0), estimated_minutes=45,
                         entry_parameters="Visitor pass at gate", client_poc="Ananya Rao")
        res = self.act("supervisor", "padcare.installation", rid, "action_record_survey", **survey_kw)
        self.assertEqual(res["survey_attempts"], 1)
        res = self.act("supervisor", "padcare.installation", rid, "action_record_survey", **survey_kw)
        self.assertEqual(res["survey_attempts"], 2)
        # PAR-903: max 2 survey attempts unless CEO override
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_record_survey", **survey_kw)["name"], UE)
        # Scheduling gates
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_schedule", install_date=iso(-1), install_time_slot="10:00 - 12:00")["name"], VE)
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_schedule", install_date=iso(6), install_time_slot="10:00 - 12:00")["name"], VE)
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_schedule", install_date=iso(2), install_time_slot="")["name"], VE)
        res = self.act("supervisor", "padcare.installation", rid, "action_schedule", install_date=iso(2), install_time_slot="10:00 - 12:00")
        self.assertEqual(res["state"], "gate_pass_pending")
        # S4 gate pass: cannot route while pending; validity must cover visit date
        self.assertEqual(self.act_err("ops", "padcare.installation", rid, "action_plan_route", route_date=iso(1))["name"], UE)
        self.assertEqual(self.act_err("ops", "padcare.installation", rid, "action_record_gate_pass", gate_pass_no="GP-1", issuer="Facility", valid_from=iso(3), valid_to=iso(4))["name"], VE)
        res = self.act("ops", "padcare.installation", rid, "action_record_gate_pass", gate_pass_no="GP-T-1", issuer="Facility Desk", valid_from=iso(1), valid_to=iso(3))
        self.assertEqual(res["state"], "scheduled")
        # S5 route gates
        self.assertEqual(self.act_err("ops", "padcare.installation", rid, "action_plan_route", route_date=iso(2), stop_minutes=50)["name"], VE)
        self.assertEqual(self.act_err("ops", "padcare.installation", rid, "action_plan_route", route_date=iso(1), stop_minutes=50, route_mode="manual")["name"], VE)
        self.assertEqual(self.act_err("ops", "padcare.installation", rid, "action_plan_route", route_date=iso(1), stop_minutes=40, route_mode="optimized")["name"], VE)
        res = self.act("ops", "padcare.installation", rid, "action_plan_route", route_date=iso(1), sequence=1, eta="09:00",
                       stop_minutes=50, technician_id=self.ashish["id"], vehicle_id=self.vehicles[0]["id"], route_mode="optimized")
        self.assertEqual(res["state"], "route_planned")
        # S6 assignment gates
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_assign_technician", technician_id=self.ashish["id"], ppe_confirmed=False, load_ack=True)["name"], VE)
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_assign_technician", technician_id=self.ashish["id"], ppe_confirmed=True, load_ack=False)["name"], VE)
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_assign_technician", technician_id=self.ashish["id"], ppe_confirmed=True, load_ack=True, load_ack_challan_no="DC-WRONG")["name"], VE)
        res = self.act("supervisor", "padcare.installation", rid, "action_assign_technician", technician_id=self.ashish["id"], ppe_confirmed=True, load_ack=True, load_ack_challan_no="DC-T-1")
        self.assertEqual(res["state"], "technician_assigned")
        # S7 execution: only allowed roles; only the assigned technician
        self.assertEqual(self.act_err("warehouse", "padcare.installation", rid, "action_start_installation")["name"], AE)
        res = self.act("technician", "padcare.installation", rid, "action_start_installation")
        self.assertEqual(res["state"], "installation_in_progress")
        self.assertEqual(self.act_err("technician", "padcare.installation", rid, "action_record_installation", installed_serials="VM-TST-001, VM-TST-002", installed_qty=3, client_signature="Ananya Rao")["name"], VE)
        self.assertEqual(self.act_err("technician", "padcare.installation", rid, "action_record_installation", installed_serials="VM-BAD-9", installed_qty=2, client_signature="Ananya Rao")["name"], VE)
        self.assertEqual(self.act_err("technician", "padcare.installation", rid, "action_record_installation", installed_serials="VM-TST-001, VM-TST-002", installed_qty=2, client_signature="")["name"], VE)
        self.assertEqual(self.act_err("technician", "padcare.installation", rid, "action_record_installation", installed_serials="VM-TST-001, VM-TST-002", installed_qty=2, client_signature="Ananya Rao", actual_position="Lobby - South wall")["name"], VE)
        res = self.act("technician", "padcare.installation", rid, "action_record_installation", installed_serials="VM-TST-001, VM-TST-002", installed_qty=2, client_signature="Ananya Rao", actual_position="Lobby - South wall", position_deviation_note="Wall socket constraint; client approved.")
        self.assertTrue(res["ok"])
        # S8 proof set
        self.assertEqual(self.act_err("technician", "padcare.installation", rid, "action_capture_proof", site_photo=True, asset_photo=True, geotag="18.59,73.73", receipt=False)["name"], VE)
        res = self.act("technician", "padcare.installation", rid, "action_capture_proof", site_photo=True, asset_photo=True, geotag="18.59,73.73", receipt=True, geo_distance_m=300.0)
        self.assertTrue(res["geo_flagged"])
        self.assertEqual(res["state"], "proof_captured")
        # S9 verification: OPS only; reject requires reason code + reason
        self.assertEqual(self.act_err("technician", "padcare.installation", rid, "action_verify", approved=True)["name"], AE)
        self.assertEqual(self.act_err("ops", "padcare.installation", rid, "action_verify", approved=False, reason_code="", reason="")["name"], VE)
        res = self.act("ops", "padcare.installation", rid, "action_verify", approved=False, reason_code="PHOTO_BLUR", reason="Site photo is blurred.")
        self.assertEqual(res["state"], "installation_in_progress")
        self.assertTrue(res["recapture_due_on"])
        rec = self.read("admin", "padcare.installation", rid, ["recapture_due_on", "proof_rejected_reason"])
        self.assertIn("PHOTO_BLUR", rec["proof_rejected_reason"])
        res = self.act("technician", "padcare.installation", rid, "action_capture_proof", site_photo=True, asset_photo=True, geotag="18.5913,73.7389", receipt=True, geo_distance_m=30.0)
        self.assertFalse(res["geo_flagged"])
        res = self.act("ops", "padcare.installation", rid, "action_verify", approved=True)
        self.assertEqual(res["state"], "verified")
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid, "action_complete", remarks="x")["name"], AE)
        res = self.act("ops", "padcare.installation", rid, "action_complete", remarks="Handover complete.")
        self.assertEqual(res["state"], "completed")
        so_after = self.read("admin", "padcare.sale.order", so["id"], ["state"])
        self.assertEqual(so_after["state"], "installed")
        # completed installation is locked
        self.assertEqual(self.act_err("ops", "padcare.installation", rid, "action_cancel", reason="late")["name"], UE)

        # ---- Defer / reschedule / cancel on a second installation -------------
        inst2 = ops.ok("padcare.installation", "create", [{
            "sale_order_id": self.sale_order_for(self.customers["orbit"])["id"],
            "site_name": "Orbit - Test Annexe", "required_date": iso(4), "required_qty": 1, "vm_required": False,
        }])
        rid2 = inst2 if isinstance(inst2, int) else inst2["id"]
        self.act("warehouse", "padcare.installation", rid2, "action_reserve", reservation_ref="RES-T-2", reserved_qty=1, reservation_valid_till=iso(6))
        self.act("warehouse", "padcare.installation", rid2, "action_dispatch", challan_no="DC-T-2", challan_qty=1, invoice_copy_attached=True)
        self.act("supervisor", "padcare.installation", rid2, "action_record_survey", mounting_space=True, power=True, network="JIO", survey_date=iso(0), estimated_minutes=30)
        res = self.act("supervisor", "padcare.installation", rid2, "action_schedule", install_date=iso(3), install_time_slot="14:00 - 15:00")
        self.assertEqual(res["state"], "scheduled")
        self.assertEqual(self.act_err("supervisor", "padcare.installation", rid2, "action_defer", reason_code="bogus")["name"], VE)
        res = self.act("supervisor", "padcare.installation", rid2, "action_defer", reason_code="client_unavailable", new_date=iso(4), notes="Client site closed for audit.")
        self.assertEqual(res["state"], "deferred")
        rec = self.read("admin", "padcare.installation", rid2, ["kam_notified", "defer_reason_code"])
        self.assertTrue(rec["kam_notified"])
        self.assertEqual(self.act_err("ops", "padcare.installation", rid2, "action_reschedule", new_date=iso(7))["name"], VE)
        res = self.act("ops", "padcare.installation", rid2, "action_reschedule", new_date=iso(2))
        self.assertEqual(res["state"], "scheduled")
        res = self.act("ops", "padcare.installation", rid2, "action_cancel", reason="Client deferred rollout to next quarter.")
        self.assertEqual(res["state"], "cancelled")
        self.assertEqual(self.act_err("ops", "padcare.installation", rid2, "action_defer", reason_code="other")["name"], UE)

    # ================================================================== 05 WF-07
    def test_05_service_ticket_workflow_gates(self):
        cs, ops, sup, tech = (self.c[k] for k in ("cs", "ops", "supervisor", "technician"))
        glu = self.customers["greenleaf"]
        so_glu = self.sale_order_for(glu)
        # Intake validations
        self.assertEqual(cs.err("padcare.service.ticket", "create", [{"customer_id": glu, "category": "odour", "description": "tiny"}])["name"], VE)
        self.assertEqual(cs.err("padcare.service.ticket", "create", [{"customer_id": glu, "category": "vm_jam", "description": "Machine jammed at lobby", "requester_name": "A"}])["name"], VE)
        self.assertEqual(cs.err("padcare.service.ticket", "create", [{"customer_id": glu, "category": "refill", "description": "Refill needed at lobby", "requester_name": "A"}])["name"], VE)
        self.assertEqual(cs.err("padcare.service.ticket", "create", [{"customer_id": glu, "category": "payment_not_dispensed", "asset_ref": "VM-GL-1", "description": "Payment deducted but no pad", "requester_name": "A"}])["name"], VE)
        # Create a linked refill ticket (linked via SO + asset -> no unlinked flag)
        t1 = cs.ok("padcare.service.ticket", "create", [{
            "customer_id": glu, "site_name": "GreenLeaf - Service Test Site", "sale_order_id": so_glu["id"],
            "asset_ref": "VM-GL-01", "channel": "whatsapp", "category": "refill",
            "description": "Dispenser is empty at the canteen machine; refill needed before lunch.",
            "requester_name": "Sneha Patil", "requester_phone": "9822001122", "priority": "high",
        }])
        tid = t1 if isinstance(t1, int) else t1["id"]
        rec = self.read("admin", "padcare.service.ticket", tid, ["state", "queue", "unlinked_flag", "requester_verified", "due_on", "created_on", "name"])
        self.assertEqual(rec["state"], "open")
        self.assertFalse(rec["unlinked_flag"])
        self.assertTrue(rec["requester_verified"])
        self.assertRegex(rec["name"], r"^TKT-\d{5}$")
        self.assertEqual((parse_dt(rec["due_on"]) - parse_dt(rec["created_on"])).total_seconds(), 24 * 3600)
        # Duplicate guard
        err = cs.err("padcare.service.ticket", "create", [{
            "customer_id": glu, "site_name": "GreenLeaf - Service Test Site", "asset_ref": "VM-GL-01",
            "category": "refill", "description": "Second report of the same refill issue.", "requester_name": "Sneha Patil",
        }])
        self.assertEqual(err["name"], VE)
        self.assertIn("duplicate", err["message"].lower())
        dup = cs.ok("padcare.service.ticket", "create", [{
            "customer_id": glu, "site_name": "GreenLeaf - Service Test Site", "asset_ref": "VM-GL-01",
            "category": "refill", "description": "Duplicate report confirmed as separate request.",
            "requester_name": "Sneha Patil", "duplicate_confirmed": True,
        }])
        dup_id = dup if isinstance(dup, int) else dup["id"]
        self.act("cs", "padcare.service.ticket", dup_id, "action_cancel", reason="Duplicate of the first report.")
        # 48h TAT for non-refill
        t_odour = cs.ok("padcare.service.ticket", "create", [{
            "customer_id": self.customers["kaveri"], "category": "odour", "description": "Strong odour from the lobby bin liner.",
            "requester_name": "Kaveri Desk", "requester_phone": "9822009988", "sale_order_id": self.sale_order_for(self.customers["kaveri"])["id"],
        }])
        t_odour_id = t_odour if isinstance(t_odour, int) else t_odour["id"]
        o_rec = self.read("admin", "padcare.service.ticket", t_odour_id, ["due_on", "created_on"])
        self.assertEqual((parse_dt(o_rec["due_on"]) - parse_dt(o_rec["created_on"])).total_seconds(), 48 * 3600)
        self.act("cs", "padcare.service.ticket", t_odour_id, "action_cancel", reason="Closed for test cleanup.")
        # Routing: exactly one queue + owner, category drives queue
        self.assertEqual(self.act_err("cs", "padcare.service.ticket", tid, "action_route", queue="onboarding", owner_id=self.uids["cs"])["name"], VE)
        self.assertEqual(self.act_err("cs", "padcare.service.ticket", tid, "action_route", queue="customer_support", owner_id=None)["name"], VE)
        res = self.act("cs", "padcare.service.ticket", tid, "action_route", queue="customer_support", owner_id=self.uids["cs"])
        self.assertEqual(res["state"], "assigned")
        # Assignment modes
        self.assertEqual(self.act_err("ops", "padcare.service.ticket", tid, "action_assign", mode="ad_hoc_visit", technician_id=self.ashish["id"], supervisor_approval=True)["name"], AE)
        self.assertEqual(self.act_err("supervisor", "padcare.service.ticket", tid, "action_assign", mode="ad_hoc_visit", technician_id=self.ashish["id"], supervisor_approval=False)["name"], AE)
        self.assertEqual(self.act_err("ops", "padcare.service.ticket", tid, "action_assign", mode="service_credit")["name"], AE)
        self.assertEqual(self.act_err("supervisor", "padcare.service.ticket", tid, "action_assign", mode="replacement_asset", technician_id=self.ashish["id"])["name"], VE)
        self.assertEqual(self.act_err("supervisor", "padcare.service.ticket", tid, "action_assign", mode="next_visit")["name"], VE)
        res = self.act("supervisor", "padcare.service.ticket", tid, "action_assign", mode="next_visit", technician_id=self.ashish["id"], note="Attach to next scheduled visit.")
        self.assertEqual(res["state"], "assigned")
        # Start work by assigned technician
        res = self.act("technician", "padcare.service.ticket", tid, "action_start")
        self.assertEqual(res["state"], "in_progress")
        # Pending Customer pause + resume extends due date
        before_due = self.read("admin", "padcare.service.ticket", tid, ["due_on"])["due_on"]
        self.assertEqual(self.act_err("technician", "padcare.service.ticket", tid, "action_pending_customer", reason="")["name"], VE)
        res = self.act("technician", "padcare.service.ticket", tid, "action_pending_customer", reason="Waiting for site SPOC to open the store room.")
        self.assertEqual(res["state"], "pending_customer")
        # SLA clock paused while pending customer
        sla = self.act("technician", "padcare.service.ticket", tid, "action_check_sla", now=dt(5))
        self.assertFalse(sla.get("sla_checked"))
        res = self.act("technician", "padcare.service.ticket", tid, "action_resume_from_customer")
        self.assertEqual(res["state"], "in_progress")
        self.assertGreaterEqual(parse_dt(res["due_on"]), parse_dt(before_due))
        # Resolve gates
        self.assertEqual(self.act_err("technician", "padcare.service.ticket", tid, "action_resolve", root_cause_code="consumable_empty", resolution_summary="Refilled", proof_photo=False, service_card_ref="SC-1")["name"], VE)
        self.assertEqual(self.act_err("technician", "padcare.service.ticket", tid, "action_resolve", root_cause_code="", resolution_summary="", proof_photo=True, service_card_ref="")["name"], VE)
        res = self.act("technician", "padcare.service.ticket", tid, "action_resolve", root_cause_code="consumable_empty",
                       resolution_summary="Dispenser refilled and tested.", proof_photo=True, service_card_ref="SC-00001", readings="2 pads on test")
        self.assertEqual(res["state"], "resolved")
        auto_due = parse_dt(res["auto_close_due"])
        self.assertEqual((auto_due - parse_dt(self.read("admin", "padcare.service.ticket", tid, ["resolved_on"])["resolved_on"])).days, 3)
        # Confirm with rating (CS only, 1..5; low rating <=3 triggers 24h follow-up)
        self.assertEqual(self.act_err("technician", "padcare.service.ticket", tid, "action_confirm", rating=5)["name"], AE)
        self.assertEqual(self.act_err("cs", "padcare.service.ticket", tid, "action_confirm", rating=0)["name"], VE)
        self.assertEqual(self.act_err("cs", "padcare.service.ticket", tid, "action_confirm", rating=6)["name"], VE)
        res = self.act("cs", "padcare.service.ticket", tid, "action_confirm", rating=2, confirmed=True, note="Refill was late.")
        self.assertEqual(res["state"], "closed")
        self.assertTrue(res["low_rating"])
        self.assertTrue(res["followup_due"])
        # Reopen -> reassign -> resolve -> auto-close after 3 days
        self.assertEqual(self.act_err("technician", "padcare.service.ticket", tid, "action_reopen", reason="x")["name"], AE)
        self.assertEqual(self.act_err("cs", "padcare.service.ticket", tid, "action_reopen", reason="")["name"], VE)
        res = self.act("cs", "padcare.service.ticket", tid, "action_reopen", reason="Issue recurred after close.")
        self.assertEqual(res["state"], "reopened")
        rec = self.read("admin", "padcare.service.ticket", tid, ["reopened_count", "rating"])
        self.assertEqual(rec["reopened_count"], 1)
        self.assertEqual(rec["rating"], 0)
        self.act("supervisor", "padcare.service.ticket", tid, "action_assign", mode="next_visit", technician_id=self.ashish["id"])
        self.act("technician", "padcare.service.ticket", tid, "action_start")
        self.act("technician", "padcare.service.ticket", tid, "action_resolve", root_cause_code="dispenser_jam", resolution_summary="Cleared jam and tested dispenser.", proof_photo=True, service_card_ref="SC-00001")
        self.assertEqual(self.act_err("ops", "padcare.service.ticket", tid, "action_auto_close", now=dt(1))["name"], UE)
        res = self.act("ops", "padcare.service.ticket", tid, "action_auto_close", now=dt(4))
        self.assertEqual(res["state"], "closed")
        self.assertTrue(res["auto_closed"])
        # ---- Unlinked + unknown requester path --------------------------------
        unk = cs.ok("padcare.service.ticket", "create", [{
            "customer_id": self.customers["orbit"], "site_name": "Orbit Corp - Annexe", "category": "bin_damage",
            "description": "Anonymous caller reported a cracked bin lid at the Annexe reception.",
            "channel": "internal",
        }])
        uid_t = unk if isinstance(unk, int) else unk["id"]
        rec = self.read("admin", "padcare.service.ticket", uid_t, ["requester_verified", "queue", "unlinked_flag", "requester_name", "state"])
        self.assertFalse(rec["requester_verified"])
        self.assertEqual(rec["queue"], "kam")
        self.assertTrue(rec["unlinked_flag"])
        self.assertEqual(rec["requester_name"], "Unknown requester")
        # unverified requester can only be routed to KAM
        self.assertEqual(self.act_err("cs", "padcare.service.ticket", uid_t, "action_route", queue="customer_support", owner_id=self.uids["cs"])["name"], VE)
        self.act("cs", "padcare.service.ticket", uid_t, "action_route", queue="kam", owner_id=self.uids["cs"])
        self.act("supervisor", "padcare.service.ticket", uid_t, "action_assign", mode="next_visit", technician_id=self.ashish["id"])
        self.act("technician", "padcare.service.ticket", uid_t, "action_start")
        self.act("technician", "padcare.service.ticket", uid_t, "action_resolve", root_cause_code="damage", resolution_summary="Lid replaced from van stock.", proof_photo=True, service_card_ref="SC-00001")
        self.assertEqual(self.act_err("cs", "padcare.service.ticket", uid_t, "action_confirm", rating=5)["name"], UE)
        self.assertEqual(self.act_err("technician", "padcare.service.ticket", uid_t, "action_accept_unlinked", reason="x")["name"], AE)
        self.assertEqual(self.act_err("cs", "padcare.service.ticket", uid_t, "action_accept_unlinked", reason="")["name"], VE)
        res = self.act("cs", "padcare.service.ticket", uid_t, "action_accept_unlinked", reason="KAM confirmed walk-in report from the Annexe facility desk.")
        self.assertTrue(res["ok"])
        res = self.act("cs", "padcare.service.ticket", uid_t, "action_confirm", rating=5, confirmed=True)
        self.assertEqual(res["state"], "closed")
        self.assertFalse(res["low_rating"])
        # ---- TAT / SLA escalation ladder 50 / 100 / 150% ----------------------
        sla_t = cs.ok("padcare.service.ticket", "create", [{
            "customer_id": self.customers["deccan"], "category": "other", "sale_order_id": self.sale_order_for(self.customers["deccan"])["id"],
            "description": "Client asked for a demo of the new liner dispenser.", "requester_name": "Deccan Ops", "requester_phone": "9822007766",
        }])
        sid = sla_t if isinstance(sla_t, int) else sla_t["id"]
        out = self.act("cs", "padcare.service.ticket", sid, "action_check_sla", now=dt(0, 25 * 60))
        self.assertGreaterEqual(out["ratio"], 0.5)
        self.assertLess(out["ratio"], 1.0)
        rec = self.read("admin", "padcare.service.ticket", sid, ["sla_reminder_sent", "tat_status", "escalation_level", "state"])
        self.assertTrue(rec["sla_reminder_sent"])
        self.assertEqual(rec["tat_status"], "within_tat")
        self.assertEqual(rec["state"], "open")
        out = self.act("cs", "padcare.service.ticket", sid, "action_check_sla", now=dt(0, 49 * 60))
        self.assertEqual(out["tat_status"], "tat_breached")
        self.assertEqual(out["state"], "escalated")
        self.assertGreaterEqual(out["escalation_level"], 2)
        out = self.act("cs", "padcare.service.ticket", sid, "action_check_sla", now=dt(0, 73 * 60))
        self.assertEqual(out["escalation_level"], 3)
        rec = self.read("admin", "padcare.service.ticket", sid, ["escalated_to_id", "escalated_at"])
        self.assertTrue(rec["escalated_to_id"])
        sweep = cs.ok("padcare.service.ticket", "check_all_sla", [], {"now": dt(10)})
        self.assertIsInstance(sweep, list)
        self.assertGreaterEqual(len(sweep), 1)

    # ================================================================== 06 WF-09
    def test_06_field_day_service_card_waste_trip_and_beat(self):
        ops, sup, whs, tech = (self.c[k] for k in ("ops", "supervisor", "warehouse", "technician"))
        adm = self.c["admin"]
        beat = adm.search_read("padcare.field.beat", [["state", "=", "published"]], ["id"])[0]
        vehicle = self.vehicles[0]
        # ---- Fresh field day planning -> route -> load -> field -> close -----
        day = ops.ok("padcare.field.day", "create", [{"day_date": iso(0), "beat_id": beat["id"], "technician_id": self.ashish["id"], "vehicle_id": vehicle["id"]}])
        day_id = day if isinstance(day, int) else day["id"]
        rec = self.read("admin", "padcare.field.day", day_id, ["state", "name", "planned_stops"])
        self.assertEqual(rec["state"], "planning")
        self.assertRegex(rec["name"], r"^FD-\d{4}$")
        self.assertEqual(self.act_err("ops", "padcare.field.day", day_id, "action_publish_route")["name"], VE)
        # Pick a customer whose SO is still Onboarded/Installed so the first completed service
        # can move it to In Service (other suites mutate individual customers' orders).
        ready_sos = adm.search_read("padcare.sale.order", [["state", "in", ["onboarded", "installed"]]],
                                    ["id", "customer_id", "state"], order="id desc", limit=1)
        self.assertTrue(ready_sos, "expected at least one onboarded/installed sales order")
        svc_cust = ready_sos[0]["customer_id"][0]
        s1 = ops.ok("padcare.field.stop", "create", [{"day_id": day_id, "customer_id": svc_cust, "site_name": "Service Handover Test Site", "sequence": 1, "eta": "09:30"}])
        s1_id = s1 if isinstance(s1, int) else s1["id"]
        s2 = ops.ok("padcare.field.stop", "create", [{"day_id": day_id, "customer_id": self.customers["novatech"], "site_name": "NovaTech - Test Wing", "sequence": 2, "eta": "10:30"}])
        s2_id = s2 if isinstance(s2, int) else s2["id"]
        # A stop cannot start while the field day is still in Planning.
        self.assertEqual(self.act_err("supervisor", "padcare.field.stop", s1_id, "action_start")["name"], UE)
        res = self.act("ops", "padcare.field.day", day_id, "action_publish_route")
        self.assertEqual(res["state"], "route_published")
        # Load handover gates
        self.assertEqual(self.act_err("warehouse", "padcare.field.day", day_id, "action_load_handover", challan_no="")["name"], VE)
        self.assertEqual(self.act_err("warehouse", "padcare.field.day", day_id, "action_load_handover", challan_no="DC-FD-1", ppe_issued=False, accessories_checked=True, load_ack=True)["name"], VE)
        self.assertEqual(self.act_err("warehouse", "padcare.field.day", day_id, "action_load_handover", challan_no="DC-FD-1", ppe_issued=True, accessories_checked=False, load_ack=True)["name"], VE)
        self.assertEqual(self.act_err("warehouse", "padcare.field.day", day_id, "action_load_handover", challan_no="DC-FD-1", ppe_issued=True, accessories_checked=True, load_ack=False)["name"], VE)
        res = self.act("warehouse", "padcare.field.day", day_id, "action_load_handover", challan_no="DC-FD-1", ppe_issued=True,
                       accessories_checked=True, load_ack=True, liner_qty=5, pad_qty=6, accessory_qty=3, buffer_qty=1)
        self.assertEqual(res["state"], "loaded")
        # Depart: role-gated, technician (or supervisor) only
        self.assertEqual(self.act_err("ops", "padcare.field.day", day_id, "action_depart")["name"], AE)
        res = self.act("technician", "padcare.field.day", day_id, "action_depart")
        self.assertEqual(res["state"], "in_field")
        # ---- Stops + service card validation ----------------------------------
        # Day is In Field now, so the planned stop can be started.
        res = self.act("supervisor", "padcare.field.stop", s1_id, "action_start")
        self.assertEqual(res["status"], "in_progress")
        self.assertEqual(self.act_err("supervisor", "padcare.field.stop", s1_id, "action_start")["name"], UE)
        card = sup.ok("padcare.service.card", "create", [{"stop_id": s1_id, "service_mode": "bin_to_bin", "consumables_used": 4}])
        card_id = card if isinstance(card, int) else card["id"]
        rec = self.read("admin", "padcare.service.card", card_id, ["name", "complete", "day_id", "technician_id"])
        self.assertEqual(rec["name"][:3], "SC-")
        self.assertFalse(rec["complete"])
        # One card per stop
        err = sup.err("padcare.service.card", "create", [{"stop_id": s1_id}])
        self.assertEqual(err["name"], VE)
        # Incomplete card cannot validate
        err = self.act_err("supervisor", "padcare.service.card", card_id, "action_validate")
        self.assertEqual(err["name"], VE)
        sup.ok("padcare.service.card", "write", [[card_id]], {"vals": {"asset_inspected": True, "proof_photo": True,
                                                                   "client_signature": "Farah Khan", "spoc_name": "Farah Khan",
                                                                   "asset_condition": "damaged"}})
        err = self.act_err("supervisor", "padcare.service.card", card_id, "action_validate")
        self.assertEqual(err["name"], VE)
        self.assertIn("damage", err["message"].lower())
        sup.ok("padcare.service.card", "write", [[card_id]], {"vals": {"asset_condition": "ok", "device_failure": True, "remarks": ""}})
        err = self.act_err("technician", "padcare.service.card", card_id, "action_validate")
        self.assertEqual(err["name"], VE)
        sup.ok("padcare.service.card", "write", [[card_id]], {"vals": {"remarks": "Device failure: dispenser motor stalled; escalated to supervisor."}})
        res = self.act("supervisor", "padcare.service.card", card_id, "action_validate")
        self.assertTrue(res["complete"])
        self.assertEqual(res["stop_status"], "completed")
        rec = self.read("admin", "padcare.service.card", card_id, ["complete", "captured_by_sup"])
        self.assertTrue(rec["complete"])
        self.assertTrue(rec["captured_by_sup"])
        # Completed card is locked
        self.assertEqual(sup.err("padcare.service.card", "write", [[card_id]], {"vals": {"remarks": "edit"}})["name"], UE)
        # Stop completed + billable, day recounted, first service moves SO to in_service
        stop1 = self.read("admin", "padcare.field.stop", s1_id, ["status", "billable", "service_card_id"])
        self.assertEqual(stop1["status"], "completed")
        self.assertTrue(stop1["billable"])
        self.assertEqual(stop1["service_card_id"][0], card_id)
        day_rec = self.read("admin", "padcare.field.day", day_id, ["planned_stops", "completed_stops", "missed_stops", "billable_stops"])
        self.assertEqual((day_rec["planned_stops"], day_rec["completed_stops"], day_rec["missed_stops"], day_rec["billable_stops"]), (2, 1, 0, 1))
        svc_sos = adm.search_read("padcare.sale.order", [["customer_id", "=", svc_cust],
                                                          ["state", "=", "in_service"]], ["id", "state", "name"])
        self.assertTrue(svc_sos, "first completed service should move the sales order to In Service")
        # Missed stop gates
        self.assertEqual(self.act_err("supervisor", "padcare.field.stop", s2_id, "action_mark_missed", reason_code="bogus", reschedule_date=iso(2))["name"], VE)
        self.assertEqual(self.act_err("supervisor", "padcare.field.stop", s2_id, "action_mark_missed", reason_code="site_closed", reschedule_date="")["name"], VE)
        res = self.act("supervisor", "padcare.field.stop", s2_id, "action_mark_missed", reason_code="client_unavailable", notes="SPOC absent.", reschedule_date=iso(2))
        self.assertEqual(res["status"], "missed")
        # Close gates
        res = self.act("supervisor", "padcare.field.day", day_id, "action_start_closing")
        self.assertEqual(res["state"], "closing")
        self.assertEqual(self.act_err("supervisor", "padcare.field.day", day_id, "action_close", consumed_qty=1, returned_qty=1)["name"], VE)
        self.assertEqual(self.act_err("technician", "padcare.field.day", day_id, "action_close")["name"], AE)
        res = self.act("supervisor", "padcare.field.day", day_id, "action_close", consumed_qty=5, returned_qty=10, notes="One missed stop rescheduled.")
        self.assertEqual(res["state"], "closed_with_exceptions")
        self.assertTrue(res["exceptions"])
        self.assertEqual(res["billable_stops"], 1)
        rec = self.read("admin", "padcare.field.day", day_id, ["exceptions_summary", "closed_on", "consumed_qty", "returned_qty"])
        self.assertIn("missed", rec["exceptions_summary"].lower())
        self.assertTrue(rec["closed_on"])
        # Closed day rejects new stops and cards
        self.assertEqual(ops.err("padcare.field.stop", "create", [{"day_id": day_id, "site_name": "Too Late"}])["name"], UE)
        self.assertEqual(sup.err("padcare.service.card", "create", [{"stop_id": s2_id}])["name"], UE)

        # ---- Seeded in-field day: device-failure card by supervisor ----------
        seeded_day = adm.search_read("padcare.field.day", [["state", "=", "in_field"]], ["id", "day_date"])[0]
        seeded_stops = adm.search_read("padcare.field.stop", [["day_id", "=", seeded_day["id"]], ["status", "=", "planned"]], ["id", "sequence"], order="sequence")
        self.assertTrue(seeded_stops)
        planned_stop = seeded_stops[0]["id"]
        df_card = tech.ok("padcare.service.card", "create", [{
            "stop_id": planned_stop, "asset_inspected": True, "proof_photo": True, "client_signature": "Site SPOC",
            "device_failure": True, "remarks": "",
        }])
        df_id = df_card if isinstance(df_card, int) else df_card["id"]
        self.assertEqual(self.act_err("technician", "padcare.service.card", df_id, "action_validate")["name"], VE)
        tech.ok("padcare.service.card", "write", [[df_id]], {"vals": {"remarks": "Device failure: motor jammed during refill."}})
        self.assertEqual(self.act_err("technician", "padcare.service.card", df_id, "action_validate")["name"], VE)
        res = self.act("supervisor", "padcare.service.card", df_id, "action_validate")
        self.assertTrue(res["complete"])

        # ---- Waste bags: tag, weighing, overweight, mixed rejection, site total ----
        seeded_completed = adm.search_read("padcare.field.stop", [["day_id", "=", seeded_day["id"]], ["status", "=", "completed"]], ["id"], limit=1)[0]["id"]
        bag1 = tech.ok("padcare.waste.bag", "create", [{"stop_id": seeded_completed, "site_name": "FieldOS Waste Test", "weight_kg": 19.0, "customer_id": self.customers["greenleaf"]}])
        bag1_id = bag1 if isinstance(bag1, int) else bag1["id"]
        rec = self.read("admin", "padcare.waste.bag", bag1_id, ["tag", "weighed", "weighed_at_warehouse", "overweight", "sequence", "collection_date", "day_id"])
        self.assertFalse(rec["weighed"])
        self.assertFalse(rec["weighed_at_warehouse"])
        self.assertFalse(rec["overweight"])
        self.assertEqual(rec["day_id"][0], seeded_day["id"])
        self.assertTrue(rec["tag"].startswith("WB-FIELDOSWASTE-"))
        self.assertEqual(self.act_err("technician", "padcare.waste.bag", bag1_id, "action_weigh", weight_kg=19.0)["name"], AE)
        self.assertEqual(self.act_err("warehouse", "padcare.waste.bag", bag1_id, "action_weigh", weight_kg=0)["name"], VE)
        self.assertEqual(self.act_err("warehouse", "padcare.waste.bag", bag1_id, "action_weigh", weight_kg=19.0, mixed=True, mixed_reason="Mixed with plastic")["name"], VE)
        res = self.act("warehouse", "padcare.waste.bag", bag1_id, "action_weigh", weight_kg=20.5)
        self.assertTrue(res["overweight"])
        self.assertTrue(res["secondary_transport"])
        self.assertEqual(res["tag"], "WB-FIELDOSWASTE-%s-%s-20P5KG" % (rec["collection_date"].replace("-", ""), rec["sequence"]))
        # Second bag created already overweight by weight, rejected as mixed
        bag2 = tech.ok("padcare.waste.bag", "create", [{"stop_id": seeded_completed, "site_name": "FieldOS Waste Test", "weight_kg": 25.0, "customer_id": self.customers["greenleaf"]}])
        bag2_id = bag2 if isinstance(bag2, int) else bag2["id"]
        rec2 = self.read("admin", "padcare.waste.bag", bag2_id, ["overweight", "secondary_transport", "mixed_rejected"])
        self.assertTrue(rec2["overweight"])
        self.assertTrue(rec2["secondary_transport"])
        self.assertEqual(self.act_err("warehouse", "padcare.waste.bag", bag2_id, "action_reject_mixed", reason="")["name"], VE)
        res = self.act("warehouse", "padcare.waste.bag", bag2_id, "action_reject_mixed", reason="Mixed waste (pads with paper); rejected at intake.")
        self.assertTrue(res["mixed_rejected"])
        total = self.c["admin"].ok("padcare.waste.bag", "site_total", [], {"site_name": "FieldOS Waste Test"})
        self.assertAlmostEqual(total, 20.5, places=3)
        # site_total excludes rejected bags even when asked by customer
        total_cust = self.c["admin"].ok("padcare.waste.bag", "site_total", [], {"customer_id": self.customers["greenleaf"], "site_name": "FieldOS Waste Test"})
        self.assertAlmostEqual(total_cust, 20.5, places=3)
        # bag requires a site
        self.assertEqual(tech.err("padcare.waste.bag", "create", [{"weight_kg": 3}])["name"], VE)

        # ---- Trip logs (PAR-912) ----------------------------------------------
        base_trip = {"day_id": seeded_day["id"], "stop_id": seeded_completed, "mode": "own_vehicle",
                     "start_at": "%s 08:00:00" % seeded_day["day_date"], "distance_km": 6.5,
                     "purpose": "Pashan hub to site and back"}
        self.assertEqual(tech.err("padcare.trip.log", "create", [{"mode": "own_vehicle", "start_at": dt(0), "distance_km": 5, "purpose": "x"}])["name"], VE)
        cross = dict(base_trip, stop_id=s2_id)
        self.assertEqual(tech.err("padcare.trip.log", "create", [cross])["name"], VE)
        self.assertEqual(tech.err("padcare.trip.log", "create", [dict(base_trip, distance_km=0)])["name"], VE)
        self.assertEqual(tech.err("padcare.trip.log", "create", [dict(base_trip, purpose="")])["name"], VE)
        self.assertEqual(tech.err("padcare.trip.log", "create", [dict(base_trip, fuel_cost=0)])["name"], VE)
        self.assertEqual(tech.err("padcare.trip.log", "create", [dict(base_trip, mode="ola", fare=0)])["name"], VE)
        self.assertEqual(tech.err("padcare.trip.log", "create", [dict(base_trip, fuel_cost=100, breakdown=True)])["name"], VE)
        self.assertEqual(tech.err("padcare.trip.log", "create", [dict(base_trip, fuel_cost=100, breakdown=True, alternate_mode="Auto")])["name"], VE)
        trip = tech.ok("padcare.trip.log", "create", [dict(base_trip, fuel_cost=100.0, breakdown=True, alternate_mode="Auto", resequenced=True, receipt_attached=False)])
        trip_id = trip if isinstance(trip, int) else trip["id"]
        rec = self.read("admin", "padcare.trip.log", trip_id, ["name", "technician_id", "receipt_flagged", "receipt_attached", "end_at"])
        self.assertTrue(rec["receipt_flagged"])
        self.assertEqual(rec["technician_id"][0], self.ashish["id"])
        self.assertFalse(rec["end_at"])
        self.assertRegex(rec["name"], r"^TRIP-\d{5}$")
        self.assertEqual(self.act_err("warehouse", "padcare.trip.log", trip_id, "action_end", end_at="%s 09:30:00" % seeded_day["day_date"])["name"], AE)
        self.assertEqual(self.act_err("technician", "padcare.trip.log", trip_id, "action_end", end_at="%s 07:00:00" % seeded_day["day_date"])["name"], VE)
        res = self.act("technician", "padcare.trip.log", trip_id, "action_end", end_at="%s 09:30:00" % seeded_day["day_date"], distance_km=7.2, receipt_attached=False, notes="Receipt pending from fuel station.")
        self.assertTrue(res["receipt_flagged"])
        self.assertEqual(self.act_err("technician", "padcare.trip.log", trip_id, "action_end", end_at="%s 10:00:00" % seeded_day["day_date"])["name"], UE)
        # trips cannot be logged on a closed day
        closed_trip = tech.err("padcare.trip.log", "create", [{
            "day_id": day_id, "stop_id": s1_id, "mode": "own_vehicle", "start_at": "%s 08:00:00" % iso(0),
            "distance_km": 3.0, "fuel_cost": 50.0, "purpose": "Trip on closed day",
        }])
        self.assertEqual(closed_trip["name"], UE)
        # missing-receipt flag works on an open trip
        res = self.act("technician", "padcare.trip.log", trip_id, "action_flag_no_receipt", note="Fuel bill misplaced.")
        self.assertTrue(res["receipt_flagged"])

        # ---- Beat lock + post-lock deviation + coverage gaps ------------------
        res = self.act("ops", "padcare.field.beat", beat["id"], "action_lock")
        self.assertEqual(res["state"], "locked")
        self.assertEqual(self.act_err("ops", "padcare.field.beat", beat["id"], "action_publish")["name"], UE)
        self.assertEqual(self.act_err("ops", "padcare.field.beat", beat["id"], "action_log_deviation", note="")["name"], VE)
        res = self.act("ops", "padcare.field.beat", beat["id"], "action_log_deviation", note="Added urgent collection stop at Balaji.")
        self.assertTrue(res["ok"])
        brec = self.read("admin", "padcare.field.beat", beat["id"], ["deviation_log", "state"])
        self.assertIn("urgent collection stop", brec["deviation_log"])
        gaps = self.c["admin"].ok("padcare.field.beat", "coverage_gaps", [], {})
        self.assertIsInstance(gaps, list)

    # ================================================================== 07 views + dotted domains
    def test_07_views_dotted_domains_and_fields(self):
        adm = self.c["admin"]
        # list + form archs parse as XML for every FieldOS window action
        for xmlid in FIELD_ACTIONS:
            res = adm.action(xmlid)[1]["result"]
            for view in res["views"]:
                arch = view.get("arch") or ""
                try:
                    ET.fromstring("<root>" + arch + "</root>")
                except ET.ParseError as exc:
                    self.fail("%s %s arch is not valid XML: %s" % (xmlid, view.get("type"), exc))
        for model in FIELD_MODELS:
            meta = adm.ok(model, "fields_get", [], {})
            self.assertIsInstance(meta, dict, model)
            self.assertGreater(len(meta), 5, model)
        # Dotted-path domains (1, 2 and 3 hops) work through JSON-RPC web_search_read
        tech_uid = self.uids["technician"]
        res = adm.ok("padcare.installation", "web_search_read", [], {
            "domain": [["technician_id.user_id", "=", tech_uid]], "fields": ["id", "technician_id", "state"]})
        self.assertIsInstance(res, dict)
        self.assertIn("records", res)
        self.assertGreaterEqual(res["length"], 2)
        for r in res["records"]:
            self.assertEqual(r["technician_id"][0], self.ashish["id"])
        res = adm.ok("padcare.field.stop", "web_search_read", [], {
            "domain": [["day_id.technician_id.user_id", "=", tech_uid]], "fields": ["id", "day_id", "site_name"], "limit": 100})
        self.assertGreaterEqual(res["length"], 4)
        res = adm.ok("padcare.waste.bag", "web_search_read", [], {
            "domain": [["stop_id.day_id.technician_id.user_id", "=", tech_uid]], "fields": ["id", "tag"], "limit": 100})
        self.assertGreaterEqual(res["length"], 2)
        # name_search works for m2o fields used by the FieldOS forms
        names = adm.ok("padcare.field.technician", "name_search", [], {"name": "Ashish", "limit": 10})
        self.assertTrue(any("Ashish" in n[1] for n in names), names)
        # Technician isolation survives web_search_read (rules apply to the caller's uid)
        tech = self.c["technician"]
        rows = tech.ok("padcare.installation", "web_search_read", [], {"domain": [], "fields": ["id", "technician_id"], "limit": 100})
        self.assertLess(rows["length"], adm.ok("padcare.installation", "search_count", [], {"domain": []}))


if __name__ == "__main__":
    unittest.main()
