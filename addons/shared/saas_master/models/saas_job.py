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
        """Fix H3: Manually reset a failed job for retry"""
        for job in self:
            if job.status != "failed":
                raise exceptions.UserError(_("Only failed jobs can be manually retried."))
            job.write({"status": "pending", "attempts": 0, "last_error": False})

    @api.model
    def _cron_process_jobs(self):
        """Fix H5: Process asynchronous background jobs without blocking web requests"""
        import json

        # 0. Reap stale jobs stuck in 'running' state for more than 30 minutes (Fix Point 17)
        stale_threshold = fields.Datetime.subtract(fields.Datetime.now(), minutes=30)
        stale_jobs = self.search([
            ("status", "=", "running"),
            ("write_date", "<", stale_threshold),
        ])
        for stale_job in stale_jobs:
            _logger.warning("Reaping stale job %s (%s) stuck in running state since %s", stale_job.id, stale_job.action, stale_job.write_date)
            stale_job.write({
                "status": "failed",
                "last_error": _("Job execution timed out after 30 minutes without heartbeat."),
            })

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
                
                # Sanitize sensitive credentials from payload upon completion (Fix Point 6)
                clean_payload = data
                if "admin_password" in clean_payload:
                    clean_payload["admin_password"] = "[REDACTED]"
                job.write({
                    "status": "done",
                    "last_error": False,
                    "payload": json.dumps(clean_payload) if clean_payload else False,
                })
            except Exception as e:
                _logger.error("Job %s (%s) failed on tenant %s: %s", job.id, job.action, job.tenant_id.name, e)
                new_status = "failed" if job.attempts >= 3 else "pending"
                clean_payload = data if "data" in locals() else {}
                if new_status == "failed" and "admin_password" in clean_payload:
                    clean_payload["admin_password"] = "[REDACTED]"
                job.write({
                    "status": new_status,
                    "last_error": str(e),
                    "payload": json.dumps(clean_payload) if clean_payload else False,
                })
            self.env.cr.commit()
