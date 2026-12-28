from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DairyAccountingWeek(models.Model):
    _name = "dairy.accounting.week"
    _description = "Dairy Accounting Week"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "start_date desc, id desc"

    name = fields.Char(string="Week Title", required=True, tracking=True)
    start_date = fields.Date(string="Start Date", required=True, index=True, tracking=True)
    end_date = fields.Date(string="End Date", required=True, index=True, tracking=True)
    state = fields.Selection(
        [
            ("open", "Open"),
            ("pending", "Pending Approval"),
            ("closed", "Closed"),
        ],
        string="Status",
        default="open",
        required=True,
        index=True,
        tracking=True,
    )
    opening_buffalo_kg = fields.Float(string="Opening Buffalo Balance (kg)", digits=(12, 3), default=0.0)
    opening_cow_kg = fields.Float(string="Opening Cow Balance (kg)", digits=(12, 3), default=0.0)
    submitted_by_id = fields.Many2one("res.users", string="Submitted By", readonly=True)
    submitted_at = fields.Datetime(string="Submitted At", readonly=True)
    approved_by_id = fields.Many2one("res.users", string="Approved By", readonly=True)
    closed_at = fields.Datetime(string="Closed At", readonly=True)
    reopen_reason = fields.Text(string="Reopen Reason", tracking=True)
    notes = fields.Text(string="Notes")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )

    @api.constrains("start_date", "end_date", "company_id")
    def _check_dates(self):
        for rec in self:
            if rec.start_date and rec.end_date:
                if rec.end_date < rec.start_date:
                    raise ValidationError(_("End Date must be on or after Start Date."))
                overlap = self.search_count([
                    ("id", "!=", rec.id),
                    ("company_id", "=", rec.company_id.id),
                    ("start_date", "<=", rec.end_date),
                    ("end_date", ">=", rec.start_date),
                ])
                if overlap:
                    raise ValidationError(
                        _("Accounting week dates (%s to %s) overlap with an existing week!")
                        % (rec.start_date, rec.end_date)
                    )

    @api.model
    def find_week_for_date(self, target_date, company_id=None):
        if not target_date:
            return self.browse()
        company_id = company_id or self.env.company.id
        return self.search([
            ("company_id", "=", company_id),
            ("state", "in", ["open", "pending"]),
            ("start_date", "<=", target_date),
            ("end_date", ">=", target_date),
        ], limit=1)

    def action_submit(self):
        for rec in self:
            if rec.state != "open":
                raise UserError(_("Only open weeks can be submitted for approval."))
            rec.write({
                "state": "pending",
                "submitted_by_id": self.env.user.id,
                "submitted_at": fields.Datetime.now(),
            })

    def action_approve_close(self):
        if not self.env.user.has_group("dairy_core.group_dairy_manager"):
            raise UserError(_("Only Dairy Managers can approve and close an accounting week."))
        for rec in self:
            if rec.state not in ("open", "pending"):
                raise UserError(_("Week is already closed."))
            rec.write({
                "state": "closed",
                "approved_by_id": self.env.user.id,
                "closed_at": fields.Datetime.now(),
            })

    def action_reopen(self):
        if not self.env.user.has_group("dairy_core.group_dairy_manager"):
            raise UserError(_("Only Dairy Managers can reopen a closed week."))
        for rec in self:
            if rec.state != "closed":
                raise UserError(_("Only closed weeks can be reopened."))
            if not (rec.reopen_reason and rec.reopen_reason.strip()):
                raise UserError(_("A Reopen Reason is required before reopening a closed accounting week."))
            rec.write({"state": "open"})
