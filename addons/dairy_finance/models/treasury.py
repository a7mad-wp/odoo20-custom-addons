from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DairyTreasuryAccount(models.Model):
    _name = "dairy.treasury.account"
    _description = "Dairy Treasury Account"
    _order = "is_default desc, name"

    name = fields.Char(string="Treasury Name", required=True)
    account_type = fields.Selection(
        [
            ("cash", "Cash Safe"),
            ("mobile_wallet", "Mobile Wallet (Vodafone Cash)"),
            ("instapay", "InstaPay"),
            ("bank", "Bank Account"),
        ],
        string="Type",
        required=True,
        default="cash",
    )
    account_number = fields.Char(string="Account / Wallet Number")
    opening_balance = fields.Float(string="Opening Balance", digits=(14, 2), default=0.0)
    current_balance = fields.Float(string="Current Balance", compute="_compute_current_balance", digits=(14, 2))
    is_default = fields.Boolean(string="Default Safe", default=False)
    active = fields.Boolean(default=True)
    notes = fields.Text(string="Notes")
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company, index=True
    )

    def _compute_current_balance(self):
        if not self.ids:
            for rec in self:
                rec.current_balance = rec.opening_balance or 0.0
            return
        tx_data = self.env["dairy.financial.transaction"].sudo()._read_group(
            domain=[("treasury_id", "in", self.ids), ("state", "=", "posted")],
            groupby=["treasury_id", "direction"],
            aggregates=["amount:sum"],
        )
        tr_in = self.env["dairy.treasury.transfer"].sudo()._read_group(
            domain=[("to_treasury_id", "in", self.ids), ("state", "=", "posted")],
            groupby=["to_treasury_id"],
            aggregates=["amount:sum"],
        )
        tr_out = self.env["dairy.treasury.transfer"].sudo()._read_group(
            domain=[("from_treasury_id", "in", self.ids), ("state", "=", "posted")],
            groupby=["from_treasury_id"],
            aggregates=["amount:sum"],
        )
        wp_out = self.env["dairy.worker.payment"].sudo()._read_group(
            domain=[("treasury_id", "in", self.ids), ("state", "=", "posted")],
            groupby=["treasury_id"],
            aggregates=["amount:sum"],
        )
        bal = {rec.id: rec.opening_balance for rec in self}
        for acc, direction, amt in tx_data:
            bal[acc.id] += (amt or 0.0) if direction == "in" else -(amt or 0.0)
        for acc, amt in tr_in:
            bal[acc.id] += amt or 0.0
        for acc, amt in tr_out:
            bal[acc.id] -= amt or 0.0
        for acc, amt in wp_out:
            bal[acc.id] -= amt or 0.0
        for rec in self:
            rec.current_balance = bal.get(rec.id, rec.opening_balance)

    def check_sufficient_funds(self, required_amount):
        self.ensure_one()
        if not self.company_id.sudo().dairy_prevent_negative_treasury:
            return
        self.invalidate_recordset(["current_balance"])
        if required_amount > self.current_balance:
            raise ValidationError(
                _("Insufficient treasury balance in '%s'! Available: %.2f, Required: %.2f")
                % (self.name, self.current_balance, required_amount)
            )


class DairyTreasuryTransfer(models.Model):
    _name = "dairy.treasury.transfer"
    _description = "Treasury Transfer"
    _inherit = ["mail.thread"]
    _order = "transfer_date desc, id desc"

    name = fields.Char(string="Reference", required=True, copy=False, readonly=True, default="New")
    transfer_date = fields.Date(string="Transfer Date", required=True, default=fields.Date.context_today, index=True)
    from_treasury_id = fields.Many2one("dairy.treasury.account", string="From Treasury", required=True)
    to_treasury_id = fields.Many2one("dairy.treasury.account", string="To Treasury", required=True)
    amount = fields.Float(string="Amount", required=True, digits=(14, 2))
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

    @api.constrains("from_treasury_id", "to_treasury_id", "amount")
    def _check_transfer(self):
        for rec in self:
            if rec.from_treasury_id == rec.to_treasury_id:
                raise ValidationError(_("Source and destination treasury accounts must be different."))
            if rec.amount <= 0:
                raise ValidationError(_("Transfer amount must be greater than zero."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].sudo().next_by_code("dairy.treasury.transfer") or "New"
            tdate = vals.get("transfer_date") or fields.Date.context_today(self)
            cid = vals.get("company_id") or self.env.company.id
            self.env["res.company"].check_dairy_period_open(tdate, self.env["res.company"].browse(cid))
        return super().create(vals_list)

    def write(self, vals):
        protected = {"from_treasury_id", "to_treasury_id", "amount", "transfer_date"}
        if protected.intersection(vals.keys()):
            for rec in self:
                if rec.state == "posted":
                    raise UserError(_("Cannot modify financial fields of a posted transfer. Cancel it first."))
        return super().write(vals)

    def action_post(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft transfers can be posted."))
            self.env["res.company"].check_dairy_period_open(rec.transfer_date, rec.company_id)
            rec.from_treasury_id.check_sufficient_funds(rec.amount)
            rec.write({"state": "posted"})
            (rec.from_treasury_id | rec.to_treasury_id).invalidate_recordset(["current_balance"])

    def action_cancel(self):
        if not self.env.user.has_group("dairy_core.group_dairy_manager"):
            raise UserError(_("Only a Dairy Manager can cancel a posted transfer."))
        for rec in self:
            rec.write({"state": "cancelled"})
            (rec.from_treasury_id | rec.to_treasury_id).invalidate_recordset(["current_balance"])


class DairyExpenseCategory(models.Model):
    _name = "dairy.expense.category"
    _description = "Dairy Expense Category"

    code = fields.Char(string="Code", required=True)
    name = fields.Char(string="Category Name", required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company, index=True
    )


class DairyFinancialTransaction(models.Model):
    _name = "dairy.financial.transaction"
    _description = "Dairy Financial Voucher"
    _inherit = ["mail.thread"]
    _order = "tx_date desc, id desc"

    name = fields.Char(string="Voucher No.", required=True, copy=False, readonly=True, default="New")
    week_id = fields.Many2one("dairy.accounting.week", string="Accounting Week", index=True)
    tx_date = fields.Date(string="Date", required=True, default=fields.Date.context_today, index=True)
    tx_type = fields.Selection(
        [
            ("farm_advance", "Farm Advance"),
            ("farm_settlement", "Farm Settlement"),
            ("customer_advance", "Customer Advance"),
            ("customer_payment", "Customer Collection"),
            ("general_expense", "General Expense"),
            ("capital_deposit", "Capital Deposit"),
            ("capital_withdrawal", "Capital Withdrawal"),
        ],
        string="Transaction Type",
        required=True,
        index=True,
    )
    direction = fields.Selection([("in", "Inflow"), ("out", "Outflow")], string="Direction", compute="_compute_direction", store=True)
    partner_id = fields.Many2one("res.partner", string="Farm / Customer", index=True)
    treasury_id = fields.Many2one("dairy.treasury.account", string="Treasury Account", required=True, index=True)
    expense_category_id = fields.Many2one("dairy.expense.category", string="Expense Category")
    amount = fields.Float(string="Amount", required=True, digits=(14, 2))
    state = fields.Selection(
        [("draft", "Draft"), ("posted", "Posted"), ("cancelled", "Cancelled")],
        string="Status",
        default="draft",
        required=True,
        index=True,
        tracking=True,
    )
    description = fields.Text(string="Description")
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company, index=True
    )

    IN_TYPES = {"customer_advance", "customer_payment", "capital_deposit"}

    @api.depends("tx_type")
    def _compute_direction(self):
        for rec in self:
            rec.direction = "in" if rec.tx_type in self.IN_TYPES else "out"

    @api.constrains("amount", "tx_type", "partner_id", "week_id")
    def _check_voucher(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_("Amount must be greater than zero."))
            if rec.week_id and rec.week_id.state == "closed":
                raise ValidationError(_("Cannot record vouchers in a closed accounting week."))
            if rec.tx_type == "farm_advance" and rec.partner_id:
                limit = rec.partner_id.sudo().dairy_advance_limit or 0.0
                if limit > 0 and rec.amount > limit and not self.env.user.has_group("dairy_core.group_dairy_manager"):
                    raise UserError(
                        _("Advance (%.2f) exceeds farm limit (%.2f). Manager approval is required!")
                        % (rec.amount, limit)
                    )

    @api.model_create_multi
    def create(self, vals_list):
        Week = self.env["dairy.accounting.week"]
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].sudo().next_by_code("dairy.financial.transaction") or "New"
            tdate = vals.get("tx_date") or fields.Date.context_today(self)
            cid = vals.get("company_id") or self.env.company.id
            self.env["res.company"].check_dairy_period_open(tdate, self.env["res.company"].browse(cid))
            if not vals.get("week_id"):
                w = Week.sudo().find_week_for_date(tdate, cid)
                if w:
                    vals["week_id"] = w.id
        return super().create(vals_list)

    def write(self, vals):
        protected = {"amount", "treasury_id", "tx_type", "partner_id", "tx_date"}
        if protected.intersection(vals.keys()):
            for rec in self:
                if rec.state == "posted":
                    raise UserError(_("Cannot modify financial fields of a posted voucher. Cancel it first."))
        return super().write(vals)

    def action_post(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft vouchers can be posted."))
            self.env["res.company"].check_dairy_period_open(rec.tx_date, rec.company_id)
            if rec.direction == "out":
                rec.treasury_id.check_sufficient_funds(rec.amount)
            rec.write({"state": "posted"})
            rec.treasury_id.invalidate_recordset(["current_balance"])
            if rec.partner_id:
                rec.partner_id.sudo().invalidate_recordset(["dairy_farm_balance", "dairy_customer_balance"])

    def action_cancel(self):
        if not self.env.user.has_group("dairy_core.group_dairy_manager"):
            raise UserError(_("Only a Dairy Manager can cancel a posted voucher."))
        for rec in self:
            rec.write({"state": "cancelled"})
            rec.treasury_id.invalidate_recordset(["current_balance"])
            if rec.partner_id:
                rec.partner_id.sudo().invalidate_recordset(["dairy_farm_balance", "dairy_customer_balance"])

    def action_request_deletion(self):
        self.ensure_one()
        return self.env["dairy.approval.request"].open_delete_request_wizard(self)

    def unlink(self):
        posted = self.filtered(lambda r: r.state != "draft")
        if posted:
            self.env["dairy.approval.request"].check_delete_approved(posted)
        return super().unlink()
