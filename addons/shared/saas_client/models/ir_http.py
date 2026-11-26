# -*- coding: utf-8 -*-
from odoo import models, exceptions, _
from odoo.http import request

class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _authenticate(cls, endpoint=""):
        res = super()._authenticate(endpoint=endpoint)
        if request and hasattr(request, "env") and request.env:
            try:
                config = request.env["saas.client.config"].sudo().get_config()
                if config and config.status in ("suspended", "expired"):
                    raise exceptions.AccessDenied(
                        _("Instance Lockout: This instance is currently %s. Access revoked. Please reactivate your subscription via the customer portal.") % config.status
                    )
            except exceptions.AccessDenied:
                raise
            except Exception:
                pass
        return res
