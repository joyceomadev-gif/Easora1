# -*- coding: utf-8 -*-
import logging
from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.home import Home
from odoo.addons.web.controllers.utils import is_user_internal

_logger = logging.getLogger(__name__)


class ZgilHome(Home):

    @http.route('/', type='http', auth="none")
    def index(self, s_action=None, db=None, **kw):
        if request.db and request.session.uid and not is_user_internal(request.session.uid):
            return request.redirect_query('/web/login_successful', query=request.params)
        return request.redirect_query('/easorar', query=request.params)

    @http.route(['/easorar', '/easorar/<path:subpath>'], type='http', auth="none", readonly=Home._web_client_readonly)
    def web_client_easorar(self, subpath=None, s_action=None, **kw):
        if subpath == 'action-point_of_sale.action_client_pos_menu':
            return request.redirect('/easorar/point-of-sale')
        return self.web_client(s_action=s_action, **kw)

    @http.route(['/odoo', '/odoo/<path:subpath>'], type='http', auth="none")
    def redirect_odoo_to_easorar(self, subpath=None, **kw):
        if subpath == 'action-point_of_sale.action_client_pos_menu':
            return request.redirect('/easorar/point-of-sale')
        target = f'/easorar/{subpath}' if subpath else '/easorar'
        params = {k: v for k, v in request.params.items() if k != 'subpath'}
        return request.redirect_query(target, query=params, code=301)

    def _login_redirect(self, uid, redirect=None):
        url = super()._login_redirect(uid, redirect=redirect)
        if url == '/odoo' or not url:
            return '/easorar'
        if url.startswith('/odoo'):
            return url.replace('/odoo', '/easorar', 1)
        return url
