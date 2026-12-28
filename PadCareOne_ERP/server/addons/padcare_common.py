"""Shared constants and validators for PadCareOne business models (mirrors Studio store.js)."""
import calendar
import datetime
import re

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
PIN_RE = re.compile(r"^[0-9]{6}$")
PHONE_RE = re.compile(r"^[0-9]{10}$")

STATES = [
    "Maharashtra", "Karnataka", "Gujarat", "Delhi", "Telangana", "Tamil Nadu", "Uttar Pradesh",
    "West Bengal", "Rajasthan", "Haryana", "Madhya Pradesh", "Other",
]
GST_TREATMENTS = [
    "Registered – Regular", "Registered – Composition", "Unregistered", "SEZ Unit", "Export / Deemed Export",
]
ACQUISITION_TYPES = [
    "New logo", "Customer Addition", "Existing – Existing Customer", "Demo Customer",
    "Buyout – Buyout Order", "PI Only Customer",
]
CUSTOMER_TYPES = ["Enterprise", "Mid-Market", "SMB", "Government", "Healthcare", "Education", "Other"]
TAT_OPTIONS = ["24 hours", "48 hours", "72 hours", "5 working days"]
INVOICE_READINESS = ["Ready for invoicing", "Pending clarification", "Pending GST document"]
BILLING_TYPES = ["Monthly", "Quarterly", "Annual", "One-time", "Usage-based"]
SUBMISSION_TYPES = ["Soft_Copy_Portal", "Hard_Copy_Ops"]
PAYMENT_TERMS = ["Net 15", "Net 30", "Net 45", "Net 60", "Advance"]
GST_RATES = ["0", "5", "12", "18", "28"]
INSTALLATION_PLANS = ["Standard installation", "Partial installation", "Site readiness pending", "Multi-site rollout"]
ONBOARDING_MODES = ["On-site", "Remote", "Hybrid"]
BILLING_TYPES_PRODUCT = ["Rental", "Recurring", "One-time", "Service"]

sel = lambda values: [(v, v) for v in values]


def email_ok(value):
    return bool(EMAIL_RE.match((value or "").strip()))


def gstin_ok(value):
    return bool(GSTIN_RE.match((value or "").strip().upper()))


def pan_ok(value):
    return bool(PAN_RE.match((value or "").strip().upper()))


def pin_ok(value):
    return bool(PIN_RE.match((value or "").strip()))


def phone_ok(value):
    return bool(PHONE_RE.match((value or "").strip()))


def pan_from_gstin(gstin):
    g = (gstin or "").strip().upper()
    return g[2:12] if GSTIN_RE.match(g) else ""


def calc_end(start, months):
    """Studio calcEnd: add months to start, clamp day to month end, minus one day."""
    if not start or not months:
        return None
    try:
        if isinstance(start, str):
            d = datetime.date.fromisoformat(start[:10])
        elif isinstance(start, datetime.datetime):
            d = start.date()
        else:
            d = start
        m = int(months)
    except Exception:
        return None
    if m <= 0:
        return None
    total = d.year * 12 + (d.month - 1) + m
    y, mo = divmod(total, 12)
    mo += 1
    last = calendar.monthrange(y, mo)[1]
    nd = datetime.date(y, mo, min(d.day, last)) - datetime.timedelta(days=1)
    return nd.isoformat()


def to_int(value):
    if value in (None, False, ""):
        return None
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def clean_str(value):
    return "" if value is None or value is False else str(value).strip()


def next_code(env, code):
    return env["ir.sequence"].sudo().next_by_code(code)


def get_sites(customer, sale_order=None):
    """Ordered list of applicable sites: customer primary site + sub-site allocation names."""
    names = []
    if customer is not None:
        try:
            primary = (customer.site_name or "").strip()
            if primary:
                names.append(primary)
        except Exception:
            pass
    if sale_order is not None and getattr(sale_order, "subsite_enabled", False):
        for a in sale_order.allocation_ids:
            site = (a.site or "").strip()
            if site and site not in names:
                names.append(site)
    if not names:
        names.append("Primary Site")
    return names
