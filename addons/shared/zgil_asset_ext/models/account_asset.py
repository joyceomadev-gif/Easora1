# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountAssetAsset(models.Model):
    _inherit = "account.asset.asset"

    zgil_location = fields.Char(string="Physical Location", tracking=True)
    zgil_department = fields.Char(string="Department / Custodian", tracking=True)
    zgil_transfer_ids = fields.One2many("zgil.asset.transfer", "asset_id", string="Transfer History (FA-10)")

    def action_transfer(self, to_location, to_department="", notes=""):
        Transfer = self.env["zgil.asset.transfer"]
        for asset in self:
            Transfer.create({
                "asset_id": asset.id,
                "from_location": asset.zgil_location or "",
                "to_location": to_location,
                "from_department": asset.zgil_department or "",
                "to_department": to_department or asset.zgil_department or "",
                "notes": notes,
            })
            vals = {"zgil_location": to_location}
            if to_department:
                vals["zgil_department"] = to_department
            asset.write(vals)
        return True


class ZgilAssetTransfer(models.Model):
    _name = "zgil.asset.transfer"
    _description = "Fixed Asset Location & Department Transfer Log (FA-10)"
    _order = "transfer_date desc, id desc"

    asset_id = fields.Many2one("account.asset.asset", string="Asset", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="asset_id.company_id", string="Company", store=True)
    transfer_date = fields.Datetime(string="Transfer Date", default=fields.Datetime.now, required=True)
    from_location = fields.Char(string="From Location")
    to_location = fields.Char(string="To Location", required=True)
    from_department = fields.Char(string="From Department")
    to_department = fields.Char(string="To Department")
    user_id = fields.Many2one("res.users", string="Transferred By", default=lambda self: self.env.user)
    notes = fields.Text(string="Notes")


class ZgilAssetVerification(models.Model):
    _name = "zgil.asset.verification"
    _description = "Physical Asset Verification Tick-List (FA-13)"
    _order = "verification_date desc, id desc"

    name = fields.Char(string="Reference", required=True, default="Asset Count")
    verification_date = fields.Date(string="Verification Date", default=fields.Date.context_today, required=True)
    company_id = fields.Many2one("res.company", string="Company", default=lambda self: self.env.company, required=True)
    state = fields.Selection(
        [("draft", "In Progress"), ("done", "Completed")],
        string="Status",
        default="draft",
    )
    line_ids = fields.One2many("zgil.asset.verification.line", "verification_id", string="Asset Lines")

    def action_populate_assets(self):
        for rec in self:
            assets = self.env["account.asset.asset"].search([
                ("company_id", "=", rec.company_id.id),
                ("state", "=", "open"),
            ])
            existing_ids = set(rec.line_ids.mapped("asset_id").ids)
            new_lines = [
                (0, 0, {
                    "asset_id": a.id,
                    "expected_location": a.zgil_location or "",
                })
                for a in assets if a.id not in existing_ids
            ]
            if new_lines:
                rec.write({"line_ids": new_lines})
        return True

    def action_complete(self):
        self.write({"state": "done"})
        return True


class ZgilAssetVerificationLine(models.Model):
    _name = "zgil.asset.verification.line"
    _description = "Physical Asset Verification Line (FA-13)"

    verification_id = fields.Many2one("zgil.asset.verification", required=True, ondelete="cascade")
    asset_id = fields.Many2one("account.asset.asset", string="Asset", required=True)
    expected_location = fields.Char(string="Expected Location")
    verified = fields.Boolean(string="Physically Verified", default=False)
    condition = fields.Selection(
        [("good", "Good"), ("fair", "Fair"), ("damaged", "Damaged"), ("missing", "Missing")],
        string="Condition",
        default="good",
    )
    notes = fields.Char(string="Notes")
