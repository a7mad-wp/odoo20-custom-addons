from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class DairyInventoryItem(models.Model):
    _name = "dairy.inventory.item"
    _description = "Dairy Inventory Item"
    _order = "category, code"

    code = fields.Char(string="Item Code", required=True, index=True)
    name = fields.Char(string="Item Name", required=True, index=True)
    category = fields.Selection(
        [
            ("finished_good", "Finished Good (Cheese / Dairy)"),
            ("raw_material", "Raw Material (Rennet / Salt)"),
            ("packaging", "Packaging"),
        ],
        string="Category",
        required=True,
        default="finished_good",
        index=True,
    )
    uom_name = fields.Char(string="Unit", required=True, default="kg")
    default_sale_price = fields.Float(string="Default Sale Price", digits=(14, 2), default=0.0)
    avg_unit_cost = fields.Float(string="Weighted Avg Cost", digits=(14, 2), default=0.0)
    min_stock_qty = fields.Float(string="Min Stock Qty", digits=(12, 3), default=0.0)
    current_stock = fields.Float(string="Current Stock", compute="_compute_stock", digits=(12, 3))
    stock_value = fields.Float(string="Stock Value", compute="_compute_stock", digits=(14, 2))
    is_low_stock = fields.Boolean(string="Low Stock", compute="_compute_stock")
    active = fields.Boolean(default=True)
    notes = fields.Text(string="Notes")
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company, index=True
    )

    _unique_item_code = models.Constraint("unique(code, company_id)", "Item code must be unique per company!")

    def _compute_stock(self):
        if not self.ids:
            return
        mv_data = self.env["dairy.stock.movement"]._read_group(
            domain=[("item_id", "in", self.ids)],
            groupby=["item_id", "direction"],
            aggregates=["quantity:sum"],
        )
        stock_map = {item_id: 0.0 for item_id in self.ids}
        for item, direction, qty_sum in mv_data:
            if direction == "in":
                stock_map[item.id] += qty_sum or 0.0
            else:
                stock_map[item.id] -= qty_sum or 0.0
        for rec in self:
            qty = stock_map.get(rec.id, 0.0)
            rec.current_stock = qty
            rec.stock_value = qty * rec.avg_unit_cost
            rec.is_low_stock = bool(rec.min_stock_qty > 0 and qty <= rec.min_stock_qty)

    def _update_weighted_avg_cost(self, prev_qty, added_qty, added_total_cost):
        self.ensure_one()
        if added_qty <= 0:
            return
        base_qty = max(prev_qty, 0.0)
        prev_val = base_qty * self.avg_unit_cost
        new_qty = base_qty + added_qty
        if new_qty > 0:
            self.avg_unit_cost = (prev_val + added_total_cost) / new_qty


class DairyStockMovement(models.Model):
    _name = "dairy.stock.movement"
    _description = "Dairy Stock Movement"
    _order = "movement_date desc, id desc"

    movement_date = fields.Date(string="Date", required=True, default=fields.Date.context_today, index=True)
    item_id = fields.Many2one("dairy.inventory.item", string="Item", required=True, index=True)
    movement_type = fields.Selection(
        [
            ("production_in", "Production Output"),
            ("sale_out", "Product Sale"),
            ("purchase_in", "Purchase Receipt"),
            ("adjustment_in", "Adjustment (In)"),
            ("adjustment_out", "Adjustment / Wastage (Out)"),
        ],
        string="Movement Type",
        required=True,
        index=True,
    )
    direction = fields.Selection([("in", "In"), ("out", "Out")], string="Direction", required=True)
    quantity = fields.Float(string="Quantity", required=True, digits=(12, 3))
    unit_cost = fields.Float(string="Unit Cost", digits=(14, 2), default=0.0)
    total_cost = fields.Float(string="Total Cost", compute="_compute_total_cost", store=True, digits=(14, 2))
    ref_number = fields.Char(string="Reference")
    notes = fields.Text(string="Notes")
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company, index=True
    )

    @api.depends("quantity", "unit_cost")
    def _compute_total_cost(self):
        for rec in self:
            rec.total_cost = rec.quantity * rec.unit_cost

    @api.constrains("quantity")
    def _check_qty(self):
        for rec in self:
            if rec.quantity <= 0:
                raise ValidationError(_("Movement quantity must be greater than zero."))
