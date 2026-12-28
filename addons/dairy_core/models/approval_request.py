from odoo import _, api, fields, models
from odoo.exceptions import UserError


class DairyApprovalRequest(models.Model):
    _name = "dairy.approval.request"
    _description = "Dairy Maker-Checker Approval Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(string="Reference", required=True, default="New Request", readonly=True)
    request_type = fields.Selection(
        [
            ("price_change", "Price Change"),
            ("delete_record", "Delete Record"),
            ("advance_over_limit", "Advance Over Limit"),
            ("other", "Other"),
        ],
        string="Request Type",
        required=True,
        default="delete_record",
        index=True,
        tracking=True,
    )
    res_model = fields.Char(string="Target Model", readonly=True, index=True)
    res_id = fields.Integer(string="Target Record ID", readonly=True, index=True)
    auto_execute_delete = fields.Boolean(
        string="Execute Deletion Automatically on Approval",
        default=True,
        help="When enabled, approving a Delete Record request immediately deletes the target document.",
    )
    reason = fields.Text(string="Reason", required=True)
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        string="Status",
        default="pending",
        required=True,
        index=True,
        tracking=True,
    )
    requested_by_id = fields.Many2one("res.users", string="Requested By", default=lambda self: self.env.user, readonly=True)
    decided_by_id = fields.Many2one("res.users", string="Decided By", readonly=True)
    decided_at = fields.Datetime(string="Decided At", readonly=True)
    decision_note = fields.Text(string="Decision Note")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )

    @api.model
    def open_delete_request_wizard(self, record):
        record.ensure_one()
        return {
            "name": _("Request Deletion Approval"),
            "type": "ir.actions.act_window",
            "res_model": "dairy.delete.request.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_res_model": record._name,
                "default_res_id": record.id,
                "default_target_name": record.display_name,
            },
        }

    @api.model
    def check_delete_approved(self, records):
        if self.env.su or self.env.user.has_group("dairy_core.group_dairy_manager"):
            return True
        for rec in records:
            approved = self.sudo().search_count([
                ("request_type", "=", "delete_record"),
                ("res_model", "=", rec._name),
                ("res_id", "=", rec.id),
                ("state", "=", "approved"),
            ])
            if not approved:
                raise UserError(
                    _("Deleting confirmed record '%s' is not allowed directly. Use the 'Request Deletion' button to get Manager approval.")
                    % (rec.display_name,)
                )
        return True

    def action_approve(self):
        if not self.env.user.has_group("dairy_core.group_dairy_manager"):
            raise UserError(_("Only Dairy Managers can approve requests."))
        for rec in self:
            if rec.state != "pending":
                raise UserError(_("Only pending requests can be approved."))
            rec.write({
                "state": "approved",
                "decided_by_id": self.env.user.id,
                "decided_at": fields.Datetime.now(),
            })
            if rec.request_type == "delete_record" and rec.auto_execute_delete and rec.res_model and rec.res_id:
                if rec.res_model in self.env:
                    target = self.env[rec.res_model].sudo().browse(rec.res_id).exists()
                    if target:
                        target.unlink()

    def action_reject(self):
        if not self.env.user.has_group("dairy_core.group_dairy_manager"):
            raise UserError(_("Only Dairy Managers can reject requests."))
        for rec in self:
            if rec.state != "pending":
                raise UserError(_("Only pending requests can be rejected."))
            rec.write({
                "state": "rejected",
                "decided_by_id": self.env.user.id,
                "decided_at": fields.Datetime.now(),
            })
