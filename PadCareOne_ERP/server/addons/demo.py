"""Demo data administration: padcare.demo model + admin reset of the seeded database."""
from ..errors import AccessError
from ..orm import BaseModel, api_model, user_has_group

BUSINESS_TABLES = [
    "padcare_trip_log", "padcare_waste_bag", "padcare_service_card", "padcare_field_stop",
    "padcare_field_day", "padcare_service_ticket", "padcare_installation",
    "padcare_field_beat_line", "padcare_field_beat",
    "padcare_short_close", "padcare_void_order", "padcare_renewal_order",
    "padcare_exception", "padcare_so_allocation", "padcare_sale_order_line", "padcare_onboarding",
    "padcare_agreement", "padcare_sale_order", "padcare_customer", "padcare_product",
    "padcare_address", "padcare_ifm", "padcare_logo",
    # technicians / vehicles are kept after dependent tables are gone
    "padcare_field_technician", "padcare_field_vehicle",
]


def reset_demo(cr):
    """Wipe business/demo rows (users, groups, security, API keys and sessions are kept) and re-seed."""
    from . import demo_seed, security_data
    for table in BUSINESS_TABLES:
        cr.execute('DELETE FROM "%s"' % table)
    for table in ("mail_message", "mail_tracking_value", "mail_followers"):
        try:
            cr.execute('DELETE FROM "%s"' % table)
        except Exception:
            pass
    cr.execute("DELETE FROM ir_attachment WHERE res_model LIKE 'padcare.%'")
    try:
        cr.execute(
            "DELETE FROM sqlite_sequence WHERE name IN (%s)" % ",".join("?" * len(BUSINESS_TABLES)),
            BUSINESS_TABLES,
        )
    except Exception:
        pass
    security_data.reset_sequences(cr)
    security_data.ensure_sequences(cr)
    cr.commit()
    return demo_seed.seed_demo(cr)


class PadcareDemo(BaseModel):
    _name = "padcare.demo"
    _description = "Demo Data"
    _auto_table = False

    @api_model
    def reset_demo(self):
        env = self.env
        if not user_has_group(env, "padcareone.group_admin"):
            raise AccessError("Only administrators can reset the demo data.")
        summary = reset_demo(env.cr)
        env.cr.commit()
        return {
            "ok": True,
            "message": "Demo data restored.",
            "summary": summary,
        }
