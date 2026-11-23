# -*- coding: utf-8 -*-
from markupsafe import Markup
from odoo import models, _


class MailBot(models.AbstractModel):
    _inherit = 'mail.bot'

    def _get_answer(self, channel, body, values, command=False):
        answer = super()._get_answer(channel, body, values, command=command)
        if answer:
            if isinstance(answer, (str, Markup)):
                return Markup(
                    str(answer)
                    .replace("@OdooBot", "@EasorarBot")
                    .replace("OdooBot", "EasorarBot")
                    .replace("Odoo's", "Easorar's")
                )
            elif isinstance(answer, list):
                return [
                    Markup(
                        str(a)
                        .replace("@OdooBot", "@EasorarBot")
                        .replace("OdooBot", "EasorarBot")
                        .replace("Odoo's", "Easorar's")
                    )
                    for a in answer
                ]
        return answer


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _init_odoobot(self):
        super()._init_odoobot()
        # Ensure latest message and channel use Easorar branding
        try:
            odoobot_id = self.env['ir.model.data']._xmlid_to_res_id("base.partner_root")
            if odoobot_id:
                channel = self.env['discuss.channel']._get_or_create_chat([odoobot_id, self.partner_id.id])
                if channel and channel.name and "OdooBot" in channel.name:
                    channel.sudo().write({"name": channel.name.replace("OdooBot", "EasorarBot")})
                messages = channel.message_ids.filtered(lambda m: m.author_id.id == odoobot_id)
                for msg in messages:
                    if "Odoo's" in msg.body or "OdooBot" in msg.body:
                        msg.sudo().write({
                            "body": str(msg.body)
                            .replace("Odoo's", "Easorar's")
                            .replace("OdooBot", "EasorarBot")
                        })
        except Exception:
            pass
