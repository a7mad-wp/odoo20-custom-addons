from odoo import fields, models


PRICE_FIELDS = {
    "dairy_buffalo_price",
    "dairy_buffalo_pont_price",
    "dairy_cow_price",
    "dairy_cow_pont_price",
    "dairy_sale_buffalo_price",
    "dairy_sale_buffalo_pont_price",
    "dairy_sale_cow_price",
    "dairy_sale_cow_pont_price",
}


class ResPartner(models.Model):
    _inherit = "res.partner"

    is_dairy_farm = fields.Boolean(string="Milk Farm / Supplier", default=False, index=True)
    is_dairy_customer = fields.Boolean(string="Milk Customer / Factory", default=False, index=True)

    dairy_opening_balance = fields.Float(
        string="Opening Balance",
        digits=(14, 2),
        default=0.0,
        groups="dairy_core.group_dairy_accountant",
        help="For farms: + means center owes farm. For customers: + means customer owes center.",
    )
    dairy_farm_balance = fields.Float(
        string="Farm Running Balance",
        compute="_compute_dairy_balances",
        digits=(14, 2),
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_customer_balance = fields.Float(
        string="Customer Running Balance",
        compute="_compute_dairy_balances",
        digits=(14, 2),
        groups="dairy_core.group_dairy_accountant",
    )

    # Farm Pricing (Protected by Price Masking: hidden from Operator!)
    dairy_farm_buffalo_mode = fields.Selection(
        [("fixed", "Fixed / kg"), ("pont", "By Pont")],
        string="Farm Buffalo Pricing",
        default="fixed",
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_buffalo_price = fields.Float(
        string="Farm Buffalo Fixed Price",
        digits=(14, 2),
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_buffalo_pont_price = fields.Float(
        string="Farm Buffalo Pont Price",
        digits=(14, 2),
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_farm_cow_mode = fields.Selection(
        [("fixed", "Fixed / kg"), ("pont", "By Pont")],
        string="Farm Cow Pricing",
        default="fixed",
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_cow_price = fields.Float(
        string="Farm Cow Fixed Price",
        digits=(14, 2),
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_cow_pont_price = fields.Float(
        string="Farm Cow Pont Price",
        digits=(14, 2),
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_advance_limit = fields.Float(
        string="Max Advance Limit",
        digits=(14, 2),
        default=0.0,
        help="Maximum single advance without manager approval (0 = unlimited).",
        groups="dairy_core.group_dairy_accountant",
    )

    # Customer Pricing & Transport (Protected by Price Masking)
    dairy_cust_buffalo_mode = fields.Selection(
        [("fixed", "Fixed / kg"), ("pont", "By Pont")],
        string="Customer Buffalo Pricing",
        default="fixed",
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_sale_buffalo_price = fields.Float(
        string="Customer Buffalo Fixed Price",
        digits=(14, 2),
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_sale_buffalo_pont_price = fields.Float(
        string="Customer Buffalo Pont Price",
        digits=(14, 2),
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_cust_cow_mode = fields.Selection(
        [("fixed", "Fixed / kg"), ("pont", "By Pont")],
        string="Customer Cow Pricing",
        default="fixed",
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_sale_cow_price = fields.Float(
        string="Customer Cow Fixed Price",
        digits=(14, 2),
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_sale_cow_pont_price = fields.Float(
        string="Customer Cow Pont Price",
        digits=(14, 2),
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_transport_mode = fields.Selection(
        [("per_kg", "Per kg"), ("flat", "Flat Rate")],
        string="Transport Mode",
        default="per_kg",
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_transport_rate = fields.Float(
        string="Transport Rate",
        digits=(14, 2),
        default=0.0,
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_credit_limit = fields.Float(
        string="Dairy Credit Limit",
        digits=(14, 2),
        default=0.0,
        help="0 = unlimited.",
        groups="dairy_core.group_dairy_accountant",
    )
    dairy_settlement_cycle = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("biweekly", "Bi-Weekly"),
            ("monthly", "Monthly"),
        ],
        string="Settlement Cycle",
        default="weekly",
        groups="dairy_core.group_dairy_accountant",
    )

    def _compute_dairy_balances(self):
        pids = self.ids
        if not pids:
            for rec in self:
                rec.dairy_farm_balance = 0.0
                rec.dairy_customer_balance = 0.0
            return

        farm_earned = {pid: 0.0 for pid in pids}
        farm_paid = {pid: 0.0 for pid in pids}
        cust_billed = {pid: 0.0 for pid in pids}
        cust_returned = {pid: 0.0 for pid in pids}
        cust_paid = {pid: 0.0 for pid in pids}

        if "dairy.milk.receipt" in self.env:
            for partner, amt in self.env["dairy.milk.receipt"].sudo()._read_group(
                domain=[("supplier_id", "in", pids), ("state", "in", ["confirmed", "paid"])],
                groupby=["supplier_id"],
                aggregates=["total_amount:sum"],
            ):
                farm_earned[partner.id] += amt or 0.0

        if "dairy.milk.delivery" in self.env:
            for partner, amt in self.env["dairy.milk.delivery"].sudo()._read_group(
                domain=[("customer_id", "in", pids), ("state", "=", "delivered")],
                groupby=["customer_id"],
                aggregates=["total_amount:sum"],
            ):
                cust_billed[partner.id] += amt or 0.0

        if "dairy.product.sale" in self.env:
            for partner, amt in self.env["dairy.product.sale"].sudo()._read_group(
                domain=[("customer_id", "in", pids), ("state", "=", "confirmed")],
                groupby=["customer_id"],
                aggregates=["total_amount:sum"],
            ):
                cust_billed[partner.id] += amt or 0.0

        if "dairy.milk.return" in self.env:
            for partner, amt in self.env["dairy.milk.return"].sudo()._read_group(
                domain=[
                    ("partner_id", "in", pids),
                    ("entry_type", "in", ["customer_return_good", "customer_return_spoiled"]),
                ],
                groupby=["partner_id"],
                aggregates=["credit_or_loss_amount:sum"],
            ):
                cust_returned[partner.id] += amt or 0.0

        if "dairy.financial.transaction" in self.env:
            for partner, tx_type, amt in self.env["dairy.financial.transaction"].sudo()._read_group(
                domain=[("partner_id", "in", pids), ("state", "=", "posted")],
                groupby=["partner_id", "tx_type"],
                aggregates=["amount:sum"],
            ):
                if tx_type in ("farm_advance", "farm_settlement"):
                    farm_paid[partner.id] += amt or 0.0
                elif tx_type in ("customer_advance", "customer_payment"):
                    cust_paid[partner.id] += amt or 0.0

        for rec in self:
            opening = rec.sudo().dairy_opening_balance or 0.0
            rec.dairy_farm_balance = opening + farm_earned.get(rec.id, 0.0) - farm_paid.get(rec.id, 0.0)
            rec.dairy_customer_balance = (
                opening
                + cust_billed.get(rec.id, 0.0)
                - cust_returned.get(rec.id, 0.0)
                - cust_paid.get(rec.id, 0.0)
            )

    def write(self, vals):
        res = super().write(vals)
        if PRICE_FIELDS.intersection(vals.keys()):
            history_vals = []
            for partner in self.sudo():
                if partner.is_dairy_farm and any(
                    k in vals for k in ("dairy_buffalo_price", "dairy_buffalo_pont_price", "dairy_cow_price", "dairy_cow_pont_price")
                ):
                    history_vals.append({
                        "partner_id": partner.id,
                        "partner_role": "farm",
                        "buffalo_price": partner.dairy_buffalo_price,
                        "buffalo_pont_price": partner.dairy_buffalo_pont_price,
                        "cow_price": partner.dairy_cow_price,
                        "cow_pont_price": partner.dairy_cow_pont_price,
                        "notes": "Farm price updated",
                    })
                if partner.is_dairy_customer and any(
                    k in vals for k in ("dairy_sale_buffalo_price", "dairy_sale_buffalo_pont_price", "dairy_sale_cow_price", "dairy_sale_cow_pont_price")
                ):
                    history_vals.append({
                        "partner_id": partner.id,
                        "partner_role": "customer",
                        "buffalo_price": partner.dairy_sale_buffalo_price,
                        "buffalo_pont_price": partner.dairy_sale_buffalo_pont_price,
                        "cow_price": partner.dairy_sale_cow_price,
                        "cow_pont_price": partner.dairy_sale_cow_pont_price,
                        "notes": "Customer price updated",
                    })
            if history_vals:
                self.env["dairy.price.history"].sudo().create(history_vals)
        return res
