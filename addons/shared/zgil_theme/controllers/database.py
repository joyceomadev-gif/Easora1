# -*- coding: utf-8 -*-
import re
import werkzeug.utils
from odoo.addons.web.controllers.database import Database
import odoo.http as http


class ZgilDatabase(Database):
    @http.route('/favicon.ico', type='http', auth='none')
    def favicon(self, **kw):
        return werkzeug.utils.redirect('/zgil_theme/static/src/img/favicon.ico', code=301)

    def _render_template(self, **d):
        content = super()._render_template(**d)
        html_str = str(content)

        # 1. Add zg-dbm scope class to body
        html_str = html_str.replace("<body>", '<body class="zg-dbm">')

        # 2. Inject custom CSS, Favicons & Inter font into <head>
        custom_head = """
    <link rel="icon" type="image/svg+xml" href="/zgil_theme/static/src/img/zgil-mark.svg" />
    <link rel="shortcut icon" type="image/x-icon" href="/zgil_theme/static/src/img/favicon.ico" />
    <link rel="stylesheet" href="/zgil_theme/static/src/css/dbm.css" />
"""
        html_str = html_str.replace("</head>", f"{custom_head}</head>")

        # 3. Replace Odoo logo with Easorar branding
        brand_html = """
<div class="text-center">
    <div class="zg-dbm-brand">
        <img src="/zgil_theme/static/src/img/zgil-mark.svg" alt="Easorar" />
        <span>Easorar</span>
    </div>
</div>"""
        html_str = re.sub(r'<img[^>]*logo2\.png[^>]*/>', brand_html, html_str)

        # 4. Replace page title, footer attribution & favicon references
        html_str = html_str.replace("<title>Odoo</title>", "<title>Easorar Database Manager</title>")
        html_str = html_str.replace('/web/static/img/favicon.ico', '/zgil_theme/static/src/img/zgil-mark.svg')
        html_str = html_str.replace('/odoo?db=', '/easorar?db=')
        html_str = html_str.replace('href="/odoo"', 'href="/easorar"')
        html_str = re.sub(r'href="https?://(?:www\.)?odoo\.com[^"]*"', 'href="https://jetsoft.com"', html_str, flags=re.IGNORECASE)
        html_str = html_str.replace("Powered by Odoo", "Powered by Jetsoft")
        html_str = html_str.replace("Odoo Database", "Easorar Database")
        html_str = re.sub(r">\s*Odoo\s*<", ">Easorar<", html_str)

        return html_str
