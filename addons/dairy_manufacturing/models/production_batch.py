from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DairyProductionBatch(models.Model):
    _name = "dairy.production.batch"
    _description = "Cheese Factory Production Batch"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "production_date desc, id desc"

    name = fields.Char(string="Batch Number", required=True, copy=False, readonly=True, default="New")
    production_date = fields.Date(string="Production Date", required=True, default=fields.Date.context_today, index=True)
    week_id = fields.Many2one("dairy.accounting.week", string="Accounting Week", index=True)
    output_item_id = fields.Many2one(
        "dairy.inventory.item",
        string="Finished Product",
        required=True,
        domain="[('category', '=', 'finished_good')]",
        index=True,
    )
    raw_buffalo_kg = fields.Float(string="Raw Buffalo Milk (kg)", digits=(12, 3), default=0.0)
    raw_cow_kg = fields.Float(string="Raw Cow Milk (kg)", digits=(12, 3), default=0.0)
    milk_cost_total = fields.Float(
        string="Raw Milk Cost",
        compute="_compute_milk_cost_total",
        store=True,
        precompute=True,
        readonly=False,
        digits=(14, 2),
    )
    other_materials_cost = fields.Float(string="Other Materials Cost", digits=(14, 2), default=0.0)
    labor_overhead_cost = fields.Float(string="Labor & Overhead Cost", digits=(14, 2), default=0.0)
    total_batch_cost = fields.Float(string="Total Batch Cost", compute="_compute_costing", store=True, digits=(14, 2))
    produced_qty = fields.Float(string="Produced Quantity", required=True, digits=(12, 3))
    unit_cost = fields.Float(string="Unit Cost", compute="_compute_costing", store=True, digits=(14, 2))
    yield_pct = fields.Float(string="Yield %", compute="_compute_costing", store=True, digits=(6, 2))
    state = fields.Selection(
        [("draft", "Draft"), ("done", "Done"), ("cancelled", "Cancelled")],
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

    @api.depends("week_id", "raw_buffalo_kg", "raw_cow_kg", "company_id")
    def _compute_milk_cost_total(self):
        has_audit = "dairy.tank.audit" in self.env
        Audit = self.env["dairy.tank.audit"].sudo() if has_audit else None
        for rec in self:
            if rec.week_id and has_audit:
                avg_buf, avg_cow = Audit.compute_week_avg_purchase_prices(
                    rec.week_id.id, rec.company_id.id or self.env.company.id
                )
                rec.milk_cost_total = (rec.raw_buffalo_kg or 0.0) * avg_buf + (rec.raw_cow_kg or 0.0) * avg_cow
            elif not rec.milk_cost_total:
                rec.milk_cost_total = 0.0

    @api.depends("raw_buffalo_kg", "raw_cow_kg", "milk_cost_total", "other_materials_cost", "labor_overhead_cost", "produced_qty")
    def _compute_costing(self):
        for rec in self:
            total = (rec.milk_cost_total or 0.0) + (rec.other_materials_cost or 0.0) + (rec.labor_overhead_cost or 0.0)
            rec.total_batch_cost = total
            rec.unit_cost = (total / rec.produced_qty) if rec.produced_qty > 0 else 0.0
            total_milk = (rec.raw_buffalo_kg or 0.0) + (rec.raw_cow_kg or 0.0)
            rec.yield_pct = ((rec.produced_qty / total_milk) * 100.0) if total_milk > 0 else 0.0

    @api.constrains("produced_qty", "raw_buffalo_kg", "raw_cow_kg", "week_id")
    def _check_values(self):
        for rec in self:
            if rec.produced_qty <= 0:
                raise ValidationError(_("Produced quantity must be greater than zero."))
            if rec.raw_buffalo_kg < 0 or rec.raw_cow_kg < 0:
                raise ValidationError(_("Raw milk quantities cannot be negative."))
            if rec.week_id and rec.week_id.state == "closed":
                raise ValidationError(_("Cannot record production batches in a closed accounting week."))

    @api.model_create_multi
    def create(self, vals_list):
        Week = self.env["dairy.accounting.week"]
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].sudo().next_by_code("dairy.production.batch") or "New"
            pdate = vals.get("production_date") or fields.Date.context_today(self)
            cid = vals.get("company_id") or self.env.company.id
            self.env["res.company"].check_dairy_period_open(pdate, self.env["res.company"].browse(cid))
            if not vals.get("week_id"):
                w = Week.sudo().find_week_for_date(pdate, cid)
                if w:
                    vals["week_id"] = w.id
        return super().create(vals_list)

    def unlink(self):
        done = self.filtered(lambda r: r.state == "done")
        if done:
            self.env["dairy.approval.request"].check_delete_approved(done)
        return super().unlink()

    def action_confirm(self):
        Movement = self.env["dairy.stock.movement"]
        has_audit = "dairy.tank.audit" in self.env
        Audit = self.env["dairy.tank.audit"].sudo() if has_audit else None
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft batches can be confirmed."))
            if has_audit and rec.raw_buffalo_kg > 0:
                avail_buf = Audit.compute_tank_stock("buffalo", rec.company_id.id)
                if rec.raw_buffalo_kg > avail_buf:
                    raise ValidationError(
                        _("Insufficient buffalo milk balance! Available: %.2f kg, Required: %.2f kg")
                        % (avail_buf, rec.raw_buffalo_kg)
                    )
            if has_audit and rec.raw_cow_kg > 0:
                avail_cow = Audit.compute_tank_stock("cow", rec.company_id.id)
                if rec.raw_cow_kg > avail_cow:
                    raise ValidationError(
                        _("Insufficient cow milk balance! Available: %.2f kg, Required: %.2f kg")
                        % (avail_cow, rec.raw_cow_kg)
                    )
            item_sudo = rec.output_item_id.sudo()
            prev_qty = item_sudo.current_stock
            Movement.sudo().create({
                "movement_date": rec.production_date,
                "item_id": item_sudo.id,
                "movement_type": "production_in",
                "direction": "in",
                "quantity": rec.produced_qty,
                "unit_cost": rec.sudo().unit_cost,
                "ref_number": rec.name,
                "company_id": rec.company_id.id,
            })
            item_sudo._update_weighted_avg_cost(prev_qty, rec.produced_qty, rec.sudo().total_batch_cost)
            rec.output_item_id.invalidate_recordset(["current_stock", "stock_value", "is_low_stock"])
            rec.write({"state": "done"})

    def action_request_deletion(self):
        self.ensure_one()
        return self.env["dairy.approval.request"].open_delete_request_wizard(self)

    def init(self):
        if "dairy.milk.analysis" in self.env:
            self.env["dairy.milk.analysis"].init()
