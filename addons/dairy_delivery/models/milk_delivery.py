from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DairyMilkDelivery(models.Model):
    _name = 'dairy.milk.delivery'
    _description = 'Milk Delivery Order'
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
    customer_id = fields.Many2one(
        'res.partner',
        string='Customer', index=True,
        required=True,
        domain="['|', ('is_milk_customer', '=', True), ('is_dairy_customer', '=', True)]",
        tracking=True,
    )
    date = fields.Date(
        string='Delivery Date', index=True, required=True, default=fields.Date.context_today, tracking=True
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
    pont = fields.Float(string='Pont / Fat %', digits=(5, 2), default=0.0)
    available_qty = fields.Float(
        string='Available Stock (kg)', compute='_compute_available_qty', digits=(10, 2)
    )
    quantity_kg = fields.Float(string='Quantity (kg)', required=True, digits=(10, 3), tracking=True)
    unit_price = fields.Float(
        string='Sale / Pont Price',
        default=0.0,
        digits=(10, 2),
        tracking=True,
        groups='dairy_core.group_dairy_accountant',
    )
    transport_mode = fields.Selection(
        [('per_kg', 'Per kg'), ('flat', 'Flat Rate')],
        string='Transport Mode',
        required=True,
        default='flat',
        groups='dairy_core.group_dairy_accountant',
    )
    transport_rate = fields.Float(
        string='Transport Rate', digits=(10, 2), default=0.0, groups='dairy_core.group_dairy_accountant'
    )
    transport_total = fields.Float(
        string='Transport Total',
        compute='_compute_total_amount',
        store=True,
        digits=(12, 2),
        groups='dairy_core.group_dairy_accountant',
    )
    milk_subtotal = fields.Float(
        string='Milk Subtotal',
        compute='_compute_total_amount',
        store=True,
        digits=(12, 2),
        groups='dairy_core.group_dairy_accountant',
    )
    total_amount = fields.Float(
        string='Total Amount',
        compute='_compute_total_amount',
        store=True,
        digits=(12, 2),
        groups='dairy_core.group_dairy_accountant',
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

    @api.model
    def _resolve_customer_pricing(self, customer, milk_type, pricing_mode=None):
        cust = customer.sudo()
        if milk_type == 'buffalo':
            mode = pricing_mode or cust.dairy_cust_buffalo_mode or 'fixed'
            if mode == 'pont' and cust.dairy_sale_buffalo_pont_price:
                price = cust.dairy_sale_buffalo_pont_price
            elif cust.dairy_sale_buffalo_price:
                price = cust.dairy_sale_buffalo_price
            else:
                price = cust.default_sale_price or 0.0
        else:
            mode = pricing_mode or cust.dairy_cust_cow_mode or 'fixed'
            if mode == 'pont' and cust.dairy_sale_cow_pont_price:
                price = cust.dairy_sale_cow_pont_price
            elif cust.dairy_sale_cow_price:
                price = cust.dairy_sale_cow_price
            else:
                price = cust.default_sale_price or 0.0
        t_mode = cust.dairy_transport_mode or 'flat'
        t_rate = cust.dairy_transport_rate or 0.0
        return mode, price, t_mode, t_rate

    def _get_available_milk_qty(self, milk_type, company):
        if not milk_type or not company:
            return 0.0
        return self.env['dairy.tank.audit'].sudo().compute_tank_stock(milk_type, company.id)

    @api.depends('milk_type', 'company_id', 'week_id')
    def _compute_available_qty(self):
        for rec in self:
            rec.available_qty = rec._get_available_milk_qty(rec.milk_type, rec.company_id)

    @api.depends('quantity_kg', 'unit_price', 'pricing_mode', 'pont', 'transport_mode', 'transport_rate')
    def _compute_total_amount(self):
        for rec in self.sudo():
            if rec.pricing_mode == 'pont':
                milk_sub = rec.quantity_kg * (rec.pont or 0.0) * (rec.unit_price or 0.0)
            else:
                milk_sub = rec.quantity_kg * (rec.unit_price or 0.0)
            if rec.transport_mode == 'per_kg':
                trans_tot = rec.quantity_kg * (rec.transport_rate or 0.0)
            else:
                trans_tot = rec.transport_rate or 0.0
            rec.milk_subtotal = milk_sub
            rec.transport_total = trans_tot
            rec.total_amount = milk_sub + trans_tot

    @api.onchange('date', 'company_id')
    def _onchange_date_assign_week(self):
        if self.date and not self.week_id:
            cid = self.company_id.id or self.env.company.id
            self.week_id = self.env['dairy.accounting.week'].find_week_for_date(self.date, cid)

    @api.onchange('customer_id', 'milk_type', 'pricing_mode')
    def _onchange_customer_id(self):
        if not self.customer_id:
            return
        if self.env.su or self.env.user.has_group('dairy_core.group_dairy_accountant'):
            _, price, t_mode, t_rate = self._resolve_customer_pricing(self.customer_id, self.milk_type, self.pricing_mode)
            if price:
                self.unit_price = price
            self.transport_mode = t_mode
            self.transport_rate = t_rate

    @api.constrains('quantity_kg', 'unit_price', 'pricing_mode', 'pont', 'transport_rate', 'week_id', 'date')
    def _check_values(self):
        for rec in self.sudo():
            if rec.quantity_kg <= 0:
                raise ValidationError(_("Quantity (kg) must be greater than zero."))
            if rec.unit_price < 0:
                raise ValidationError(_("Sale price cannot be negative."))
            if rec.transport_rate < 0:
                raise ValidationError(_("Transport rate cannot be negative."))
            if rec.pricing_mode == 'pont' and rec.pont <= 0:
                raise ValidationError(_("Pont must be greater than zero when Pricing Mode is By Pont."))
            if rec.week_id:
                if rec.week_id.state == 'closed':
                    raise ValidationError(_("Cannot add or modify deliveries in a closed accounting week."))
                if rec.date < rec.week_id.start_date or rec.date > rec.week_id.end_date:
                    raise ValidationError(_("Delivery date must fall within the selected accounting week."))

    def _check_shift_not_closed(self, check_date, shift, company_id):
        if self.env.su or self.env.user.has_group('dairy_core.group_dairy_manager'):
            return
        if self.env['dairy.shift.closure'].sudo().is_shift_closed(check_date, shift, company_id):
            raise UserError(_("This shift is already closed. Only a Dairy Manager can modify closed shifts."))

    @api.model_create_multi
    def create(self, vals_list):
        Week = self.env['dairy.accounting.week']
        can_see_prices = self.env.su or self.env.user.has_group('dairy_core.group_dairy_accountant')
        deferred = []
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('dairy.milk.delivery') or 'New'
            ddate = vals.get('date') or fields.Date.context_today(self)
            shift = vals.get('shift') or 'morning'
            cid = vals.get('company_id') or self.env.company.id
            self.env['res.company'].check_dairy_period_open(ddate, self.env['res.company'].browse(cid))
            self._check_shift_not_closed(ddate, shift, cid)
            if not vals.get('week_id'):
                w = Week.sudo().find_week_for_date(ddate, cid)
                if w:
                    vals['week_id'] = w.id

            cust = self.env['res.partner'].sudo().browse(vals.get('customer_id')) if vals.get('customer_id') else self.env['res.partner']
            mtype = vals.get('milk_type') or 'buffalo'
            if can_see_prices:
                if 'unit_price' not in vals and cust:
                    mode, price, t_mode, t_rate = self._resolve_customer_pricing(cust, mtype, vals.get('pricing_mode'))
                    vals.setdefault('pricing_mode', mode)
                    vals['unit_price'] = price
                    vals.setdefault('transport_mode', t_mode)
                    vals.setdefault('transport_rate', t_rate)
                deferred.append(None)
            else:
                for k in ('pricing_mode', 'unit_price', 'transport_mode', 'transport_rate', 'transport_total', 'milk_subtotal', 'total_amount'):
                    vals.pop(k, None)
                mode, price, t_mode, t_rate = self._resolve_customer_pricing(cust, mtype) if cust else ('fixed', 0.0, 'flat', 0.0)
                deferred.append({
                    'pricing_mode': mode,
                    'unit_price': price,
                    'transport_mode': t_mode,
                    'transport_rate': t_rate,
                })

        records = super().create(vals_list)
        for rec, pvals in zip(records, deferred):
            if pvals:
                rec.sudo().write(pvals)
        return records

    def unlink(self):
        delivered = self.filtered(lambda r: r.state == 'delivered')
        if delivered:
            self.env['dairy.approval.request'].check_delete_approved(delivered)
        return super().unlink()

    def action_deliver(self):
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError(_("Only draft deliveries can be confirmed."))
            available = rec._get_available_milk_qty(rec.milk_type, rec.company_id)
            if rec.quantity_kg > available:
                raise ValidationError(
                    _("Insufficient milk stock! Available: %.2f kg, Requested: %.2f kg.") % (available, rec.quantity_kg)
                )
            # Credit limit check against REAL customer running balance (includes payments & returns!)
            cust_sudo = rec.customer_id.sudo()
            cust_sudo.invalidate_recordset(['dairy_customer_balance'])
            limit = cust_sudo.dairy_credit_limit or 0.0
            this_total = rec.sudo().total_amount
            if rec.company_id.sudo().dairy_enforce_credit_limit and limit > 0:
                current_balance = cust_sudo.dairy_customer_balance
                if current_balance + this_total > limit:
                    raise ValidationError(
                        _("Customer credit limit exceeded! Current balance: %.2f + This delivery: %.2f > Limit: %.2f")
                        % (current_balance, this_total, limit)
                    )
        self.write({'state': 'delivered'})
        self.sudo().mapped('customer_id').invalidate_recordset(['dairy_customer_balance'])

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})

    def action_request_deletion(self):
        self.ensure_one()
        return self.env['dairy.approval.request'].open_delete_request_wizard(self)
