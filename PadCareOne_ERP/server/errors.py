"""Odoo-style exception hierarchy for PadCareOne ERP."""


class OdooError(Exception):
    http_status = 500
    rpc_name = "odoo.exceptions.UserError"

    def __init__(self, message="", *args):
        super().__init__(message, *args)
        self.message = str(message)
        self.args_list = [str(message)] + [str(a) for a in args]


class UserError(OdooError):
    http_status = 422
    rpc_name = "odoo.exceptions.UserError"


class ValidationError(OdooError):
    http_status = 422
    rpc_name = "odoo.exceptions.ValidationError"


class AccessError(OdooError):
    http_status = 403
    rpc_name = "odoo.exceptions.AccessError"


class MissingError(OdooError):
    http_status = 404
    rpc_name = "odoo.exceptions.MissingError"


class Unauthorized(OdooError):
    http_status = 401
    rpc_name = "werkzeug.exceptions.Unauthorized"


class SessionExpired(OdooError):
    http_status = 401
    rpc_name = "odoo.http.SessionExpiredException"


class NotFoundError(OdooError):
    http_status = 404
    rpc_name = "werkzeug.exceptions.NotFound"
