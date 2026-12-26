from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DairyInternalTransfer(models.Model):
    _name = 'dairy.internal.transfer'
    _description = 'Internal Raw Milk Transfer (Center to Factory)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'transfer_date desc, id desc'

    name = fields.Char(string='Transfer No.', required=True, copy=False, readonly=True, default='New')
    transfer_date = fields.Date(string='Transfer Date', required=True, default=fields.Date.context_today, index=True)
    from_location = fields.Char(string='From Location', required=True, default='Collection Center')
    to_location = fields.Char(string='To Location', required=True, default='Cheese Factory')
    milk_type = fields.Selection(
        [('buffalo', 'Buffalo Milk'), ('cow', 'Cow Milk'), ('mixed', 'Mixed')],
        string='Milk Type',
        required=True,
        default='buffalo',
        index=True,
    )
    sent_qty_kg = fields.Float(string='Sent Quantity (kg)', required=True, digits=(12, 3))
    received_qty_kg = fields.Float(string='Received Quantity (kg)', digits=(12, 3), default=0.0)
    loss_qty_kg = fields.Float(
        string='Transit Loss (kg)', compute='_compute_loss_and_cost', store=True, digits=(12, 3)
    )
    unit_cost = fields.Float(string='Unit Cost', digits=(10, 2), default=0.0)
    total_cost = fields.Float(
        string='Total Cost', compute='_compute_loss_and_cost', store=True, digits=(12, 2)
    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('sent', 'Sent'),
            ('received', 'Received'),
            ('rejected', 'Rejected'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        index=True,
        tracking=True,
    )
    quality_notes = fields.Text(string='Quality Notes')
    received_at = fields.Datetime(string='Received At', readonly=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company, index=True
    )

    @api.depends('sent_qty_kg', 'received_qty_kg', 'unit_cost')
    def _compute_loss_and_cost(self):
        for rec in self:
            rec.loss_qty_kg = max(0.0, rec.sent_qty_kg - rec.received_qty_kg) if rec.received_qty_kg else 0.0
            rec.total_cost = rec.sent_qty_kg * rec.unit_cost

    @api.constrains('sent_qty_kg', 'received_qty_kg')
    def _check_qtys(self):
        for rec in self:
            if rec.sent_qty_kg <= 0:
                raise ValidationError(_("Sent quantity must be greater than zero."))
            if rec.received_qty_kg < 0:
                raise ValidationError(_("Received quantity cannot be negative."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('dairy.internal.transfer') or 'New'
        return super().create(vals_list)

    def action_send(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("Only draft transfers can be sent."))
            rec.write({'state': 'sent'})

    def action_receive(self):
        for rec in self:
            if rec.state != 'sent':
                raise UserError(_("Only sent transfers can be received."))
            vals = {'state': 'received', 'received_at': fields.Datetime.now()}
            if not rec.received_qty_kg:
                vals['received_qty_kg'] = rec.sent_qty_kg
            rec.write(vals)

    def action_reject(self):
        self.write({'state': 'rejected'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})
