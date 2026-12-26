from odoo import _, api, fields, models
from odoo.exceptions import UserError


class DairyPartnerInvoice(models.Model):
    _name = "dairy.partner.invoice"
    _description = "Weekly Partner Settlement Invoice"
    _inherit = ["mail.thread"]
    _order = "id desc"

    week_id = fields.Many2one("dairy.accounting.week", string="Accounting Week", required=True, index=True)
    partner_type = fields.Selection([("farm", "Farm"), ("customer", "Customer")], string="Partner Type", required=True)
    partner_id = fields.Many2one("res.partner", string="Partner", required=True, index=True)
    amount = fields.Float(
        string="Net Amount",
        compute="_compute_settlement_amount",
        store=True,
        precompute=True,
        readonly=False,
        digits=(14, 2),
        required=True,
    )
    paid_amount = fields.Float(string="Paid Amount", digits=(14, 2), default=0.0)
    payment_method = fields.Selection(
        [("cash", "Cash"), ("transfer", "Bank Transfer"), ("wallet", "Wallet"), ("cheque", "Cheque")],
        string="Payment Method",
        default="cash",
    )
    state = fields.Selection(
        [("draft", "Draft"), ("submitted", "Submitted"), ("approved", "Approved"), ("paid", "Paid")],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    notes = fields.Text(string="Notes")
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company, index=True
    )

    _unique_partner_week = models.Constraint(
        "unique(week_id, partner_type, partner_id, company_id)",
        "A weekly settlement already exists for this partner and week!",
    )

    @api.depends("week_id", "partner_type", "partner_id")
    def _compute_settlement_amount(self):
        for rec in self:
            if not rec.week_id or not rec.partner_id or not rec.partner_type:
                if not rec.amount:
                    rec.amount = 0.0
                continue
            w = rec.week_id
            pid = rec.partner_id.id
            if rec.partner_type == "farm":
                earned = 0.0
                if "dairy.milk.receipt" in self.env:
                    r_data = self.env["dairy.milk.receipt"].sudo()._read_group(
                        domain=[("week_id", "=", w.id), ("supplier_id", "=", pid), ("state", "in", ["confirmed", "paid"])],
                        groupby=[],
                        aggregates=["total_amount:sum"],
                    )
                    earned = (r_data[0][0] or 0.0) if r_data else 0.0
                adv = 0.0
                tx_data = self.env["dairy.financial.transaction"].sudo()._read_group(
                    domain=[
                        ("partner_id", "=", pid),
                        ("tx_type", "in", ["farm_advance", "farm_settlement"]),
                        "|",
                        ("week_id", "=", w.id),
                        "&",
                        ("tx_date", ">=", w.start_date),
                        ("tx_date", "<=", w.end_date),
                    ],
                    groupby=[],
                    aggregates=["amount:sum"],
                )
                adv = (tx_data[0][0] or 0.0) if tx_data else 0.0
                rec.amount = earned - adv
            else:
                billed = 0.0
                if "dairy.milk.delivery" in self.env:
                    d_data = self.env["dairy.milk.delivery"].sudo()._read_group(
                        domain=[
                            ("customer_id", "=", pid),
                            ("state", "=", "delivered"),
                            "|",
                            ("week_id", "=", w.id),
                            "&",
                            ("date", ">=", w.start_date),
                            ("date", "<=", w.end_date),
                        ],
                        groupby=[],
                        aggregates=["total_amount:sum"],
                    )
                    billed += (d_data[0][0] or 0.0) if d_data else 0.0
                if "dairy.product.sale" in self.env:
                    s_data = self.env["dairy.product.sale"].sudo()._read_group(
                        domain=[
                            ("customer_id", "=", pid),
                            ("state", "=", "confirmed"),
                            ("sale_date", ">=", w.start_date),
                            ("sale_date", "<=", w.end_date),
                        ],
                        groupby=[],
                        aggregates=["total_amount:sum"],
                    )
                    billed += (s_data[0][0] or 0.0) if s_data else 0.0
                ret = 0.0
                if "dairy.milk.return" in self.env:
                    ret_data = self.env["dairy.milk.return"].sudo()._read_group(
                        domain=[
                            ("week_id", "=", w.id),
                            ("partner_id", "=", pid),
                            ("entry_type", "in", ["customer_return_good", "customer_return_spoiled"]),
                        ],
                        groupby=[],
                        aggregates=["credit_or_loss_amount:sum"],
                    )
                    ret = (ret_data[0][0] or 0.0) if ret_data else 0.0
                paid = 0.0
                tx_data = self.env["dairy.financial.transaction"].sudo()._read_group(
                    domain=[
                        ("partner_id", "=", pid),
                        ("tx_type", "in", ["customer_advance", "customer_payment"]),
                        "|",
                        ("week_id", "=", w.id),
                        "&",
                        ("tx_date", ">=", w.start_date),
                        ("tx_date", "<=", w.end_date),
                    ],
                    groupby=[],
                    aggregates=["amount:sum"],
                )
                paid = (tx_data[0][0] or 0.0) if tx_data else 0.0
                rec.amount = billed - ret - paid

    def action_submit(self):
        self.write({"state": "submitted"})

    def action_approve(self):
        if not self.env.user.has_group("dairy_core.group_dairy_manager"):
            raise UserError(_("Only Dairy Managers can approve weekly settlements."))
        self.write({"state": "approved"})

    def action_mark_paid(self):
        for rec in self:
            rec.write({"state": "paid", "paid_amount": rec.paid_amount or rec.amount})
