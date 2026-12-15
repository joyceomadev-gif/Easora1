# -*- coding: utf-8 -*-
import base64
import logging
from odoo import models, api
from odoo.tools.misc import file_open

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = 'res.company'

    @api.model
    def default_get(self, fields_list):
        """Default Email Button Color to the ZGIL/Easorar primary teal (#0F6B63) without redefining mail's field."""
        res = super().default_get(fields_list)
        if 'email_secondary_color' in fields_list:
            res['email_secondary_color'] = '#0F6B63'
        return res

    @api.model
    def _apply_default_email_colors(self):
        """Migrate existing companies still on Odoo's legacy purple (#875A7B) or empty color to #0F6B63."""
        for comp in self.sudo().search([]):
            if not comp.email_secondary_color or comp.email_secondary_color.upper() == '#875A7B':
                comp.email_secondary_color = '#0F6B63'

    def _get_logo(self):
        """Use Easorar branded logo as the default company logo instead of Odoo camera placeholder."""
        try:
            with file_open('zgil_theme/static/src/img/easorar_logo.png', 'rb') as file:
                return base64.b64encode(file.read())
        except Exception:
            return super()._get_logo()

    @api.depends('partner_id.image_1920')
    def _compute_uses_default_logo(self):
        easorar_logo = self._get_logo()
        legacy_odoo_logo = None
        try:
            with file_open('base/static/img/res_company_logo.png', 'rb') as file:
                legacy_odoo_logo = base64.b64encode(file.read())
        except Exception:
            pass

        for company in self:
            company.uses_default_logo = (
                not company.logo
                or company.logo == easorar_logo
                or (legacy_odoo_logo and company.logo == legacy_odoo_logo)
            )

    @api.model
    def _load_pos_data_fields(self, config):
        fields = super()._load_pos_data_fields(config) if hasattr(super(), '_load_pos_data_fields') else []
        if 'uses_default_logo' not in fields:
            fields.append('uses_default_logo')
        return fields
