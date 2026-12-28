from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DairyWorker(models.Model):
    _name = "dairy.worker"
    _description = "Dairy Worker"
    _order = "name"

    name = fields.Char(string="Worker Name", required=True)
    phone = fields.Char(string="Phone")
    role_title = fields.Char(string="Job Role")
    pay_structure = fields.Selection(
        [("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly")],
        string="Pay Structure",
        required=True,
        default="weekly",
    )
    rate_amount = fields.Float(string="Rate / Salary", digits=(14, 2), default=0.0)
    active = fields.Boolean(default=True)
    notes = fields.Text(string="Notes")
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company, index=True
    )


class DairyWorkerPayment(models.Model):
    _name = "dairy.worker.payment"
    _description = "Dairy Worker Payment"
    _inherit = ["mail.thread"]
    _order = "payment_date desc, id desc"

    name = fields.Char(string="Voucher No.", required=True, copy=False, readonly=True, default="New")
    worker_id = fields.Many2one("dairy.worker", string="Worker", required=True, index=True)
    week_id = fields.Many2one("dairy.accounting.week", string="Accounting Week", index=True)
    treasury_id = fields.Many2one("dairy.treasury.account", string="Treasury Account", required=True, index=True)
    payment_date = fields.Date(string="Payment Date", required=True, default=fields.Date.context_today, index=True)
    payment_type = fields.Selection(
        [("wage", "Wage / Salary"), ("advance", "Worker Advance"), ("bonus", "Bonus")],
        string="Payment Type",
        required=True,
        default="wage",
    )
    days_worked = fields.Float(string="Days Worked", digits=(5, 2), default=0.0)
    amount = fields.Float(
        string="Amount",
        compute="_compute_suggested_amount",
        store=True,
        precompute=True,
        readonly=False,
        required=True,
        digits=(14, 2),
    )
    state = fields.Selection(
        [("draft", "Draft"), ("posted", "Posted"), ("cancelled", "Cancelled")],
        string="Status",
        default="draft",
        required=True,
        index=True,
        tracking=True,
    )
    notes = fields.Text(string="Notes")
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company, index=True
    )

    @api.depends("worker_id", "days_worked", "payment_type")
    def _compute_suggested_amount(self):
        for rec in self:
            if not rec.worker_id or rec.payment_type != "wage":
                if not rec.amount:
                    rec.amount = 0.0
                continue
            if rec.worker_id.pay_structure == "daily" and rec.days_worked > 0:
                rec.amount = rec.days_worked * rec.worker_id.rate_amount
            elif not rec.amount:
                rec.amount = rec.worker_id.rate_amount

    @api.constrains("amount")
    def _check_amount(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_("Payment amount must be greater than zero."))

    @api.model_create_multi
    def create(self, vals_list):
        Week = self.env["dairy.accounting.week"]
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].sudo().next_by_code("dairy.worker.payment") or "New"
            pdate = vals.get("payment_date") or fields.Date.context_today(self)
            cid = vals.get("company_id") or self.env.company.id
            self.env["res.company"].check_dairy_period_open(pdate, self.env["res.company"].browse(cid))
            if not vals.get("week_id"):
                w = Week.sudo().find_week_for_date(pdate, cid)
                if w:
                    vals["week_id"] = w.id
            amt = vals.get("amount") or 0.0
            if not amt and vals.get("worker_id"):
                w_rec = self.env["dairy.worker"].browse(vals["worker_id"])
                if w_rec.pay_structure == "daily" and vals.get("days_worked"):
                    amt = vals["days_worked"] * w_rec.rate_amount
                else:
                    amt = w_rec.rate_amount
                vals["amount"] = amt
        return super().create(vals_list)

    def write(self, vals):
        protected = {"amount", "treasury_id", "worker_id", "payment_date"}
        if protected.intersection(vals.keys()):
            for rec in self:
                if rec.state == "posted":
                    raise UserError(_("Cannot modify financial fields of a posted worker payment. Cancel it first."))
        return super().write(vals)

    def action_post(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft worker payments can be posted."))
            self.env["res.company"].check_dairy_period_open(rec.payment_date, rec.company_id)
            rec.treasury_id.check_sufficient_funds(rec.amount)
            rec.write({"state": "posted"})
            rec.treasury_id.invalidate_recordset(["current_balance"])

    def action_cancel(self):
        if not self.env.user.has_group("dairy_core.group_dairy_manager"):
            raise UserError(_("Only a Dairy Manager can cancel a posted worker payment."))
        for rec in self:
            rec.write({"state": "cancelled"})
            rec.treasury_id.invalidate_recordset(["current_balance"])
