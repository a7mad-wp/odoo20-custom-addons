from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DairyProductSale(models.Model):
    _name = "dairy.product.sale"
    _description = "Dairy Finished Product Sale"
    _inherit = ["mail.thread"]
    _order = "sale_date desc, id desc"

    name = fields.Char(string="Invoice No.", required=True, copy=False, readonly=True, default="New")
    sale_date = fields.Date(string="Sale Date", required=True, default=fields.Date.context_today, index=True)
    customer_id = fields.Many2one(
        "res.partner",
        string="Customer",
        required=True,
        domain="[('is_dairy_customer', '=', True)]",
        index=True,
    )
    item_id = fields.Many2one("dairy.inventory.item", string="Product", required=True, index=True)
    quantity = fields.Float(string="Quantity", required=True, digits=(12, 3))
    unit_price = fields.Float(string="Unit Price", required=True, digits=(14, 2))
    total_amount = fields.Float(string="Total Amount", compute="_compute_totals", store=True, digits=(14, 2))
    cogs_amount = fields.Float(string="COGS", digits=(14, 2), readonly=True)
    gross_profit = fields.Float(string="Gross Profit", compute="_compute_totals", store=True, digits=(14, 2))
    state = fields.Selection(
        [("draft", "Draft"), ("confirmed", "Confirmed"), ("cancelled", "Cancelled")],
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

    @api.depends("quantity", "unit_price", "cogs_amount")
    def _compute_totals(self):
        for rec in self:
            rec.total_amount = rec.quantity * rec.unit_price
            rec.gross_profit = rec.total_amount - (rec.cogs_amount or 0.0)

    @api.onchange("item_id")
    def _onchange_item_id(self):
        if self.item_id and self.item_id.default_sale_price:
            self.unit_price = self.item_id.default_sale_price

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].sudo().next_by_code("dairy.product.sale") or "New"
        return super().create(vals_list)

    def unlink(self):
        confirmed = self.filtered(lambda r: r.state == "confirmed")
        if confirmed:
            self.env["dairy.approval.request"].check_delete_approved(confirmed)
        return super().unlink()

    def action_confirm(self):
        Movement = self.env["dairy.stock.movement"]
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft sales can be confirmed."))
            avail = rec.item_id.current_stock
            if rec.quantity > avail:
                raise ValidationError(
                    _("Insufficient stock for %s! Available: %.2f, Requested: %.2f")
                    % (rec.item_id.name, avail, rec.quantity)
                )
            cust_sudo = rec.customer_id.sudo()
            cust_sudo.invalidate_recordset(["dairy_customer_balance"])
            limit = cust_sudo.dairy_credit_limit or 0.0
            if rec.company_id.sudo().dairy_enforce_credit_limit and limit > 0 and (cust_sudo.dairy_customer_balance + rec.total_amount) > limit:
                raise ValidationError(
                    _("Customer credit limit exceeded! Current balance: %.2f + Sale: %.2f > Limit: %.2f")
                    % (cust_sudo.dairy_customer_balance, rec.total_amount, limit)
                )
            avg_cost = rec.item_id.avg_unit_cost
            cogs = rec.quantity * avg_cost
            Movement.create({
                "movement_date": rec.sale_date,
                "item_id": rec.item_id.id,
                "movement_type": "sale_out",
                "direction": "out",
                "quantity": rec.quantity,
                "unit_cost": avg_cost,
                "ref_number": rec.name,
                "company_id": rec.company_id.id,
            })
            rec.item_id.invalidate_recordset(["current_stock", "stock_value", "is_low_stock"])
            rec.write({"state": "confirmed", "cogs_amount": cogs})
            rec.sudo().customer_id.invalidate_recordset(["dairy_customer_balance"])


class DairyProductPurchase(models.Model):
    _name = "dairy.product.purchase"
    _description = "Dairy Materials & Product Purchase"
    _inherit = ["mail.thread"]
    _order = "purchase_date desc, id desc"

    name = fields.Char(string="Purchase No.", required=True, copy=False, readonly=True, default="New")
    purchase_date = fields.Date(string="Purchase Date", required=True, default=fields.Date.context_today, index=True)
    supplier_id = fields.Many2one("res.partner", string="Supplier", required=True, index=True)
    item_id = fields.Many2one("dairy.inventory.item", string="Item", required=True, index=True)
    quantity = fields.Float(string="Quantity", required=True, digits=(12, 3))
    unit_cost = fields.Float(string="Unit Cost", required=True, digits=(14, 2))
    total_cost = fields.Float(string="Total Cost", compute="_compute_total", store=True, digits=(14, 2))
    state = fields.Selection(
        [("draft", "Draft"), ("confirmed", "Confirmed"), ("cancelled", "Cancelled")],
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

    @api.depends("quantity", "unit_cost")
    def _compute_total(self):
        for rec in self:
            rec.total_cost = rec.quantity * rec.unit_cost

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].sudo().next_by_code("dairy.product.purchase") or "New"
        return super().create(vals_list)

    def action_confirm(self):
        Movement = self.env["dairy.stock.movement"]
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft purchases can be confirmed."))
            prev_qty = rec.item_id.current_stock
            Movement.create({
                "movement_date": rec.purchase_date,
                "item_id": rec.item_id.id,
                "movement_type": "purchase_in",
                "direction": "in",
                "quantity": rec.quantity,
                "unit_cost": rec.unit_cost,
                "ref_number": rec.name,
                "company_id": rec.company_id.id,
            })
            rec.item_id._update_weighted_avg_cost(prev_qty, rec.quantity, rec.total_cost)
            rec.item_id.invalidate_recordset(["current_stock", "stock_value", "is_low_stock"])
            rec.write({"state": "confirmed"})
