# -*- coding: utf-8 -*-
import os
import werkzeug.exceptions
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
                    # Keep clean JSON errors for RPC/API requests
                    if getattr(request, "dispatcher", None) and request.dispatcher.routing_type != "http":
                        raise exceptions.AccessDenied(
                            _("Instance Lockout: This instance is currently %s. Access revoked. Please reactivate your subscription via the customer portal.") % config.status
                        )
                    portal_url = os.environ.get("SAAS_PORTAL_URL") or "https://easorar.com"
                    response = request.render(
                        "saas_client.instance_lockout_page",
                        {
                            "status": config.status,
                            "portal_url": portal_url,
                        },
                        status=403,
                    )
                    werkzeug.exceptions.abort(response)
            except (exceptions.AccessDenied, werkzeug.exceptions.HTTPException):
                raise
            except Exception:
                pass
        return res
