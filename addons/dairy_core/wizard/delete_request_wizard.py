from odoo import _, fields, models
from odoo.exceptions import UserError


class DairyDeleteRequestWizard(models.TransientModel):
    _name = "dairy.delete.request.wizard"
    _description = "Request Record Deletion Approval"

    res_model = fields.Char(string="Document Type", readonly=True, required=True)
    res_id = fields.Integer(string="Document ID", readonly=True, required=True)
    target_name = fields.Char(string="Document", readonly=True)
    reason = fields.Text(string="Reason for Deletion", required=True)

    def action_submit_request(self):
        self.ensure_one()
        if not (self.reason and self.reason.strip()):
            raise UserError(_("Please enter a clear reason for deletion."))
        target = self.env[self.res_model].browse(self.res_id).exists()
        if not target:
            raise UserError(_("Target document no longer exists."))

        existing = self.env["dairy.approval.request"].sudo().search([
            ("request_type", "=", "delete_record"),
            ("res_model", "=", self.res_model),
            ("res_id", "=", self.res_id),
            ("state", "=", "pending"),
        ], limit=1)
        if existing:
            raise UserError(_("A pending deletion request (%s) already exists for this document!") % existing.name)

        req = self.env["dairy.approval.request"].create({
            "name": _("Delete: %s") % (self.target_name or target.display_name),
            "request_type": "delete_record",
            "res_model": self.res_model,
            "res_id": self.res_id,
            "reason": self.reason.strip(),
            "company_id": getattr(target, "company_id", self.env.company).id,
        })
        if hasattr(target, "message_post"):
            target.sudo().message_post(
                body=_("Deletion approval request submitted by %s. Reason: %s") % (self.env.user.name, self.reason.strip())
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Request Sent"),
                "message": _("Deletion request '%s' has been sent to the Manager for approval.") % req.name,
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
