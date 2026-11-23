# -*- coding: utf-8 -*-
import base64
import json
import logging
from odoo import api, fields, models, tools

_logger = logging.getLogger(__name__)

_ICONS_CONFIG_CACHE = None
_XMLID_TO_KEY = None
_MODULE_TO_KEY = None
_KEY_TO_B64_CACHE = {}


def _load_icons_config():
    global _ICONS_CONFIG_CACHE, _XMLID_TO_KEY, _MODULE_TO_KEY
    if _ICONS_CONFIG_CACHE is not None:
        return _XMLID_TO_KEY, _MODULE_TO_KEY

    xmlid_map = {}
    mod_map = {}
    try:
        with tools.file_open("zgil_theme/static/icons/icons.json", "rb") as f:
            data = json.load(f)
            _ICONS_CONFIG_CACHE = data

            # Menu xmlids
            for key, xmlids in data.get("menu_xmlids", {}).items():
                for xid in xmlids:
                    xmlid_map[xid] = key

            # Modules
            for item in data.get("icons", []):
                key = item.get("key")
                for mod in item.get("modules", []):
                    mod_map[mod] = key

    except Exception as e:
        _logger.warning("Could not load ZGIL icons.json in ir_ui_menu: %s", e)

    _XMLID_TO_KEY = xmlid_map
    _MODULE_TO_KEY = mod_map
    return _XMLID_TO_KEY, _MODULE_TO_KEY


def _get_tile_b64(key):
    if key in _KEY_TO_B64_CACHE:
        return _KEY_TO_B64_CACHE[key]

    path = f"zgil_theme/static/icons/png/tile-128/{key}.png"
    fallback_path = "zgil_theme/static/icons/png/tile-128/default.png"
    try:
        with tools.file_open(path, "rb") as f:
            data = base64.b64encode(f.read()).decode("ascii")
            _KEY_TO_B64_CACHE[key] = data
            return data
    except Exception:
        pass

    try:
        with tools.file_open(fallback_path, "rb") as f:
            data = base64.b64encode(f.read()).decode("ascii")
            _KEY_TO_B64_CACHE[key] = data
            return data
    except Exception:
        return ""


def _resolve_icon_key(xmlid, web_icon):
    xmlid_map, mod_map = _load_icons_config()

    # 1. Exact xmlid match
    if xmlid and xmlid in xmlid_map:
        return xmlid_map[xmlid]

    # 2. Module from xmlid
    if xmlid and "." in xmlid:
        mod = xmlid.split(".")[0]
        if mod in mod_map:
            return mod_map[mod]

    # 3. Module from web_icon ("module,path")
    if web_icon and "," in web_icon:
        mod = web_icon.split(",")[0].strip()
        if mod in mod_map:
            return mod_map[mod]

    return "default"


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _is_zgil_icons_enabled(self):
        val = self.env["ir.config_parameter"].sudo().get_param("zgil_theme.app_icons", default="True")
        return str(val).strip().lower() not in ("false", "0", "off")

    def load_web_menus(self, debug):
        web_menus = super().load_web_menus(debug)
        if not self._is_zgil_icons_enabled():
            return web_menus

        root_children = web_menus.get("root", {}).get("children", [])
        for menu_id, menu in list(web_menus.items()):
            if menu_id == "root":
                continue
            # Root app menu check
            if menu.get("id") == menu.get("appID") or menu.get("id") in root_children:
                xmlid = menu.get("xmlid", "")
                web_icon = menu.get("webIcon", "")
                key = _resolve_icon_key(xmlid, web_icon)
                b64 = _get_tile_b64(key)
                if b64:
                    menu["webIconData"] = f"data:image/png;base64,{b64}"
                    menu["webIconDataMimetype"] = "image/png"

        return web_menus

    @api.model
    def load_menus(self, debug):
        menus = super().load_menus(debug)
        if not self._is_zgil_icons_enabled():
            return menus

        root_children = menus.get("root", {}).get("children", [])
        for menu_id, menu in list(menus.items()):
            if menu_id == "root":
                continue
            if menu.get("id") == menu.get("app_id") or menu.get("id") in root_children:
                xmlid = menu.get("xmlid", "")
                web_icon = menu.get("web_icon", "")
                key = _resolve_icon_key(xmlid, web_icon)
                b64 = _get_tile_b64(key)
                if b64:
                    menu["web_icon_data"] = b64
                    menu["web_icon_data_mimetype"] = "image/png"

        return menus
