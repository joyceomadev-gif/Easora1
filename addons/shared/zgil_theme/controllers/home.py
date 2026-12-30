# -*- coding: utf-8 -*-
import logging
from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.home import Home
from odoo.addons.web.controllers.utils import is_user_internal

_logger = logging.getLogger(__name__)


class ZgilHome(Home):

    @http.route(['/easorar', '/easorar/<path:subpath>'], type='http', auth="none", readonly=Home._web_client_readonly)
    def web_client_easorar(self, subpath=None, s_action=None, **kw):
        if subpath == 'action-point_of_sale.action_client_pos_menu':
            return request.redirect('/easorar/point-of-sale')
        return self.web_client(s_action=s_action, **kw)
