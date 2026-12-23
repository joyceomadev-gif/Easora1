# -*- coding: utf-8 -*-
from urllib.parse import unquote, urlencode

from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.webmanifest import WebManifest


class ZgilWebManifest(WebManifest):

    def _get_webmanifest(self):
        manifest = super()._get_webmanifest()
        name = manifest.get("name") or "Easorar"
        short_name = manifest.get("short_name") or name
        manifest.update({
            "name": name.replace("Odoo", "Easorar"),
            "short_name": short_name.replace("Odoo", "Easorar"),
            "scope": "/easorar",
            "start_url": "/easorar",
            "background_color": "#FFFFFF",
            "theme_color": "#0F6B63",
            "icons": [
                {
                    "src": f"/zgil_theme/static/src/img/zgil-{size}.png",
                    "sizes": f"{size}x{size}",
                    "type": "image/png",
                }
                for size in ("192", "512")
            ],
        })
        if manifest.get("shortcuts"):
            for shortcut in manifest["shortcuts"]:
                url = shortcut.get("url") or ""
                if url.startswith("/odoo"):
                    shortcut["url"] = url.replace("/odoo", "/easorar", 1)
        return manifest

    def _icon_path(self):
        return "zgil_theme/static/src/img/zgil-192.png"

    @http.route("/web/service-worker.js", type="http", auth="public", methods=["GET"], readonly=True)
    def service_worker(self):
        return request.make_response(
            self._get_service_worker_content(),
            [
                ("Content-Type", "text/javascript"),
                ("Service-Worker-Allowed", "/easorar"),
            ],
        )

    @http.route("/scoped_app", type="http", auth="public", methods=["GET"])
    def scoped_app(self, app_id, path="", app_name=""):
        app_name = unquote(app_name) if app_name else self._get_scoped_app_name(app_id)
        path = f"/{unquote(path)}"
        scoped_app_values = {
            "app_id": app_id,
            "apple_touch_icon": "/zgil_theme/static/src/img/zgil-192.png",
            "app_name": app_name,
            "path": path,
            "safe_manifest_url": "/web/manifest.scoped_app_manifest?"
            + urlencode({
                "app_id": app_id,
                "path": path,
                "app_name": app_name,
            }),
        }
        return request.render("web.webclient_scoped_app", scoped_app_values)

    @http.route("/web/manifest.scoped_app_manifest", type="http", auth="public", methods=["GET"])
    def scoped_app_manifest(self, app_id, path, app_name=""):
        path = unquote(path)
        app_name = unquote(app_name) if app_name else self._get_scoped_app_name(app_id)
        webmanifest = {
            "icons": self._get_scoped_app_icons(app_id),
            "name": app_name.replace("Odoo", "Easorar") if app_name else "Easorar",
            "scope": path,
            "start_url": path,
            "display": "standalone",
            "background_color": "#FFFFFF",
            "theme_color": "#0F6B63",
            "prefer_related_applications": False,
            "shortcuts": self._get_scoped_app_shortcuts(app_id),
        }
        return request.make_json_response(
            webmanifest,
            {"Content-Type": "application/manifest+json"},
        )
