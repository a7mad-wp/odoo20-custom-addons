from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DairyMilkReturn(models.Model):
    _name = 'dairy.milk.return'
    _description = 'Milk Return & Wastage'
    _inherit = ['mail.thread']
    _order = 'entry_date desc, id desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    week_id = fields.Many2one('dairy.accounting.week', string='Accounting Week', required=True, index=True)
    entry_date = fields.Date(string='Date', required=True, default=fields.Date.context_today, index=True)
    shift = fields.Selection(
        [('morning', 'Morning'), ('evening', 'Evening')],
        string='Shift',
        required=True,
        default='morning',
    )
    entry_type = fields.Selection(
        [
            ('customer_return_good', 'Customer Return (Good - Added to Stock)'),
            ('customer_return_spoiled', 'Customer Return (Spoiled - Excluded from Stock)'),
            ('tank_wastage', 'Operational Wastage / Spillage'),
            ('farm_rejected_quality', 'Farm Rejected (Quality Log Only)'),
        ],
        string='Entry Type',
        required=True,
        default='tank_wastage',
        index=True,
        tracking=True,
    )
    milk_type = fields.Selection(
        [('buffalo', 'Buffalo Milk'), ('cow', 'Cow Milk')],
        string='Milk Type',
        required=True,
        default='buffalo',
        index=True,
    )
    partner_id = fields.Many2one('res.partner', string='Farm / Customer', index=True)
    quantity_kg = fields.Float(string='Quantity (kg)', required=True, digits=(10, 3))
    pricing_mode = fields.Selection(
        [('fixed', 'Fixed / kg'), ('pont', 'By Pont')],
        string='Pricing Mode',
        default='fixed',
        groups='dairy_core.group_dairy_accountant',
    )
    pont = fields.Float(string='Pont / Fat %', digits=(5, 2), default=0.0)
    unit_price = fields.Float(
        string='Unit / Pont Price', digits=(10, 2), default=0.0, groups='dairy_core.group_dairy_accountant'
    )
    credit_or_loss_amount = fields.Float(
        string='Credit / Loss Value',
        compute='_compute_credit_or_loss',
        store=True,
        digits=(12, 2),
        groups='dairy_core.group_dairy_accountant',
    )
    reason = fields.Char(string='Reason')
    notes = fields.Text(string='Notes')
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company, index=True
    )

    @api.depends('entry_type', 'quantity_kg', 'pricing_mode', 'pont', 'unit_price')
    def _compute_credit_or_loss(self):
        for rec in self.sudo():
            if rec.entry_type == 'farm_rejected_quality':
                rec.credit_or_loss_amount = 0.0
            elif rec.pricing_mode == 'pont':
                rec.credit_or_loss_amount = rec.quantity_kg * (rec.pont or 0.0) * (rec.unit_price or 0.0)
            else:
                rec.credit_or_loss_amount = rec.quantity_kg * (rec.unit_price or 0.0)

    def _check_shift_not_closed(self, check_date, shift, company_id):
        if self.env.su or self.env.user.has_group('dairy_core.group_dairy_manager'):
            return
        if self.env['dairy.shift.closure'].sudo().is_shift_closed(check_date, shift, company_id):
            raise UserError(_("This shift is already closed. Only a Dairy Manager can modify returns in closed shifts."))

    @api.constrains('quantity_kg', 'week_id', 'entry_date')
    def _check_return(self):
        for rec in self:
            if rec.quantity_kg <= 0:
                raise ValidationError(_("Quantity (kg) must be greater than zero."))
            if rec.week_id:
                if rec.week_id.state == 'closed':
                    raise ValidationError(_("Cannot record returns/wastage in a closed accounting week."))
                if rec.entry_date < rec.week_id.start_date or rec.entry_date > rec.week_id.end_date:
                    raise ValidationError(_("Return/wastage date must fall within the selected accounting week."))

    @api.model_create_multi
    def create(self, vals_list):
        Week = self.env['dairy.accounting.week']
        can_see_prices = self.env.su or self.env.user.has_group('dairy_core.group_dairy_accountant')
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('dairy.milk.return') or 'New'
            edate = vals.get('entry_date') or fields.Date.context_today(self)
            shift = vals.get('shift') or 'morning'
            cid = vals.get('company_id') or self.env.company.id
            self.env['res.company'].check_dairy_period_open(edate, self.env['res.company'].browse(cid))
            self._check_shift_not_closed(edate, shift, cid)
            if not vals.get('week_id'):
                w = Week.sudo().find_week_for_date(edate, cid)
                if w:
                    vals['week_id'] = w.id
            if not can_see_prices:
                vals.pop('pricing_mode', None)
                vals.pop('unit_price', None)
                vals.pop('credit_or_loss_amount', None)
        records = super().create(vals_list)
        records.sudo().mapped('partner_id').invalidate_recordset(['dairy_customer_balance', 'dairy_farm_balance'])
        return records

    def write(self, vals):
        if not self.env.su:
            for rec in self:
                self._check_shift_not_closed(
                    vals.get('entry_date', rec.entry_date),
                    vals.get('shift', rec.shift),
                    vals.get('company_id', rec.company_id.id),
                )
        return super().write(vals)

    def unlink(self):
        if not self.env.su:
            for rec in self:
                self._check_shift_not_closed(rec.entry_date, rec.shift, rec.company_id.id)
        return super().unlink()
