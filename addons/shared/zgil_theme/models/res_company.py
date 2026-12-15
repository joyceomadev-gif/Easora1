# -*- coding: utf-8 -*-
import base64
import logging
from odoo import models, api, fields
from odoo.tools.misc import file_open

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = 'res.company'

    email_secondary_color = fields.Char(default="#0F6B63")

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
