from odoo import api, fields, models
from odoo.exceptions import ValidationError


class DairyMilkReceipt(models.Model):
    _name = 'dairy.milk.receipt'
    _description = 'Milk Collection Receipt'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False, readonly=True, default='New'
    )
    supplier_id = fields.Many2one(
        'res.partner',
        string='Supplier', index=True,
        required=True,
        domain="[('is_milk_supplier', '=', True)]",
        tracking=True,
    )
    date = fields.Date(
        string='Receipt Date', index=True, required=True, default=fields.Date.context_today, tracking=True
    )
    shift = fields.Selection(
        [('morning', 'Morning'), ('evening', 'Evening')],
        string='Shift',
        required=True,
        default='morning',
    )
    milk_type = fields.Selection(
        [('cow', 'Cow Milk'), ('buffalo', 'Buffalo Milk')],
        string='Milk Type', index=True,
        required=True,
        default='buffalo',
        tracking=True,
    )
    quantity_kg = fields.Float(string='Quantity (kg)', required=True, digits=(10, 2), tracking=True)
    fat_percentage = fields.Float(string='Fat %', digits=(5, 2))
    unit_price = fields.Float(string='Unit Price', required=True, digits=(10, 2), tracking=True)
    total_amount = fields.Float(
        string='Total Amount', compute='_compute_total_amount', store=True, digits=(12, 2)
    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('paid', 'Paid'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status', index=True,
        default='draft',
        required=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company', string='Company', index=True, required=True, default=lambda self: self.env.company
    )
    notes = fields.Text(string='Notes')

    @api.depends('quantity_kg', 'unit_price')
    def _compute_total_amount(self):
        for rec in self:
            rec.total_amount = rec.quantity_kg * rec.unit_price

    @api.onchange('supplier_id')
    def _onchange_supplier_id(self):
        if self.supplier_id and self.supplier_id.default_milk_price:
            self.unit_price = self.supplier_id.default_milk_price

    @api.constrains('quantity_kg', 'unit_price', 'fat_percentage')
    def _check_values(self):
        for rec in self:
            if rec.quantity_kg <= 0:
                raise ValidationError("Quantity (kg) must be greater than zero.")
            if rec.unit_price < 0:
                raise ValidationError("Unit price cannot be negative.")
            if rec.fat_percentage < 0 or rec.fat_percentage > 15:
                raise ValidationError("Fat percentage must be between 0% and 15%.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('dairy.milk.receipt') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError("Only draft receipts can be confirmed.")
        self.write({'state': 'confirmed'})

    def action_mark_paid(self):
        for rec in self:
            if rec.state != 'confirmed':
                raise ValidationError("Only confirmed receipts can be marked as paid.")
        self.write({'state': 'paid'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})
