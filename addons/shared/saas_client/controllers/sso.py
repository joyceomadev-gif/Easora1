# -*- coding: utf-8 -*-
import os
import hmac
import hashlib
import time
from odoo import http
from odoo.http import request

# In-memory single-use nonce cache to prevent SSO token replay
SEEN_SSO_NONCES: dict[str, float] = {}

def clean_expired_sso_nonces():
    now = time.time()
    expired = [k for k, exp in SEEN_SSO_NONCES.items() if exp < now]
    for k in expired:
        SEEN_SSO_NONCES.pop(k, None)

class SaasClientSSOController(http.Controller):

    @http.route("/saas/auth/sso", type="http", auth="public", csrf=False)
    def saas_sso_login(self, token=None, login=None, ts=None, nonce=None, tenant_id=None, **kwargs):
        """Fix C1: Secure, single-use, tenant-bound SSO authentication handoff"""
        if not token or not login or not ts or not nonce or not tenant_id:
            return request.make_response("Bad Request: Missing required SSO credentials.", status=400)

        # 1. Check timestamp drift (within 60 seconds)
        try:
            timestamp = int(ts)
            now = time.time()
            if abs(now - timestamp) > 60:
                return request.make_response("SSO authentication token expired. Please re-launch from your portal.", status=401)
        except ValueError:
            return request.make_response("Bad Request: Invalid timestamp format.", status=400)

        # 2. Replay attack protection (single-use nonce)
        clean_expired_sso_nonces()
        if nonce in SEEN_SSO_NONCES:
            return request.make_response("Forbidden: Single-use SSO token has already been consumed.", status=403)
        SEEN_SSO_NONCES[nonce] = now + 120

        # 3. Retrieve tenant config and secret (Secret stored out-of-database in container environment)
        config = request.env["saas.client.config"].sudo().get_config()
        secret = os.environ.get("SAAS_SSO_SECRET") or config.secret_token
        if not secret or not config.tenant_id:
            return request.make_response("Tenant authentication has not been initialized on this instance.", status=500)

        # 4. Verify tenant binding
        if config.tenant_id != tenant_id:
            return request.make_response("Forbidden: Token is not valid for this tenant ID.", status=403)

        # 5. Check if instance is locked / suspended / expired
        portal_url = os.environ.get("SAAS_PORTAL_URL") or "https://easorar.com"
        if config.status in ("suspended", "expired"):
            return request.render(
                "saas_client.instance_lockout_page",
                {"status": config.status, "portal_url": portal_url},
                status=403,
            )
        if config.expiry_date:
            from odoo import fields
            today = fields.Date.context_today(config)
            if config.expiry_date < today:
                return request.render(
                    "saas_client.instance_lockout_page",
                    {"status": "expired", "portal_url": portal_url},
                    status=403,
                )

        # 6. Verify HMAC signature: canonical message = tenant_id:login:ts:nonce
        expected_msg = f"{tenant_id}:{login}:{ts}:{nonce}".encode("utf-8")
        secret_bytes = secret.encode("utf-8")
        expected_token = hmac.new(secret_bytes, expected_msg, hashlib.sha256).hexdigest()

        if not hmac.compare_digest(expected_token, token):
            return request.make_response("Forbidden: Invalid SSO authentication signature.", status=403)

        # 7. Authenticate target user session
        user = request.env["res.users"].sudo().search([("login", "=", login)], limit=1)
        if not user:
            return request.make_response(f"Target user '{login}' not found in this instance.", status=404)

        request.session.uid = user.id
        request.session.login = user.login
        request.session.session_token = user._compute_session_token(request.session.sid)

        return request.redirect("/web")
