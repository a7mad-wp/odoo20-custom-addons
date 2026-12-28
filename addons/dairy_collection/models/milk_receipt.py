from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DairyMilkReceipt(models.Model):
    _name = 'dairy.milk.receipt'
    _description = 'Milk Collection Receipt'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False, readonly=True, default='New'
    )
    week_id = fields.Many2one(
        'dairy.accounting.week',
        string='Accounting Week',
        index=True,
        tracking=True,
    )
    supplier_id = fields.Many2one(
        'res.partner',
        string='Supplier', index=True,
        required=True,
        domain="['|', ('is_milk_supplier', '=', True), ('is_dairy_farm', '=', True)]",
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
    pricing_mode = fields.Selection(
        [('fixed', 'Fixed / kg'), ('pont', 'By Pont')],
        string='Pricing Mode',
        required=True,
        default='fixed',
        tracking=True,
        groups='dairy_core.group_dairy_accountant',
    )
    quantity_kg = fields.Float(string='Quantity (kg)', required=True, digits=(10, 3), tracking=True)
    cow_separated_kg = fields.Float(
        string='Cow Separated from Buffalo (kg)',
        digits=(10, 3),
        default=0.0,
        help='Portion of buffalo delivery separated as cow milk on the scale. Farm is billed on total; tank receives actual split.',
    )
    actual_buffalo_kg = fields.Float(
        string='Net Actual Buffalo (kg)',
        compute='_compute_actual_tank_kg',
        store=True,
        digits=(10, 3),
    )
    actual_cow_kg = fields.Float(
        string='Net Actual Cow (kg)',
        compute='_compute_actual_tank_kg',
        store=True,
        digits=(10, 3),
    )
    fat_percentage = fields.Float(string='Fat % / Pont', digits=(5, 2))
    unit_price = fields.Float(
        string='Unit / Pont Price',
        default=0.0,
        digits=(10, 2),
        tracking=True,
        groups='dairy_core.group_dairy_accountant',
    )
    total_amount = fields.Float(
        string='Total Amount',
        compute='_compute_total_amount',
        store=True,
        digits=(12, 2),
        groups='dairy_core.group_dairy_accountant',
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

    @api.model
    def _resolve_supplier_pricing(self, supplier, milk_type, pricing_mode=None):
        sup = supplier.sudo()
        if milk_type == 'buffalo':
            mode = pricing_mode or sup.dairy_farm_buffalo_mode or 'fixed'
            if mode == 'pont' and sup.dairy_buffalo_pont_price:
                price = sup.dairy_buffalo_pont_price
            elif sup.dairy_buffalo_price:
                price = sup.dairy_buffalo_price
            else:
                price = sup.default_milk_price or 0.0
        else:
            mode = pricing_mode or sup.dairy_farm_cow_mode or 'fixed'
            if mode == 'pont' and sup.dairy_cow_pont_price:
                price = sup.dairy_cow_pont_price
            elif sup.dairy_cow_price:
                price = sup.dairy_cow_price
            else:
                price = sup.default_milk_price or 0.0
        return mode, price

    @api.depends('milk_type', 'quantity_kg', 'cow_separated_kg')
    def _compute_actual_tank_kg(self):
        for rec in self:
            if rec.milk_type == 'buffalo':
                sep = rec.cow_separated_kg or 0.0
                rec.actual_buffalo_kg = max(0.0, rec.quantity_kg - sep)
                rec.actual_cow_kg = sep
            else:
                rec.actual_buffalo_kg = 0.0
                rec.actual_cow_kg = rec.quantity_kg

    @api.depends('quantity_kg', 'unit_price', 'pricing_mode', 'fat_percentage')
    def _compute_total_amount(self):
        for rec in self.sudo():
            if rec.pricing_mode == 'pont':
                rec.total_amount = rec.quantity_kg * (rec.fat_percentage or 0.0) * (rec.unit_price or 0.0)
            else:
                rec.total_amount = rec.quantity_kg * (rec.unit_price or 0.0)

    @api.onchange('date', 'company_id')
    def _onchange_date_assign_week(self):
        if self.date and not self.week_id:
            cid = self.company_id.id or self.env.company.id
            self.week_id = self.env['dairy.accounting.week'].find_week_for_date(self.date, cid)

    @api.onchange('supplier_id', 'milk_type', 'pricing_mode')
    def _onchange_supplier_id(self):
        if not self.supplier_id:
            return
        if self.env.su or self.env.user.has_group('dairy_core.group_dairy_accountant'):
            _, price = self._resolve_supplier_pricing(self.supplier_id, self.milk_type, self.pricing_mode)
            if price:
                self.unit_price = price

    @api.constrains('quantity_kg', 'unit_price', 'fat_percentage', 'pricing_mode', 'cow_separated_kg', 'milk_type', 'week_id', 'date')
    def _check_values(self):
        for rec in self.sudo():
            if rec.quantity_kg <= 0:
                raise ValidationError(_("Quantity (kg) must be greater than zero."))
            if rec.unit_price < 0:
                raise ValidationError(_("Unit price cannot be negative."))
            if rec.fat_percentage < 0 or rec.fat_percentage > 15:
                raise ValidationError(_("Fat percentage / Pont must be between 0 and 15."))
            if rec.pricing_mode == 'pont' and rec.fat_percentage <= 0:
                raise ValidationError(_("Pont / Fat % must be greater than zero when Pricing Mode is By Pont."))
            if rec.cow_separated_kg < 0:
                raise ValidationError(_("Separated cow milk cannot be negative."))
            if rec.milk_type == 'buffalo' and rec.cow_separated_kg > rec.quantity_kg:
                raise ValidationError(_("Separated cow milk cannot exceed total buffalo quantity."))
            if rec.week_id:
                if rec.week_id.state == 'closed':
                    raise ValidationError(_("Cannot add or modify receipts in a closed accounting week."))
                if rec.date < rec.week_id.start_date or rec.date > rec.week_id.end_date:
                    raise ValidationError(_("Receipt date must fall within the selected accounting week."))

    def _check_shift_not_closed(self, check_date, shift, company_id):
        if self.env.su or self.env.user.has_group('dairy_core.group_dairy_manager'):
            return
        if self.env['dairy.shift.closure'].sudo().is_shift_closed(check_date, shift, company_id):
            raise UserError(_("This shift is already closed. Only a Dairy Manager can modify closed shifts."))

    @api.model_create_multi
    def create(self, vals_list):
        Week = self.env['dairy.accounting.week']
        can_see_prices = self.env.su or self.env.user.has_group('dairy_core.group_dairy_accountant')
        deferred_prices = []
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('dairy.milk.receipt') or 'New'
            check_date = vals.get('date') or fields.Date.context_today(self)
            shift = vals.get('shift') or 'morning'
            company_id = vals.get('company_id') or self.env.company.id
            self.env['res.company'].check_dairy_period_open(check_date, self.env['res.company'].browse(company_id))
            self._check_shift_not_closed(check_date, shift, company_id)
            if not vals.get('week_id'):
                week = Week.sudo().find_week_for_date(check_date, company_id)
                if week:
                    vals['week_id'] = week.id

            supplier = self.env['res.partner'].sudo().browse(vals.get('supplier_id')) if vals.get('supplier_id') else self.env['res.partner']
            mtype = vals.get('milk_type') or 'buffalo'
            if can_see_prices:
                if 'unit_price' not in vals and supplier:
                    mode, price = self._resolve_supplier_pricing(supplier, mtype, vals.get('pricing_mode'))
                    vals.setdefault('pricing_mode', mode)
                    vals['unit_price'] = price
                deferred_prices.append(None)
            else:
                req_mode = vals.pop('pricing_mode', None)
                req_price = vals.pop('unit_price', None)
                vals.pop('total_amount', None)
                mode, price = self._resolve_supplier_pricing(supplier, mtype, req_mode) if supplier else ('fixed', 0.0)
                deferred_prices.append({'pricing_mode': req_mode or mode, 'unit_price': req_price if req_price is not None else price})

        records = super().create(vals_list)
        for rec, pvals in zip(records, deferred_prices):
            if pvals:
                rec.sudo().write(pvals)
        return records

    def write(self, vals):
        for rec in self:
            self.env['res.company'].check_dairy_period_open(vals.get('date', rec.date), rec.company_id)
        if not self.env.su:
            for rec in self:
                self._check_shift_not_closed(
                    vals.get('date', rec.date),
                    vals.get('shift', rec.shift),
                    vals.get('company_id', rec.company_id.id),
                )
        res = super().write(vals)
        self.sudo().mapped('supplier_id').invalidate_recordset(['dairy_farm_balance'])
        return res

    def unlink(self):
        for rec in self:
            self.env['res.company'].check_dairy_period_open(rec.date, rec.company_id)
        non_draft = self.filtered(lambda r: r.state != 'draft')
        if non_draft:
            self.env['dairy.approval.request'].check_delete_approved(non_draft)
        return super().unlink()

    def action_confirm(self):
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError(_("Only draft receipts can be confirmed."))
        self.write({'state': 'confirmed'})

    def action_mark_paid(self):
        for rec in self:
            if rec.state != 'confirmed':
                raise ValidationError(_("Only confirmed receipts can be marked as paid."))
        self.write({'state': 'paid'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})

    def action_request_deletion(self):
        self.ensure_one()
        return self.env['dairy.approval.request'].open_delete_request_wizard(self)
