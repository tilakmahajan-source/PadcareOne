"""Demo seed for PadCareOne ERP.

Data follows the Workflow Studio demo scenarios: 7 Logos + IFMs, 5 registry addresses,
5 products, 6 customers (CUST-00001..6) and their Sales Orders / Onboardings created
through the real wizard methods under the real role environments (so ACLs, record rules,
tracking, chatter and Zoho sync flags are all exercised exactly as in production use).
"""
import datetime

from ..orm import Env
from . import security_data

PW = "padcare@123"


class Ctx:
    def __init__(self, cr, sec):
        self.cr = cr
        u = sec["users"]
        self.uids = {k: v for k, v in u.items() if k != "__system__"}
        self.onb = Env(cr, u["onboarding"])
        self.leg = Env(cr, u["legal"])
        self.cs = Env(cr, u["cs"])
        self.fin = Env(cr, u["finance"])
        self.ceo = Env(cr, u["ceo"])
        self.admin = Env(cr, u["admin"])
        self.tech = Env(cr, u["technician"])
        self.sup = Env(cr, u["supervisor"])
        self.ops = Env(cr, u["ops"])
        self.whs = Env(cr, u["warehouse"])
        self.su = Env(cr, 1, True)
        self.logos, self.ifms, self.addrs, self.prods = [], [], [], {}
        self.agreements, self.customers, self.sos, self.onboardings = {}, {}, {}, {}
        self.field = {}

    # ---- helpers -----------------------------------------------------------
    def pline(self, code, qty, rate=None, name=None, billing=None):
        p = self.prods[code]
        return {"product_id": p.id, "name": name or p.name, "billing_type": billing or p.billing_type,
                "qty": qty, "rate": p.default_rate if rate is None else rate}

    def make_customer(self, key, vals, docs):
        cid = self.onb["padcare.customer"].create_from_wizard(vals, docs)
        self.customers[key] = cid
        return self.onb["padcare.customer"].browse([cid])

    def make_agreement(self, key, vals):
        rec = self.onb["padcare.agreement"].create(vals)
        self.agreements[key] = rec.id
        return rec

    def make_so(self, key, vals, docs, allocations=None):
        sid = self.onb["padcare.sale.order"].create_from_wizard(vals, docs)
        so = self.onb["padcare.sale.order"].browse([sid])
        self.sos[key] = sid
        if allocations is not None:
            rows = allocations(so)
            so.action_set_allocations(True, rows)
        act = so.action_start_onboarding()
        self.onboardings[key] = act["res_id"]
        return so

    def onboard(self, role, key):
        env = {"onb": self.onb, "leg": self.leg, "cs": self.cs, "fin": self.fin}[role]
        return env["padcare.onboarding"].browse([self.onboardings[key]])


def _masters(c):
    onb = c.onb
    logos = [
        ("NovaTech Systems", "Information Technology", "active"),
        ("Kaveri Textiles", "Textiles & Manufacturing", "active"),
        ("Shree Balaji Hospitals", "Healthcare", "active"),
        ("GreenLeaf Foods", "Food Processing", "active"),
        ("Orbit Corp Services", "Facility Services", "active"),
        ("Deccan Retail Ventures", "Retail", "active"),
        ("Zenith PolyChem", "Chemicals", "prospect"),
    ]
    for name, industry, status in logos:
        c.logos.append(onb["padcare.logo"].create({
            "name": name, "industry": industry, "status": status,
            "account_manager_id": c.uids["onboarding"],
            "notes": "Account managed by Meera Joshi (Onboarding Lead).",
        }))
    ifms = [
        ("NovaTech IFM Services", "ifm@novatech.example", "West India"),
        ("Kaveri Facility Management", "ifm@kaveri.example", "South India"),
        ("Balaji Support Services", "ifm@balajihosp.example", "West India"),
        ("GreenLeaf IFM", "ifm@greenleaf.example", "West India"),
        ("Orbit FM Services", "ifm@orbitcorp.example", "West India"),
        ("Deccan Facility Ops", "ifm@deccanretail.example", "South India"),
        ("Zenith PolyChem IFM", "ifm@zenithpolychem.example", "West India"),
    ]
    for i, (name, email, region) in enumerate(ifms):
        c.ifms.append(onb["padcare.ifm"].create({
            "name": name, "logo_id": c.logos[i].id, "email": email, "region": region,
            "phone": "020-40001234", "notes": "Single point of contact for facility operations.",
        }))
    addrs = [
        ("NovaTech — Hinjewadi, Pune", "Tower B, Tech Park One, Hinjewadi Phase 2", "Near Blue Ridge Township", "Pune", "Maharashtra", "411057"),
        ("Kaveri — Peenya, Bengaluru", "Plot 44, Peenya Industrial Area", "Phase 1", "Bengaluru", "Karnataka", "560058"),
        ("Shree Balaji — Kothrud, Pune", "Survey 18, Kothrud", "Near Karve Road", "Pune", "Maharashtra", "411038"),
        ("GreenLeaf — Chakan, Pune", "Plot D-112, MIDC Chakan Phase II", "Tal. Khed", "Pune", "Maharashtra", "410501"),
        ("Orbit — Hinjewadi Phase 1, Pune", "Office 301, Blue Ridge Tower A", "Hinjewadi Phase 1", "Pune", "Maharashtra", "411057"),
    ]
    for label, l1, l2, city, state, pin in addrs:
        a = onb["padcare.address"].create({"label": label, "line1": l1, "line2": l2, "city": city, "state": state, "pincode": pin})
        a.action_validate()
        c.addrs.append(a)
    products = [
        ("PRD-BIN", "Sanitary Pad Disposal Bin (12L)", "Rental Hardware", "Rental", 450.0, "Wall-mounted sanitary pad disposal bin with liner."),
        ("PRD-VM", "Vending Machine (Sanitary Napkin Dispenser)", "Rental Hardware", "Rental", 1200.0, "Coin/QR vending machine for sanitary napkins."),
        ("PRD-REFILL", "Sanitary Napkin Refill Pack", "Consumables", "Recurring", 95.0, "Pack of 20 sanitary napkin refills."),
        ("PRD-SERVICE", "Sanitary Waste Processing Service", "Services", "Recurring", 75.0, "Scheduled collection, transport and safe disposal with compliance reporting."),
        ("PRD-BUYOUT", "Incinerator — Buyout Unit", "Buyout Hardware", "One-time", 18500.0, "On-site electric incinerator sold as a buyout unit."),
    ]
    for code, name, cat, bt, rate, desc in products:
        rec = onb["padcare.product"].create({
            "code": code, "name": name, "category": cat, "billing_type": bt, "default_rate": rate, "description": desc,
        })
        c.prods[code] = rec


def _cust_novatech(c):
    logo, ifm, addr = c.logos[0], c.ifms[0], c.addrs[0]
    cust = c.make_customer("novatech", {
        "name": "NovaTech Systems Pvt Ltd", "legal_name": "NovaTech Systems Private Limited",
        "industry": "IT & Software", "customer_type": "Enterprise", "contact_name": "Ananya Rao",
        "contact_designation": "Facilities Manager", "email": "ananya.rao@novatech.example",
        "phone": "9820011223", "logo_id": logo.id, "ifm_id": ifm.id,
        "acquisition_type": "New logo", "acquisition_notes": "Direct new logo — Hinjewadi campus rollout.",
        "address_mode": "new", "street": "Tower B, Tech Park One, Hinjewadi Phase 2",
        "street2": "Near Blue Ridge Township", "city": "Pune", "state": "Maharashtra", "zip": "411057",
        "address_validated": True, "gst_billing": "27AABCN1234F1Z5", "gst_same_as_billing": True,
        "gst_treatment": "Registered – Regular",
        "poc_name": "Ananya Rao", "poc_designation": "Facilities Manager",
        "poc_email": "ananya.rao@novatech.example", "poc_phone": "9820011223",
        "site_name": "NovaTech Hinjewadi Campus", "site_address": "Tower B, Tech Park One, Hinjewadi Phase 2",
        "site_city": "Pune", "site_state": "Maharashtra", "site_pincode": "411057",
        "site_poc_name": "Ananya Rao", "site_poc_phone": "9820011223",
    }, [
        {"kind": "KYC", "name": "PAN Card — NovaTech.pdf"},
        {"kind": "GST", "name": "GST Certificate — 27AABCN1234F1Z5.pdf"},
    ])
    agr = c.make_agreement("novatech", {
        "code": "AGR-0127_1227_00440", "name": "NovaTech Systems — Master Services Agreement",
        "customer_id": cust.id, "agreement_type": "master",
        "scope": "Sanitary waste management services — bins, vending machines and processing at the Hinjewadi campus.",
        "start_date": "2026-12-01", "end_date": "2027-11-30", "state": "active", "signed_on": "2026-12-01",
    })
    so = c.make_so("novatech", {
        "customer_id": cust.id, "po_received": True, "po_number": "PO-NS-2026-045", "po_date": "2026-12-18",
        "po_amount": 75600, "payment_terms": "Net 30", "invoice_email": "accounts@novatech.example",
        "cc_email": "ananya.rao@novatech.example", "place_of_supply": "Maharashtra", "gst_rate": "18",
        "reverse_charge": False, "contract_start": "2027-01-01", "months": 12, "verified": True,
        "products": [c.pline("PRD-BIN", 12), c.pline("PRD-SERVICE", 12)],
    }, [{"kind": "PO", "name": "Customer PO — PO-NS-2026-045.pdf"}])
    leg = c.onboard("leg", "novatech")
    leg.write({
        "legal_agreement_mode": "existing", "legal_existing_agreement_id": agr.id,
        "legal_execution_date": "2026-12-20", "legal_tat": "48 hours",
        "legal_remarks": "Existing master agreement AGR-0127_1227_00440 covers the Hinjewadi campus scope.",
    })
    leg.add_document("legal_doc", "Agreement / Scope", "Agreement_Scope_Hinjewadi.pdf")
    leg.action_approve()
    cs_o = c.onboard("cs", "novatech")
    cs_o.write({
        "cs_customer_verified": True, "cs_onboarding_poc_verified": True, "cs_finance_poc_verified": True,
        "cs_kam_name": "Sneha Kapoor", "cs_kam_email": "sneha.kapoor@padcareone.example",
        "cs_submission_type": "Soft_Copy_Portal", "cs_billing_type": "Monthly",
        "cs_invoice_email": "accounts@novatech.example", "cs_installation_plan": "Standard installation",
        "cs_onboarding_date": "2026-12-22", "cs_onboarding_mode": "On-site",
        "cs_service_requirements": "Daily collection of used sanitary pads from 12 bins; monthly compliance report.",
        "cs_custom_requirements": "Branded bin liners with the NovaTech logo.",
        "cs_review_confirmed": True, "cs_tat": "48 hours",
        "cs_notes": "Site walkthrough completed; POC briefed on bin usage.",
    })
    cs_o.add_document("cs_proof", "Proof_of_Onboarding", "Proof_of_Onboarding.pdf")
    cs_o.action_approve()
    fin_o = c.onboard("fin", "novatech")
    fin_o.write({
        "fin_initial_pocs_verified": True, "fin_billing_verified": True,
        "fin_gstin": "27AABCN1234F1Z5", "fin_pan": "AABCN1234F",
        "fin_invoice_readiness": "Ready for invoicing",
        "fin_tax_remarks": "GSTIN and PAN verified against the GST portal.",
        "fin_tat": "24 hours", "fin_remarks": "Invoice schedule aligned with monthly billing.",
    })
    fin_o.add_document("fin_invoice_doc", "Invoice_Submission_Doc", "Invoice_Submission_Doc.pdf")
    fin_o.add_document("fin_gst_doc", "GST_Certificate", "GST_Certificate.pdf")
    fin_o.add_document("fin_pan_doc", "PAN_Card", "PAN_Card.pdf")
    fin_o.action_approve()
    done = c.onboard("fin", "novatech")
    done.message_post(body="Kick-off call held with Ananya Rao. Bin installation scheduled for 28 Dec 2026.", message_type="note")
    done.message_post(body="Handover to Customer Success: monthly reporting cadence confirmed.", message_type="note")
    c.onb["padcare.customer"].browse([cust.id]).message_post(
        body="Customer onboarded — welcome pack and support contacts shared with Ananya Rao.", message_type="note")


def _cust_kaveri(c):
    cust = c.make_customer("kaveri", {
        "name": "Kaveri Textiles Ltd", "legal_name": "Kaveri Textiles Limited",
        "industry": "Textiles & Manufacturing", "customer_type": "Mid-Market", "contact_name": "Rahul Menon",
        "contact_designation": "Admin Head", "email": "rahul.menon@kaveri.example", "phone": "9845012345",
        "logo_id": c.logos[1].id, "ifm_id": c.ifms[1].id, "acquisition_type": "New logo",
        "acquisition_notes": "Inbound enquiry from the Peenya industrial cluster.",
        "address_mode": "existing", "address_id": c.addrs[1].id,
        "gst_billing": "29AABCK5678L1Z3", "gst_same_as_billing": True, "gst_treatment": "Registered – Regular",
        "poc_name": "Rahul Menon", "poc_designation": "Admin Head", "poc_email": "rahul.menon@kaveri.example",
        "poc_phone": "9845012345", "site_name": "Kaveri Unit 2 — Peenya",
        "site_address": "Plot 44, Peenya Industrial Area", "site_city": "Bengaluru", "site_state": "Karnataka",
        "site_pincode": "560058", "site_poc_name": "Rahul Menon", "site_poc_phone": "9845012345",
    }, [
        {"kind": "KYC", "name": "PAN Card — Kaveri Textiles.pdf"},
        {"kind": "GST", "name": "GST Certificate — 29AABCK5678L1Z3.pdf"},
    ])
    onb = c.onb
    c.sos["kaveri"] = onb["padcare.sale.order"].create_from_wizard({
        "customer_id": cust.id, "po_received": False, "po_number": "", "po_date": False, "po_amount": 0,
        "payment_terms": "Net 30", "invoice_email": "ap@kaveri.example", "cc_email": "rahul.menon@kaveri.example",
        "place_of_supply": "Karnataka", "gst_rate": "18", "reverse_charge": False,
        "contract_start": "2027-01-01", "months": 12, "verified": True,
        "products": [c.pline("PRD-BIN", 12), c.pline("PRD-SERVICE", 12)],
    }, [{"kind": "Email", "name": "Customer Email Confirmation.pdf"}])


def _cust_balaji(c):
    cust = c.make_customer("balaji", {
        "name": "Shree Balaji Hospitals", "legal_name": "Shree Balaji Hospitals & Research Centre LLP",
        "industry": "Healthcare", "customer_type": "Healthcare", "contact_name": "Dr. Meera Iyer",
        "contact_designation": "Chief Administrator", "email": "meera.iyer@balajihosp.example",
        "phone": "9822033445", "logo_id": c.logos[2].id, "ifm_id": c.ifms[2].id,
        "acquisition_type": "Buyout – Buyout Order",
        "acquisition_notes": "Replacing a third-party incinerator with the PadCareOne buyout unit.",
        "address_mode": "existing", "address_id": c.addrs[2].id,
        "gst_billing": "27AABCS9012H1Z7", "gst_same_as_billing": True, "gst_treatment": "Registered – Regular",
        "poc_name": "Dr. Meera Iyer", "poc_designation": "Chief Administrator",
        "poc_email": "meera.iyer@balajihosp.example", "poc_phone": "9822033445",
        "site_name": "Shree Balaji Hospital — Kothrud", "site_address": "Survey 18, Kothrud",
        "site_city": "Pune", "site_state": "Maharashtra", "site_pincode": "411038",
        "site_poc_name": "Dr. Meera Iyer", "site_poc_phone": "9822033445",
    }, [
        {"kind": "KYC", "name": "PAN Card — Shree Balaji Hospitals.pdf"},
        {"kind": "GST", "name": "GST Certificate — 27AABCS9012H1Z7.pdf"},
    ])
    agr = c.make_agreement("balaji", {
        "code": "AGR-0091_0825_00412", "name": "Shree Balaji Hospitals — Master Services Agreement",
        "customer_id": cust.id, "agreement_type": "master",
        "scope": "Disposal bins, incinerator and processing services across the Kothrud hospital campus.",
        "start_date": "2026-12-01", "end_date": "2027-11-30", "state": "active", "signed_on": "2026-12-01",
    })
    c.make_so("balaji", {
        "customer_id": cust.id, "po_received": True, "po_number": "PO-SBH-2026-118", "po_date": "2026-12-16",
        "po_amount": 218300, "payment_terms": "Net 30", "invoice_email": "finance@balajihosp.example",
        "cc_email": "meera.iyer@balajihosp.example", "place_of_supply": "Maharashtra", "gst_rate": "18",
        "reverse_charge": False, "contract_start": "2027-01-01", "months": 12, "verified": True,
        "products": [c.pline("PRD-BUYOUT", 1), c.pline("PRD-BIN", 10)],
    }, [{"kind": "PO", "name": "Customer PO — PO-SBH-2026-118.pdf"}])
    leg = c.onboard("leg", "balaji")
    leg.write({
        "legal_agreement_mode": "amendment", "legal_existing_agreement_id": agr.id,
        "legal_amendment_scope": "Add 10 disposal bins and replace incinerator with Buyout Unit — Incinerator under existing rate card.",
        "legal_execution_date": "2026-12-19", "legal_tat": "24 hours",
        "legal_remarks": "Amendment to master agreement AGR-0091_0825_00412.",
    })
    leg.add_document("legal_doc", "Agreement / Scope", "Amendment_Scope_Kothrud.pdf")
    leg.action_approve()
    leg.message_post(body="Amendment scope confirmed with hospital administration; Buyout Unit rollout approved.", message_type="note")


def _cust_greenleaf(c):
    cust = c.make_customer("greenleaf", {
        "name": "GreenLeaf Foods", "legal_name": "GreenLeaf Foods & Beverages Pvt Ltd",
        "industry": "Food Processing", "customer_type": "Enterprise", "contact_name": "Sneha Patil",
        "contact_designation": "Plant HR", "email": "sneha.patil@greenleaf.example", "phone": "9890011456",
        "logo_id": c.logos[3].id, "ifm_id": c.ifms[3].id, "acquisition_type": "Demo Customer",
        "acquisition_notes": "Demo units installed at the Chakan plant; converting to a paid contract.",
        "address_mode": "new", "street": "Plot D-112, MIDC Chakan Phase II", "street2": "Tal. Khed",
        "city": "Pune", "state": "Maharashtra", "zip": "410501", "address_validated": True,
        "gst_billing": "27AABCG3456M1Z9", "gst_same_as_billing": True, "gst_treatment": "Registered – Regular",
        "poc_name": "Sneha Patil", "poc_designation": "Plant HR", "poc_email": "sneha.patil@greenleaf.example",
        "poc_phone": "9890011456", "site_name": "GreenLeaf Plant — Chakan",
        "site_address": "Plot D-112, MIDC Chakan Phase II", "site_city": "Pune", "site_state": "Maharashtra",
        "site_pincode": "410501", "site_poc_name": "Sneha Patil", "site_poc_phone": "9890011456",
    }, [
        {"kind": "KYC", "name": "PAN Card — GreenLeaf Foods.pdf"},
        {"kind": "GST", "name": "GST Certificate — 27AABCG3456M1Z9.pdf"},
    ])
    c.make_so("greenleaf", {
        "customer_id": cust.id, "po_received": True, "po_number": "PO-GLF-2026-007", "po_date": "2026-12-12",
        "po_amount": 89208, "payment_terms": "Net 30", "invoice_email": "sneha.patil@greenleaf.example",
        "cc_email": "", "place_of_supply": "Maharashtra", "gst_rate": "18", "reverse_charge": False,
        "contract_start": "2027-01-01", "months": 12, "verified": True,
        "products": [c.pline("PRD-BIN", 12), c.pline("PRD-SERVICE", 12)],
    }, [{"kind": "PO", "name": "Customer PO — PO-GLF-2026-007.pdf"}])
    leg = c.onboard("leg", "greenleaf")
    leg.write({
        "legal_agreement_mode": "new", "legal_new_agreement_title": "GreenLeaf Foods — Master Services Agreement",
        "legal_execution_date": "2026-12-15", "legal_tat": "48 hours",
        "legal_remarks": "Demo conversion — new master agreement drafted by Legal.",
    })
    leg.add_document("legal_doc", "Agreement / Scope", "Agreement_Scope_Chakan.pdf")
    leg.action_approve()
    cs_o = c.onboard("cs", "greenleaf")
    cs_o.write({
        "cs_customer_verified": True, "cs_onboarding_poc_verified": True, "cs_finance_poc_verified": True,
        "cs_kam_name": "Sneha Kapoor", "cs_kam_email": "sneha.kapoor@padcareone.example",
        "cs_submission_type": "Hard_Copy_Ops", "cs_billing_type": "Quarterly",
        "cs_invoice_email": "sneha.patil@greenleaf.example", "cs_installation_plan": "Partial installation",
        "cs_onboarding_date": "2026-12-18", "cs_onboarding_mode": "Hybrid",
        "cs_service_requirements": "Bi-weekly collection from the Chakan plant; consolidated quarterly invoices.",
        "cs_custom_requirements": "", "cs_review_confirmed": True, "cs_tat": "48 hours",
        "cs_notes": "Demo units already installed; service handover pending finance sign-off.",
    })
    cs_o.add_document("cs_proof", "Proof_of_Onboarding", "Proof_of_Onboarding.pdf")
    cs_o.action_approve()
    fin_o = c.onboard("fin", "greenleaf")
    fin_o.write({"fin_initial_pocs_verified": True, "fin_billing_verified": True})


def _cust_orbit(c):
    cust = c.make_customer("orbit", {
        "name": "Orbit Corp Services", "legal_name": "Orbit Corp Services Pvt Ltd",
        "industry": "Facility Services", "customer_type": "Enterprise", "contact_name": "Farah Khan",
        "contact_designation": "Admin Lead", "email": "farah.khan@orbitcorp.example", "phone": "9911223344",
        "logo_id": c.logos[4].id, "ifm_id": c.ifms[4].id, "acquisition_type": "Existing – Existing Customer",
        "acquisition_ref": "AGR-0142_1126_00501",
        "acquisition_notes": "Multi-site rollout for HQ and Annexe under the existing master agreement.",
        "address_mode": "existing", "address_id": c.addrs[4].id,
        "gst_billing": "27AABCO7890N1Z2", "gst_same_as_billing": True, "gst_treatment": "Registered – Regular",
        "poc_name": "Farah Khan", "poc_designation": "Admin Lead", "poc_email": "farah.khan@orbitcorp.example",
        "poc_phone": "9911223344", "site_name": "Orbit Corp — HQ",
        "site_address": "Office 301, Blue Ridge Tower A", "site_city": "Pune", "site_state": "Maharashtra",
        "site_pincode": "411057", "site_poc_name": "Farah Khan", "site_poc_phone": "9911223344",
    }, [
        {"kind": "KYC", "name": "PAN Card — Orbit Corp Services.pdf"},
        {"kind": "GST", "name": "GST Certificate — 27AABCO7890N1Z2.pdf"},
    ])
    agr = c.make_agreement("orbit", {
        "code": "AGR-0142_1126_00501", "name": "Orbit Corp Services — Master Services Agreement",
        "customer_id": cust.id, "agreement_type": "master",
        "scope": "Multi-site disposal bins and vending machines — HQ and Annexe.",
        "start_date": "2026-12-01", "end_date": "2027-11-30", "state": "active", "signed_on": "2026-12-01",
    })

    def allocs(so):
        lines = list(so.line_ids)
        bin_line, vm_line = lines[0], lines[1]
        return [
            {"line_id": bin_line.id, "site": "Orbit Corp — HQ", "qty": 12},
            {"line_id": bin_line.id, "site": "Orbit Corp — Annexe", "qty": 8},
            {"line_id": vm_line.id, "site": "Orbit Corp — HQ", "qty": 6},
            {"line_id": vm_line.id, "site": "Orbit Corp — Annexe", "qty": 4},
        ]

    c.make_so("orbit", {
        "customer_id": cust.id, "po_received": True, "po_number": "PO-ORB-2026-091", "po_date": "2026-12-10",
        "po_amount": 297360, "payment_terms": "Net 30", "invoice_email": "accounts@orbitcorp.example",
        "cc_email": "farah.khan@orbitcorp.example", "place_of_supply": "Maharashtra", "gst_rate": "18",
        "reverse_charge": False, "contract_start": "2027-01-01", "months": 12, "verified": True,
        "products": [c.pline("PRD-BIN", 20), c.pline("PRD-VM", 10)],
    }, [{"kind": "PO", "name": "Customer PO — PO-ORB-2026-091.pdf"}], allocations=allocs)
    leg = c.onboard("leg", "orbit")
    leg.write({
        "legal_agreement_mode": "existing", "legal_existing_agreement_id": agr.id,
        "legal_sites": ["Orbit Corp — HQ", "Orbit Corp — Annexe"],
        "legal_execution_date": "2026-12-17", "legal_tat": "24 hours",
        "legal_remarks": "Covered under AGR-0142_1126_00501 — HQ and Annexe.",
    })
    leg.add_document("legal_doc", "Agreement / Scope", "Agreement_Scope_HQ_Annexe.pdf")
    leg.action_approve()
    cs_o = c.onboard("cs", "orbit")
    cs_o.write({
        "cs_customer_verified": True, "cs_onboarding_poc_verified": True, "cs_finance_poc_verified": True,
        "cs_kam_name": "Sneha Kapoor", "cs_kam_email": "sneha.kapoor@padcareone.example",
        "cs_submission_type": "Soft_Copy_Portal", "cs_billing_type": "Annual",
        "cs_invoice_email": "accounts@orbitcorp.example", "cs_installation_plan": "Multi-site rollout",
        "cs_onboarding_date": "2026-12-19", "cs_onboarding_mode": "On-site",
        "cs_service_requirements": "Daily servicing at HQ and Annexe; consolidated monthly MIS.",
        "cs_custom_requirements": "Two vending machines at the Annexe lobby.",
        "cs_review_confirmed": True, "cs_tat": "48 hours",
        "cs_notes": "Both sites visited; signage and bin locations confirmed.",
    })
    cs_o.add_document("cs_proof", "Proof_of_Onboarding", "Proof_of_Onboarding_Orbit.pdf")
    cs_o.action_approve()
    fin_o = c.onboard("fin", "orbit")
    fin_o.write({
        "fin_initial_pocs_verified": True, "fin_billing_verified": True,
        "fin_gstin": "27AABCO7890N1Z2", "fin_pan": "AABCO7890N",
        "fin_invoice_readiness": "Ready for invoicing",
        "fin_tax_remarks": "Multi-site billing split verified against sub-site allocations.",
        "fin_tat": "24 hours", "fin_remarks": "Annual billing with consolidated invoice.",
    })
    fin_o.add_document("fin_invoice_doc", "Invoice_Submission_Doc", "Invoice_Submission_Doc_Orbit.pdf")
    fin_o.add_document("fin_gst_doc", "GST_Certificate", "GST_Certificate_Orbit.pdf")
    fin_o.add_document("fin_pan_doc", "PAN_Card", "PAN_Card_Orbit.pdf")
    fin_o.action_approve()
    done = c.onboard("fin", "orbit")
    done.message_post(body="Multi-site kick-off completed for HQ and Annexe.", message_type="note")
    c.onb["padcare.customer"].browse([cust.id]).message_post(
        body="Onboarding completed for both sites — consolidated invoicing set up.", message_type="note")


def _cust_deccan(c):
    cust = c.make_customer("deccan", {
        "name": "Deccan Retail Ventures", "legal_name": "Deccan Retail Ventures Pvt Ltd",
        "industry": "Retail", "customer_type": "Enterprise", "contact_name": "Kiran Deshmukh",
        "contact_designation": "Finance Manager", "email": "kiran.deshmukh@deccanretail.example",
        "phone": "9700112233", "logo_id": c.logos[5].id, "ifm_id": c.ifms[5].id,
        "acquisition_type": "New logo",
        "acquisition_notes": "Bengaluru store rollout — billing entity in Maharashtra, store in Karnataka.",
        "address_mode": "new", "street": "2nd Floor, Prestige Central, MG Road", "street2": "Near Trinity Circle",
        "city": "Bengaluru", "state": "Karnataka", "zip": "560001", "address_validated": True,
        "gst_billing": "27AADCD5678G1Z3", "gst_same_as_billing": False, "gst_shipping": "29AADCD5678G1Z8",
        "gst_treatment": "Registered – Regular",
        "poc_name": "Kiran Deshmukh", "poc_designation": "Finance Manager",
        "poc_email": "kiran.deshmukh@deccanretail.example", "poc_phone": "9700112233",
        "site_name": "Deccan Retail — Bengaluru Store", "site_address": "Ground Floor, Prestige Central, MG Road",
        "site_city": "Bengaluru", "site_state": "Karnataka", "site_pincode": "560103",
        "site_poc_name": "Kiran Deshmukh", "site_poc_phone": "9700112233",
    }, [
        {"kind": "KYC", "name": "PAN Card — Deccan Retail Ventures.pdf"},
        {"kind": "GST", "name": "GST Certificate — 27AADCD5678G1Z3.pdf"},
    ])
    c.make_so("deccan", {
        "customer_id": cust.id, "po_received": True, "po_number": "PO-DRV-2026-033", "po_date": "2026-12-15",
        "po_amount": 75600, "payment_terms": "Net 30", "invoice_email": "ap@deccanretail.example",
        "cc_email": "kiran.deshmukh@deccanretail.example", "place_of_supply": "Karnataka", "gst_rate": "18",
        "reverse_charge": False, "contract_start": "2027-01-01", "months": 12, "verified": True,
        "products": [c.pline("PRD-BIN", 12), c.pline("PRD-SERVICE", 12)],
    }, [{"kind": "PO", "name": "Customer PO — PO-DRV-2026-033.pdf"}])
    leg = c.onboard("leg", "deccan")
    leg.write({
        "legal_agreement_mode": "new", "legal_new_agreement_title": "Deccan Retail Ventures — Master Services Agreement",
        "legal_remarks": "Billing GSTIN (Maharashtra) differs from shipping GSTIN (Karnataka) — tax review needed.",
    })
    leg.action_request_exception(
        "legal",
        "Awaiting signed agreement copy and GST certificate from the client; requesting approval to proceed on email confirmation.",
    )


def _order_ops(c):
    """Seed examples for post-onboarding operations (Renewal, Void, Short Close)."""
    onb = c.onb
    # NovaTech: renewal quote sent (ready for Onboarding team to confirm)
    so = onb["padcare.sale.order"].browse([c.sos["novatech"]])
    ren_id = so.action_create_renewal()["res_id"]
    onb["padcare.renewal.order"].browse([ren_id]).action_send_quote()
    # Kaveri: draft void request (submitted SO with no PO / no onboarding)
    kso = onb["padcare.sale.order"].browse([c.sos["kaveri"]])
    kso.action_create_void()
    # Orbit: short close submitted to the CEO for approval
    oso = onb["padcare.sale.order"].browse([c.sos["orbit"]])
    sc_id = oso.action_create_short_close()["res_id"]
    sc = onb["padcare.short.close"].browse([sc_id])
    sc.write({
        "effective_date": "2027-06-30", "reason": "customer_request",
        "remarks": "Customer requested early closure of the Annexe rollout; HQ sites continue until renewal review.",
    })
    sc.action_submit()


def _field_ops(c):
    """Seed FieldOS demo data through the real workflow methods (WF-03/07/09)."""
    today = datetime.date.today()

    def d(offset):
        return (today + datetime.timedelta(days=offset)).isoformat()

    def site(cust_id):
        cust = c.su["padcare.customer"].browse([cust_id])
        return {"customer_id": cust.id, "site_name": cust.site_name or cust.name,
                "site_address": cust.site_address or "", "city": cust.site_city or "Pune"}

    novatech = site(c.customers["novatech"])
    orbit = site(c.customers["orbit"])
    orbit_annexe = {"customer_id": c.customers["orbit"], "site_name": "Orbit Corp - Annexe",
                    "site_address": "Office 204, Blue Ridge Tower B, Baner", "city": "Pune"}
    greenleaf = site(c.customers["greenleaf"])
    balaji = site(c.customers["balaji"])

    # ---- Field setup: technicians, vehicles, beat plan ---------------------
    ashish = c.sup["padcare.field.technician"].create({
        "name": "Ashish Waghmore", "user_id": c.uids["technician"], "phone": "9822011122",
        "city": "Pune", "skills": "Bins, vending machines, waste collection", "ppe_issued": True,
        "notes": "Senior field technician - Pune West beat.",
    })
    rahul = c.sup["padcare.field.technician"].create({
        "name": "Rahul Jadhav", "phone": "9822033344", "city": "Pune",
        "skills": "Bins, accessories", "ppe_issued": True,
    })
    scooter = c.ops["padcare.field.vehicle"].create({
        "name": "PadCare Scooter 01", "vehicle_type": "two_wheeler", "registration_no": "MH 12 AB 1234",
        "capacity_kg": 45.0, "notes": "Waste collection two-wheeler with saddle bags.",
    })
    van = c.ops["padcare.field.vehicle"].create({
        "name": "PadCare Van 01", "vehicle_type": "van", "registration_no": "MH 12 CD 5678",
        "capacity_kg": 250.0, "notes": "Bulk liner and vending machine drops.",
    })
    c.field["technicians"] = {"ashish": ashish.id, "rahul": rahul.id}
    c.field["vehicles"] = {"scooter": scooter.id, "van": van.id}

    beat = c.ops["padcare.field.beat"].create({
        "beat_date": d(1), "zone": "Pune West - Baner / Pashan / Hinjewadi",
        "technician_id": ashish.id, "vehicle_id": scooter.id, "route_mode": "optimized",
        "notes": "Previous-day route plan covering the Pune West beat.",
    })
    for seq, (stop, eta, extra, freq) in enumerate([
        (greenleaf, "09:30", 0, "Weekly"),
        (novatech, "10:30", 0, "Weekly"),
        (orbit, "11:30", 1, "Weekly"),
        (orbit_annexe, "12:40", 0, "Weekly"),
        (balaji, "15:00", 0, "Fortnightly"),
    ], start=1):
        c.ops["padcare.field.beat.line"].create({
            "beat_id": beat.id, "customer_id": stop["customer_id"], "site_name": stop["site_name"],
            "site_address": stop["site_address"], "sequence": seq, "eta": eta,
            "stop_minutes": 30, "extra_locations": extra, "frequency": freq,
        })
    beat.action_publish()
    c.field["beat"] = beat.id

    # ---- WF-03: Installation for NovaTech (verified, awaiting OPS complete) -
    inst1 = c.ops["padcare.installation"].create({
        "sale_order_id": c.sos["novatech"], **novatech, "required_date": d(2),
        "asset_class": "Bins + Vending Machine", "required_qty": 12, "vm_required": True,
        "agreed_position": "Reception lobby - 2nd floor", "invoice_required": False,
        "remarks": "First installation against SO for the Hinjewadi campus.",
    })
    inst1 = c.whs["padcare.installation"].browse([inst1.id])
    inst1.action_reserve(reservation_ref="RES-NS-1226", reserved_qty=12,
                         reserved_serials="VM-NT-001, BIN-LOT-77", reservation_valid_till=d(7))
    inst1.action_dispatch(challan_no="DC-6981", challan_qty=12, challan_serials="VM-NT-001", challan_date=d(0))
    inst1 = c.sup["padcare.installation"].browse([inst1.id])
    inst1.action_record_survey(mounting_space=True, power=True, network="Airtel", network_type="Broadband",
                               extra_locations=0, gate_pass_required=False, survey_date=d(0),
                               entry_parameters="Visitor pass at main gate; carry ID proof.",
                               client_poc="Ananya Rao", estimated_minutes=60)
    inst1.action_schedule(install_date=d(2), install_time_slot="10:00 - 12:00")
    inst1 = c.ops["padcare.installation"].browse([inst1.id])
    inst1.action_plan_route(route_date=d(1), sequence=2, eta="10:30", stop_minutes=60,
                            technician_id=ashish.id, vehicle_id=scooter.id, route_mode="optimized")
    inst1 = c.sup["padcare.installation"].browse([inst1.id])
    inst1.action_assign_technician(technician_id=ashish.id, ppe_confirmed=True, load_ack=True,
                                   load_ack_challan_no="DC-6981")
    inst1 = c.tech["padcare.installation"].browse([inst1.id])
    inst1.action_start_installation()
    inst1.action_record_installation(installed_serials="VM-NT-001", installed_qty=12,
                                     client_signature="Ananya Rao", actual_position="Reception lobby - 2nd floor")
    inst1.action_capture_proof(site_photo=True, asset_photo=True, geotag="18.5913,73.7389",
                               receipt=True, geo_distance_m=42.0)
    inst1 = c.ops["padcare.installation"].browse([inst1.id])
    inst1.action_verify(approved=True)
    c.field["inst_verified"] = inst1.id

    # ---- WF-03: Installation for Orbit (technician assigned) ---------------
    inst2 = c.ops["padcare.installation"].create({
        "sale_order_id": c.sos["orbit"], **orbit, "required_date": d(3),
        "asset_class": "Bins + Vending Machine", "required_qty": 8, "vm_required": True,
        "agreed_position": "Main lobby, ground floor", "invoice_required": False,
        "remarks": "HQ rollout; Annexe installation follows separately.",
    })
    inst2 = c.whs["padcare.installation"].browse([inst2.id])
    inst2.action_reserve(reservation_ref="RES-ORB-1226", reserved_qty=8,
                         reserved_serials="VM-ORB-001, VM-ORB-002", reservation_valid_till=d(9))
    inst2.action_dispatch(challan_no="DC-6982", challan_qty=8, challan_serials="VM-ORB-001, VM-ORB-002", challan_date=d(0))
    inst2 = c.sup["padcare.installation"].browse([inst2.id])
    inst2.action_record_survey(mounting_space=True, power=True, network="JIO", network_type="Broadband",
                               extra_locations=1, gate_pass_required=True, survey_date=d(0),
                               entry_parameters="Tower B reception gate pass; 24x7 access with prior intimation.",
                               client_poc="Farah Khan", estimated_minutes=45)
    inst2.action_schedule(install_date=d(3), install_time_slot="11:00 - 13:00")
    inst2 = c.ops["padcare.installation"].browse([inst2.id])
    inst2.action_record_gate_pass(gate_pass_no="GP-BRT-2211", issuer="Blue Ridge Tower B Facility Desk",
                                  valid_from=d(2), valid_to=d(4))
    inst2.action_plan_route(route_date=d(2), sequence=3, eta="11:30", stop_minutes=65,
                            technician_id=ashish.id, vehicle_id=van.id, route_mode="optimized")
    inst2 = c.sup["padcare.installation"].browse([inst2.id])
    inst2.action_assign_technician(technician_id=ashish.id, ppe_confirmed=True, load_ack=True,
                                   load_ack_challan_no="DC-6982")
    c.field["inst_assigned"] = inst2.id

    # ---- WF-03: Installation for GreenLeaf (reservation pending) -----------
    inst3 = c.ops["padcare.installation"].create({
        "sale_order_id": c.sos["greenleaf"], **greenleaf, "required_date": d(5),
        "asset_class": "Bins", "required_qty": 12, "vm_required": False,
        "agreed_position": "Plant HR cabin corridor", "invoice_required": False,
        "remarks": "Awaiting stock reservation from the warehouse.",
    })
    c.field["inst_draft"] = inst3.id

    # ---- WF-07: Service tickets -------------------------------------------
    t1 = c.cs["padcare.service.ticket"].create({
        "customer_id": c.customers["novatech"], "site_name": novatech["site_name"],
        "site_address": novatech["site_address"], "sale_order_id": c.sos["novatech"],
        "asset_ref": "VM-NT-001", "channel": "whatsapp", "category": "refill",
        "description": "Vending machine dispenser is empty; refill required before the afternoon shift.",
        "requester_name": "Ananya Rao", "requester_phone": "9822001100", "priority": "high",
        "ps_note": "Requester is the verified site SPOC.",
    })
    t1 = c.cs["padcare.service.ticket"].browse([t1.id])
    t1.action_route(queue="customer_support", owner_id=c.uids["cs"])
    t1 = c.sup["padcare.service.ticket"].browse([t1.id])
    t1.action_assign(mode="ad_hoc_visit", technician_id=ashish.id, supervisor_approval=True,
                     note="Clubbed with the next scheduled visit to the Hinjewadi campus.")
    t1 = c.tech["padcare.service.ticket"].browse([t1.id])
    t1.action_start()
    t1.action_resolve(root_cause_code="consumable_empty",
                      resolution_summary="Vending machine refilled with two new pads; dispenser tested.",
                      proof_photo=True, service_card_ref="SC-00001", readings="2 pads dispensed on test")
    c.field["ticket_resolved"] = t1.id

    t2 = c.cs["padcare.service.ticket"].create({
        "customer_id": c.customers["orbit"], "site_name": orbit["site_name"],
        "site_address": orbit["site_address"], "sale_order_id": c.sos["orbit"],
        "channel": "phone", "category": "accessory_missing",
        "description": "Odour-control refill sachet is missing from the HQ lobby bin.",
        "requester_name": "Farah Khan", "requester_phone": "9911223344", "priority": "medium",
    })
    c.field["ticket_open"] = t2.id

    t3 = c.cs["padcare.service.ticket"].create({
        "customer_id": c.customers["novatech"], "site_name": novatech["site_name"],
        "site_address": novatech["site_address"], "channel": "internal", "category": "missed_visit",
        "description": "Anonymous caller reported that the Tuesday collection was missed at the Annexe desk.",
        "priority": "low",
    })
    c.field["ticket_unverified"] = t3.id

    # ---- WF-09: Field day in field with mixed stop outcomes ---------------
    day = c.ops["padcare.field.day"].create({
        "day_date": d(0), "beat_id": beat.id, "technician_id": ashish.id, "vehicle_id": scooter.id,
        "invoice_required": False,
    })
    day = c.ops["padcare.field.day"].browse([day.id])
    stop_ids = {}
    for seq, (stop, eta) in enumerate([
        (greenleaf, "09:30"), (novatech, "10:30"), (orbit, "11:30"), (orbit_annexe, "12:40"),
    ], start=1):
        st = c.ops["padcare.field.stop"].create({
            "day_id": day.id, "customer_id": stop["customer_id"], "site_name": stop["site_name"],
            "site_address": stop["site_address"], "sequence": seq, "eta": eta,
            "planned_duration_min": 30, "service_mode": "bin_to_bin",
        })
        stop_ids[seq] = st.id
    day.action_publish_route()
    day = c.whs["padcare.field.day"].browse([day.id])
    day.action_load_handover(challan_no="DC-6984", ppe_issued=True, accessories_checked=True,
                             load_ack=True, invoice_copy_attached=True, liner_qty=8, pad_qty=8,
                             accessory_qty=4, buffer_qty=2)
    day = c.tech["padcare.field.day"].browse([day.id])
    day.action_depart()

    s1 = c.tech["padcare.field.stop"].browse([stop_ids[1]])
    s1.action_start()
    card = c.tech["padcare.service.card"].create({
        "stop_id": s1.id, "service_mode": "bin_to_bin", "consumables_used": 4, "refill_done": True,
        "accessory_replaced": True, "accessory_notes": "Odour-control sachet replaced in main lobby bin.",
        "asset_inspected": True, "asset_condition": "ok", "proof_photo": True,
        "client_signature": "Sneha Patil", "spoc_name": "Sneha Patil", "readings": "4 liners, 2 pads",
        "remarks": "Service completed during the morning visit.",
    })
    card = c.tech["padcare.service.card"].browse([card.id])
    card.action_validate()
    c.field["service_card"] = card.id

    s4 = c.tech["padcare.field.stop"].browse([stop_ids[4]])
    s4.action_mark_missed("site_closed", "Annexe office closed for maintenance.", d(3))
    c.field["day"] = day.id
    c.field["stops"] = stop_ids

    # ---- WF-09: Waste bags weighed at Pashan warehouse --------------------
    bag1 = c.tech["padcare.waste.bag"].create({
        "stop_id": s1.id, "day_id": day.id, "customer_id": greenleaf["customer_id"],
        "site_name": greenleaf["site_name"], "weight_kg": 12.4, "sequence": 1,
    })
    c.whs["padcare.waste.bag"].browse([bag1.id]).action_weigh(weight_kg=12.4)
    bag2 = c.tech["padcare.waste.bag"].create({
        "stop_id": s1.id, "day_id": day.id, "customer_id": greenleaf["customer_id"],
        "site_name": greenleaf["site_name"], "weight_kg": 21.5, "sequence": 2,
        "notes": "Second bag from the plant; heavy load.",
    })
    c.whs["padcare.waste.bag"].browse([bag2.id]).action_weigh(weight_kg=21.5)
    c.field["bags"] = [bag1.id, bag2.id]

    # ---- WF-09: Trip log (returned without fuel receipt -> flagged) --------
    trip = c.tech["padcare.trip.log"].create({
        "day_id": day.id, "stop_id": stop_ids[1], "mode": "own_vehicle",
        "start_at": "%s 08:45:00" % d(0), "distance_km": 6.9, "fuel_cost": 120.0,
        "purpose": "Pashan hub to Chakan plant collection and onward route", "receipt_attached": True,
    })
    trip = c.tech["padcare.trip.log"].browse([trip.id])
    trip.action_end(end_at="%s 09:20:00" % d(0), distance_km=6.9, receipt_attached=False,
                   notes="Fuel receipt misplaced; to be submitted at EOD.")
    c.field["trip"] = trip.id


def seed_demo(cr):
    sec = security_data.install_security(Env(cr, 1, True))
    cr.commit()
    c = Ctx(cr, sec)
    _masters(c)
    _cust_novatech(c)
    _cust_kaveri(c)
    _cust_balaji(c)
    _cust_greenleaf(c)
    _cust_orbit(c)
    _cust_deccan(c)
    _order_ops(c)
    _field_ops(c)
    cr.commit()
    count = lambda t: cr.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
    return {
        "logos": count("padcare_logo"), "ifms": count("padcare_ifm"), "addresses": count("padcare_address"),
        "products": count("padcare_product"), "agreements": count("padcare_agreement"),
        "customers": count("padcare_customer"), "sale_orders": count("padcare_sale_order"),
        "onboardings": count("padcare_onboarding"), "exceptions": count("padcare_exception"),
        "renewal_orders": count("padcare_renewal_order"), "void_orders": count("padcare_void_order"),
        "short_closes": count("padcare_short_close"),
        "field_technicians": count("padcare_field_technician"), "field_vehicles": count("padcare_field_vehicle"),
        "beat_plans": count("padcare_field_beat"), "installations": count("padcare_installation"),
        "service_tickets": count("padcare_service_ticket"), "field_days": count("padcare_field_day"),
        "field_stops": count("padcare_field_stop"), "service_cards": count("padcare_service_card"),
        "waste_bags": count("padcare_waste_bag"), "trip_logs": count("padcare_trip_log"),
    }
