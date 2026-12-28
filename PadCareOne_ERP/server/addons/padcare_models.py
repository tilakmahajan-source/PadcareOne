"""PadCareOne business models (Odoo-style addon).

Importing this module registers every business model in the ORM registry:
masters -> customers -> sales -> onboarding.
"""
from .padcare_masters import (  # noqa: F401
    PadcareAgreement, PadcareAddress, PadcareIfm, PadcareLogo, PadcareProduct,
)
from .padcare_customers import PadcareCustomer  # noqa: F401
from .padcare_sales import PadcareSaleOrder, PadcareSaleOrderLine, PadcareSoAllocation  # noqa: F401
from .padcare_onboarding import PadcareException, PadcareOnboarding  # noqa: F401
from .padcare_order_ops import PadcareRenewalOrder, PadcareShortClose, PadcareVoidOrder  # noqa: F401
from .padcare_field_ops import (  # noqa: F401
    PadcareFieldVehicle, PadcareFieldTechnician, PadcareFieldBeat, PadcareFieldBeatLine,
    PadcareInstallation, PadcareServiceTicket, PadcareFieldDay, PadcareFieldStop,
    PadcareServiceCard, PadcareWasteBag, PadcareTripLog,
)
