from odoo import api, fields, models
from odoo.exceptions import ValidationError


class DairyMilkDelivery(models.Model):
    _name = 'dairy.milk.delivery'
    _description = 'Milk Delivery Order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False, readonly=True, default='New'
    )
    customer_id = fields.Many2one(
        'res.partner',
        string='Customer', index=True,
        required=True,
        domain="[('is_milk_customer', '=', True)]",
        tracking=True,
    )
    date = fields.Date(
        string='Delivery Date', index=True, required=True, default=fields.Date.context_today, tracking=True
    )
    milk_type = fields.Selection(
        [('cow', 'Cow Milk'), ('buffalo', 'Buffalo Milk')],
        string='Milk Type', index=True,
        required=True,
        default='buffalo',
        tracking=True,
    )
    available_qty = fields.Float(
        string='Available Stock (kg)', compute='_compute_available_qty', digits=(10, 2)
    )
    quantity_kg = fields.Float(string='Quantity (kg)', required=True, digits=(10, 2), tracking=True)
    unit_price = fields.Float(string='Sale Price', required=True, digits=(10, 2), tracking=True)
    total_amount = fields.Float(
        string='Total Amount', compute='_compute_total_amount', store=True, digits=(12, 2)
    )
    driver_name = fields.Char(string='Driver Name')
    vehicle_no = fields.Char(string='Vehicle No.')
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('delivered', 'Delivered'),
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

    def _get_available_milk_qty(self, milk_type, company):
        if not milk_type or not company:
            return 0.0
        received_data = self.env['dairy.milk.receipt']._read_group(
            domain=[
                ('milk_type', '=', milk_type),
                ('company_id', '=', company.id),
                ('state', 'in', ['confirmed', 'paid']),
            ],
            groupby=[],
            aggregates=['quantity_kg:sum'],
        )
        delivered_data = self.env['dairy.milk.delivery']._read_group(
            domain=[
                ('milk_type', '=', milk_type),
                ('company_id', '=', company.id),
                ('state', '=', 'delivered'),
            ],
            groupby=[],
            aggregates=['quantity_kg:sum'],
        )
        total_received = (received_data[0][0] or 0.0) if received_data else 0.0
        total_delivered = (delivered_data[0][0] or 0.0) if delivered_data else 0.0
        return total_received - total_delivered

    @api.depends('milk_type', 'company_id')
    def _compute_available_qty(self):
        for rec in self:
            rec.available_qty = rec._get_available_milk_qty(rec.milk_type, rec.company_id)

    @api.depends('quantity_kg', 'unit_price')
    def _compute_total_amount(self):
        for rec in self:
            rec.total_amount = rec.quantity_kg * rec.unit_price

    @api.onchange('customer_id')
    def _onchange_customer_id(self):
        if self.customer_id and self.customer_id.default_sale_price:
            self.unit_price = self.customer_id.default_sale_price

    @api.constrains('quantity_kg', 'unit_price')
    def _check_values(self):
        for rec in self:
            if rec.quantity_kg <= 0:
                raise ValidationError("Quantity (kg) must be greater than zero.")
            if rec.unit_price < 0:
                raise ValidationError("Sale price cannot be negative.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('dairy.milk.delivery') or 'New'
        return super().create(vals_list)

    def action_deliver(self):
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError("Only draft deliveries can be confirmed.")
            available = rec._get_available_milk_qty(rec.milk_type, rec.company_id)
            if rec.quantity_kg > available:
                raise ValidationError(
                    f"Insufficient milk stock! Available: {available:.2f} kg, Requested: {rec.quantity_kg:.2f} kg."
                )
        self.write({'state': 'delivered'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})
