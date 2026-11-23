# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
import logging

_logger = logging.getLogger(__name__)

class SaasJob(models.Model):
    _name = "saas.job"
    _description = "SaaS Asynchronous Audit Job"
    _order = "create_date desc"

    tenant_id = fields.Many2one("saas.tenant", string="Tenant", required=True, ondelete="cascade")
    server_id = fields.Many2one("saas.server", string="Host Server", required=True)
    action = fields.Selection(
        [
            ("create", "Provision Tenant"),
            ("suspend", "Suspend Tenant"),
            ("resume", "Resume Tenant"),
            ("backup", "Backup Tenant"),
            ("delete", "Delete Tenant"),
        ],
        string="Action",
        required=True,
    )
    status = fields.Selection(
        [("pending", "Pending"), ("running", "Running"), ("done", "Done"), ("failed", "Failed")],
        string="Job Status",
        default="pending",
        index=True,
    )
    attempts = fields.Integer(string="Attempts", default=0)
    agent_job_id = fields.Char(string="Agent Job ID")
    last_error = fields.Text(string="Error Message")
    payload = fields.Text(string="Job Payload")

    def action_retry(self):
        """Fix H3: Manually reset a failed or stalled job for retry"""
        for job in self:
            job.write({"status": "pending", "attempts": 0, "last_error": False})

    @api.model
    def _cron_process_jobs(self):
        """Fix H5: Process asynchronous background jobs without blocking web requests"""
        import json
        jobs = self.search([
            ("status", "=", "pending"),
            ("attempts", "<", 3),
        ], limit=5)

        for job in jobs:
            job.write({"status": "running", "attempts": job.attempts + 1})
            self.env.cr.commit()

            try:
                data = json.loads(job.payload) if job.payload else {}
                if job.action == "create":
                    job.tenant_id.action_provision(admin_password=data.get("admin_password"))
                elif job.action == "suspend":
                    job.tenant_id.action_suspend()
                elif job.action == "resume":
                    job.tenant_id.action_resume()
                elif job.action == "delete":
                    job.tenant_id.action_delete()
                elif job.action == "backup":
                    res = job.server_id._send_agent_request("POST", f"/tenants/{job.tenant_id.tenant_id}/backup", timeout=60)
                    if res.status_code != 200:
                        raise RuntimeError(f"Backup failed: {res.text}")
                
                job.write({"status": "done", "last_error": False})
            except Exception as e:
                _logger.error("Job %s (%s) failed on tenant %s: %s", job.id, job.action, job.tenant_id.name, e)
                new_status = "failed" if job.attempts >= 3 else "pending"
                job.write({
                    "status": new_status,
                    "last_error": str(e),
                })
            self.env.cr.commit()
