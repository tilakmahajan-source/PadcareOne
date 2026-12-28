"""PadCareOne ERP — addons.

Import order matters: base models (users, groups, ACL, rules, sequences, attachments)
-> mail (chatter / tracking) -> business models -> view data -> security install -> demo seed.
"""
from . import base
from . import mail
from . import padcare_models
from . import padcare_data
from . import security_data
from . import demo
