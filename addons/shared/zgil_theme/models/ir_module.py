# -*- coding: utf-8 -*-
import base64
import json
import logging
from odoo import api, fields, models, tools
from odoo.modules.module import get_module_icon

_logger = logging.getLogger(__name__)

_ICONS_DATA_CACHE = None
_MODULE_TO_ICON_KEY = None


def _get_icon_mappings():
    global _ICONS_DATA_CACHE, _MODULE_TO_ICON_KEY
    if _MODULE_TO_ICON_KEY is not None:
        return _MODULE_TO_ICON_KEY

    mod_map = {}
    try:
        with tools.file_open("zgil_theme/static/icons/icons.json", "rb") as f:
            data = json.load(f)
            _ICONS_DATA_CACHE = data
            for item in data.get("icons", []):
                key = item.get("key")
                for mod in item.get("modules", []):
                    mod_map[mod] = key
    except Exception as e:
        _logger.warning("Could not load ZGIL icons.json in ir_module: %s", e)

    _MODULE_TO_ICON_KEY = mod_map
    return _MODULE_TO_ICON_KEY


class IrModuleModule(models.Model):
    _inherit = "ir.module.module"

    icon = fields.Char(string="Icon URL", compute="_compute_icon")

    def _is_zgil_icons_enabled(self):
        val = self.env["ir.config_parameter"].sudo().get_param("zgil_theme.app_icons", default="True")
        return str(val).strip().lower() not in ("false", "0", "off")

    def _compute_icon(self):
        enabled = self._is_zgil_icons_enabled()
        mod_map = _get_icon_mappings() if enabled else {}

        for module in self:
            if enabled:
                icon_key = mod_map.get(module.name, "default")
                module.icon = f"/zgil_theme/static/icons/png/tile-128/{icon_key}.png"
            else:
                module.icon = get_module_icon(module.name)

    @api.depends("icon")
    def _get_icon_image(self):
        if not self._is_zgil_icons_enabled():
            return super()._get_icon_image()

        mod_map = _get_icon_mappings()
        for module in self:
            module.icon_flag = ""
            icon_key = mod_map.get(module.name, "default")
            rel_path = f"zgil_theme/static/icons/png/tile-128/{icon_key}.png"
            try:
                with tools.file_open(rel_path, "rb") as img_file:
                    module.icon_image = base64.b64encode(img_file.read())
            except Exception:
                module.icon_image = ""
