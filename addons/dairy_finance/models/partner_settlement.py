from odoo import _, api, fields, models
from odoo.exceptions import UserError


class DairyAccountingWeekSettlementExt(models.Model):
    _inherit = "dairy.accounting.week"

    def action_generate_weekly_invoices(self):
        self.ensure_one()
        Invoice = self.env["dairy.partner.invoice"]
        created_count = 0

        # 1. Farms with confirmed/paid receipts in this week
        if "dairy.milk.receipt" in self.env:
            farm_rows = self.env["dairy.milk.receipt"].sudo()._read_group(
                domain=[("week_id", "=", self.id), ("state", "in", ["confirmed", "paid"]), ("company_id", "=", self.company_id.id)],
                groupby=["supplier_id"],
                aggregates=["id:count"],
            )
            for partner, _cnt in farm_rows:
                if not partner:
                    continue
                exists = Invoice.search_count([
                    ("week_id", "=", self.id),
                    ("partner_type", "=", "farm"),
                    ("partner_id", "=", partner.id),
                    ("company_id", "=", self.company_id.id),
                ])
                if not exists:
                    Invoice.create({
                        "week_id": self.id,
                        "partner_type": "farm",
                        "partner_id": partner.id,
                        "company_id": self.company_id.id,
                    })
                    created_count += 1

        # 2. Customers with delivered milk in this week
        if "dairy.milk.delivery" in self.env:
            cust_rows = self.env["dairy.milk.delivery"].sudo()._read_group(
                domain=[
                    ("state", "=", "delivered"),
                    ("company_id", "=", self.company_id.id),
                    "|",
                    ("week_id", "=", self.id),
                    "&",
                    ("date", ">=", self.start_date),
                    ("date", "<=", self.end_date),
                ],
                groupby=["customer_id"],
                aggregates=["id:count"],
            )
            for partner, _cnt in cust_rows:
                if not partner:
                    continue
                exists = Invoice.search_count([
                    ("week_id", "=", self.id),
                    ("partner_type", "=", "customer"),
                    ("partner_id", "=", partner.id),
                    ("company_id", "=", self.company_id.id),
                ])
                if not exists:
                    Invoice.create({
                        "week_id": self.id,
                        "partner_type": "customer",
                        "partner_id": partner.id,
                        "company_id": self.company_id.id,
                    })
                    created_count += 1

        return {
            "name": _("Weekly Invoices — %s (%d generated)") % (self.name, created_count),
            "type": "ir.actions.act_window",
            "res_model": "dairy.partner.invoice",
            "view_mode": "list,form",
            "domain": [("week_id", "=", self.id)],
            "context": {"default_week_id": self.id},
        }


class ResPartnerSettlementExt(models.Model):
    _inherit = "res.partner"

    dairy_weekly_invoice_count = fields.Integer(
        string="Weekly Invoices",
        compute="_compute_dairy_weekly_invoice_count",
        groups="dairy_core.group_dairy_accountant",
    )

    def _compute_dairy_weekly_invoice_count(self):
        data = self.env["dairy.partner.invoice"].sudo()._read_group(
            domain=[("partner_id", "in", self.ids)],
            groupby=["partner_id"],
            aggregates=["id:count"],
        )
        counts = {p.id: c for p, c in data}
        for rec in self:
            rec.dairy_weekly_invoice_count = counts.get(rec.id, 0)

    def action_open_weekly_invoices(self):
        self.ensure_one()
        ptype = "farm" if self.is_dairy_farm else "customer"
        return {
            "name": _("Weekly Invoices — %s") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "dairy.partner.invoice",
            "view_mode": "list,form",
            "domain": [("partner_id", "=", self.id)],
            "context": {"default_partner_id": self.id, "default_partner_type": ptype},
        }


class DairyPartnerInvoice(models.Model):
    _name = "dairy.partner.invoice"
    _description = "Weekly Partner Invoice & Statement"
    _inherit = ["mail.thread"]
    _order = "id desc"

    week_id = fields.Many2one("dairy.accounting.week", string="Accounting Week", required=True, index=True)
    partner_type = fields.Selection([("farm", "Farm"), ("customer", "Customer")], string="Partner Type", required=True)
    partner_id = fields.Many2one("res.partner", string="Partner", required=True, index=True)

    # Quantity Summary (Read-Only)
    total_buffalo_kg = fields.Float(
        string="Total Buffalo (kg)",
        compute="_compute_settlement_amount",
        store=True,
        precompute=True,
        digits=(12, 3),
        readonly=True,
    )
    total_cow_kg = fields.Float(
        string="Total Cow (kg)",
        compute="_compute_settlement_amount",
        store=True,
        precompute=True,
        digits=(12, 3),
        readonly=True,
    )
    operations_count = fields.Integer(
        string="Operations Count",
        compute="_compute_settlement_amount",
        store=True,
        precompute=True,
        readonly=True,
    )

    # Financial Breakdown (Read-Only)
    gross_week_amount = fields.Float(
        string="Gross Week Supply / Sales",
        compute="_compute_settlement_amount",
        store=True,
        precompute=True,
        digits=(14, 2),
        readonly=True,
    )
    returns_week_amount = fields.Float(
        string="Week Returns Deduction",
        compute="_compute_settlement_amount",
        store=True,
        precompute=True,
        digits=(14, 2),
        readonly=True,
    )
    advances_paid_week_amount = fields.Float(
        string="Week Advances / Payments",
        compute="_compute_settlement_amount",
        store=True,
        precompute=True,
        digits=(14, 2),
        readonly=True,
    )
    amount = fields.Float(
        string="Net Amount Due",
        compute="_compute_settlement_amount",
        store=True,
        precompute=True,
        readonly=True,
        digits=(14, 2),
    )
    partner_running_balance = fields.Float(
        string="Partner Total Balance (All Weeks)",
        compute="_compute_partner_running_balance",
        digits=(14, 2),
        readonly=True,
    )

    # Detailed Weekly Lines (Computed Read-Only for UI Tabs & PDF Statement!)
    transaction_ids = fields.Many2many(
        "dairy.financial.transaction",
        string="Week Advances & Payments",
        compute="_compute_weekly_detail_lines",
    )

    treasury_id = fields.Many2one(
        "dairy.treasury.account",
        string="Settlement Treasury",
        default=lambda self: self.env["dairy.treasury.account"].search(
            [("company_id", "=", self.env.company.id), ("is_default", "=", True)], limit=1
        ),
    )
    paid_amount = fields.Float(string="Amount to Pay / Collect", digits=(14, 2), default=0.0)
    payment_method = fields.Selection(
        [("cash", "Cash"), ("transfer", "Bank Transfer"), ("wallet", "Wallet"), ("cheque", "Cheque")],
        string="Payment Method",
        default="cash",
    )
    voucher_id = fields.Many2one("dairy.financial.transaction", string="Settlement Voucher", readonly=True, copy=False)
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

    def _get_week_receipts(self):
        self.ensure_one()
        if not self.week_id or not self.partner_id or "dairy.milk.receipt" not in self.env:
            return self.env["res.partner"].browse()  # empty
        return self.env["dairy.milk.receipt"].sudo().search([
            ("week_id", "=", self.week_id.id),
            ("supplier_id", "=", self.partner_id.id),
            ("state", "in", ["confirmed", "paid"]),
        ], order="date asc, shift asc, id asc")

    def _get_week_deliveries(self):
        self.ensure_one()
        if not self.week_id or not self.partner_id or "dairy.milk.delivery" not in self.env:
            return self.env["res.partner"].browse()
        return self.env["dairy.milk.delivery"].sudo().search([
            ("customer_id", "=", self.partner_id.id),
            ("state", "=", "delivered"),
            "|",
            ("week_id", "=", self.week_id.id),
            "&",
            ("date", ">=", self.week_id.start_date),
            ("date", "<=", self.week_id.end_date),
        ], order="date asc, shift asc, id asc")

    def _get_week_transactions(self):
        self.ensure_one()
        if not self.week_id or not self.partner_id:
            return self.env["dairy.financial.transaction"].browse()
        tx_types = ["farm_advance", "farm_settlement"] if self.partner_type == "farm" else ["customer_advance", "customer_payment"]
        return self.env["dairy.financial.transaction"].sudo().search([
            ("partner_id", "=", self.partner_id.id),
            ("state", "=", "posted"),
            ("tx_type", "in", tx_types),
            "|",
            ("week_id", "=", self.week_id.id),
            "&",
            ("tx_date", ">=", self.week_id.start_date),
            ("tx_date", "<=", self.week_id.end_date),
        ], order="tx_date asc, id asc")

    def _compute_weekly_detail_lines(self):
        for rec in self:
            rec.transaction_ids = rec._get_week_transactions()

    def _compute_partner_running_balance(self):
        for rec in self:
            if not rec.partner_id:
                rec.partner_running_balance = 0.0
                continue
            p = rec.partner_id.sudo()
            rec.partner_running_balance = p.dairy_farm_balance if rec.partner_type == "farm" else p.dairy_customer_balance

    @api.depends("week_id", "partner_type", "partner_id")
    def _compute_settlement_amount(self):
        for rec in self:
            if not rec.week_id or not rec.partner_id or not rec.partner_type:
                rec.total_buffalo_kg = 0.0
                rec.total_cow_kg = 0.0
                rec.operations_count = 0
                rec.gross_week_amount = 0.0
                rec.returns_week_amount = 0.0
                rec.advances_paid_week_amount = 0.0
                rec.amount = 0.0
                continue
            w = rec.week_id
            pid = rec.partner_id.id
            txs = rec._get_week_transactions()
            adv_or_paid = sum(txs.mapped("amount"))
            if rec.partner_type == "farm":
                recs = rec._get_week_receipts() if "dairy.milk.receipt" in self.env else []
                buf_kg = sum(r.quantity_kg for r in recs if r.milk_type == "buffalo")
                cow_kg = sum(r.quantity_kg for r in recs if r.milk_type == "cow")
                earned = sum(r.total_amount for r in recs)
                rec.total_buffalo_kg = buf_kg
                rec.total_cow_kg = cow_kg
                rec.operations_count = len(recs)
                rec.gross_week_amount = earned
                rec.returns_week_amount = 0.0
                rec.advances_paid_week_amount = adv_or_paid
                rec.amount = earned - adv_or_paid
            else:
                dels = rec._get_week_deliveries() if "dairy.milk.delivery" in self.env else []
                buf_kg = sum(d.quantity_kg for d in dels if d.milk_type == "buffalo")
                cow_kg = sum(d.quantity_kg for d in dels if d.milk_type == "cow")
                billed = sum(d.total_amount for d in dels)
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
                rec.total_buffalo_kg = buf_kg
                rec.total_cow_kg = cow_kg
                rec.operations_count = len(dels)
                rec.gross_week_amount = billed
                rec.returns_week_amount = ret
                rec.advances_paid_week_amount = adv_or_paid
                rec.amount = billed - ret - adv_or_paid

    def action_refresh_breakdown(self):
        self._compute_settlement_amount()

    def action_submit(self):
        self._compute_settlement_amount()
        self.write({"state": "submitted"})

    def action_approve(self):
        if not self.env.user.has_group("dairy_core.group_dairy_manager"):
            raise UserError(_("Only Dairy Managers can approve weekly settlements."))
        self._compute_settlement_amount()
        self.write({"state": "approved"})

    def action_mark_paid(self):
        Voucher = self.env["dairy.financial.transaction"]
        for rec in self:
            if rec.state == "paid":
                raise UserError(_("This weekly settlement is already paid."))
            rec._compute_settlement_amount()
            pay_amt = rec.paid_amount if rec.paid_amount > 0 else rec.amount
            voucher = rec.voucher_id
            if pay_amt > 0 and not voucher:
                treasury = rec.treasury_id or self.env["dairy.treasury.account"].search(
                    [("company_id", "=", rec.company_id.id)], order="is_default desc, id asc", limit=1
                )
                if not treasury:
                    raise UserError(_("Please select a Settlement Treasury account before paying."))
                tx_type = "farm_settlement" if rec.partner_type == "farm" else "customer_payment"
                voucher = Voucher.create({
                    "week_id": rec.week_id.id,
                    "tx_date": fields.Date.context_today(self),
                    "tx_type": tx_type,
                    "partner_id": rec.partner_id.id,
                    "treasury_id": treasury.id,
                    "amount": pay_amt,
                    "description": _("Weekly Settlement (%s) — %s") % (rec.week_id.name, rec.partner_id.name),
                    "company_id": rec.company_id.id,
                })
                voucher.action_post()

            # Automatically mark this farm's confirmed receipts in this week as PAID!
            if rec.partner_type == "farm" and "dairy.milk.receipt" in self.env:
                confirmed_recs = rec._get_week_receipts().filtered(lambda r: r.state == "confirmed")
                if confirmed_recs:
                    confirmed_recs.action_mark_paid()

            rec.write({
                "state": "paid",
                "paid_amount": pay_amt,
                "voucher_id": voucher.id if voucher else False,
            })

    def action_open_week_operations(self):
        self.ensure_one()
        if self.partner_type == "farm" and "dairy.milk.receipt" in self.env:
            return {
                "name": _("Week Milk Receipts — %s") % self.partner_id.name,
                "type": "ir.actions.act_window",
                "res_model": "dairy.milk.receipt",
                "view_mode": "list,form",
                "domain": [("week_id", "=", self.week_id.id), ("supplier_id", "=", self.partner_id.id), ("state", "in", ["confirmed", "paid"])],
            }
        if self.partner_type == "customer" and "dairy.milk.delivery" in self.env:
            return {
                "name": _("Week Milk Deliveries — %s") % self.partner_id.name,
                "type": "ir.actions.act_window",
                "res_model": "dairy.milk.delivery",
                "view_mode": "list,form",
                "domain": [("customer_id", "=", self.partner_id.id), ("state", "=", "delivered"), ("date", ">=", self.week_id.start_date), ("date", "<=", self.week_id.end_date)],
            }
        return False
