from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError


class CustomerStatementWizard(models.TransientModel):
    _name = 'customer.statement.wizard'
    _description = 'Customer Statement Options'

    partner_ids = fields.Many2many('res.partner', string='Customers', required=True)
    date_from = fields.Date(string='From', help="Leave empty for the 12 months before the statement date.")
    date_to = fields.Date(string='Statement Date', default=fields.Date.context_today)

    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'partner_ids' in fields_list and not res.get('partner_ids') and self.env.context.get('active_model') == 'res.partner':
            res['partner_ids'] = [(6, 0, self.env.context.get('active_ids', []))]
        return res

    def _dates(self):
        return {'date_from': fields.Date.to_string(self.date_from) if self.date_from else False,
                'date_to': fields.Date.to_string(self.date_to) if self.date_to else False}

    def action_print(self):
        self.ensure_one()
        return self.env.ref('customer_statement.action_report_customer_statement').report_action(
            self.partner_ids, data=self._dates())

    def action_send(self):
        """Queue one email per customer with the statement PDF attached (managers: several at once)."""
        self.ensure_one()
        if len(self.partner_ids) > 1 and not self.env.user.has_group('customer_statement.group_cs_manager'):
            raise AccessError(_("Only Statement Managers can email several statements at once."))
        template = self.env.ref('customer_statement.mail_template_customer_statement')
        dates = self._dates()
        template = template.with_context(cs_date_from=dates['date_from'], cs_date_to=dates['date_to'])
        sent, skipped = 0, []
        for partner in self.partner_ids:
            if not partner.email:
                skipped.append(partner.display_name)
                continue
            template.send_mail(partner.id)
            partner.sudo().message_post(
                body=_("Customer statement sent by email."),
                author_id=self.env.user.partner_id.id, subtype_xmlid='mail.mt_note')
            sent += 1
        if not sent:
            raise UserError(_("None of the selected customers has an email address."))
        message = _("%s statement(s) queued for sending.", sent)
        if skipped:
            message += " " + _("No email address: %s.", ", ".join(skipped))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': _("Statements"), 'type': 'success', 'sticky': bool(skipped), 'message': message,
                       'next': {'type': 'ir.actions.act_window_close'}},
        }
