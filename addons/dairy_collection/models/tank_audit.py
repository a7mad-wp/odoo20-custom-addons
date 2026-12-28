from odoo import _, api, fields, models
from odoo.exceptions import UserError


class DairyTankAudit(models.Model):
    _name = 'dairy.tank.audit'
    _description = 'Weekly Audit'
    _inherit = ['mail.thread']
    _order = 'audit_date desc, id desc'

    week_id = fields.Many2one('dairy.accounting.week', string='Accounting Week', required=True, index=True)
    audit_date = fields.Date(string='Audit Date', required=True, default=fields.Date.context_today)
    state = fields.Selection(
        [('draft', 'Draft'), ('approved', 'Approved')],
        string='Status',
        default='draft',
        required=True,
        index=True,
        tracking=True,
    )

    expected_buffalo_kg = fields.Float(string='Expected Buffalo (kg)', digits=(12, 3), readonly=True)
    actual_buffalo_kg = fields.Float(string='Actual Buffalo Balance (kg)', digits=(12, 3), required=True, default=0.0)
    variance_buffalo_kg = fields.Float(
        string='Buffalo Variance (kg)', compute='_compute_variances', store=True, digits=(12, 3)
    )
    avg_buffalo_price = fields.Float(string='Avg Buffalo Price', digits=(10, 2), readonly=True)
    variance_buffalo_value = fields.Float(
        string='Buffalo Variance Value', compute='_compute_variances', store=True, digits=(12, 2)
    )

    expected_cow_kg = fields.Float(string='Expected Cow (kg)', digits=(12, 3), readonly=True)
    actual_cow_kg = fields.Float(string='Actual Cow Balance (kg)', digits=(12, 3), required=True, default=0.0)
    variance_cow_kg = fields.Float(
        string='Cow Variance (kg)', compute='_compute_variances', store=True, digits=(12, 3)
    )
    avg_cow_price = fields.Float(string='Avg Cow Price', digits=(10, 2), readonly=True)
    variance_cow_value = fields.Float(
        string='Cow Variance Value', compute='_compute_variances', store=True, digits=(12, 2)
    )

    notes = fields.Text(string='Notes')
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company, index=True
    )

    _unique_tank_audit_week = models.Constraint(
        'unique(week_id, company_id)',
        'A weekly audit already exists for this accounting week!',
    )

    @api.depends('expected_buffalo_kg', 'actual_buffalo_kg', 'avg_buffalo_price', 'expected_cow_kg', 'actual_cow_kg', 'avg_cow_price')
    def _compute_variances(self):
        for rec in self:
            rec.variance_buffalo_kg = rec.actual_buffalo_kg - rec.expected_buffalo_kg
            rec.variance_buffalo_value = rec.variance_buffalo_kg * rec.avg_buffalo_price
            rec.variance_cow_kg = rec.actual_cow_kg - rec.expected_cow_kg
            rec.variance_cow_value = rec.variance_cow_kg * rec.avg_cow_price

    @api.model
    def compute_week_avg_purchase_prices(self, week_id, company_id=None):
        company_id = company_id or self.env.company.id
        data = self.env['dairy.milk.receipt'].sudo()._read_group(
            domain=[
                ('week_id', '=', week_id),
                ('company_id', '=', company_id),
                ('state', 'in', ['confirmed', 'paid']),
            ],
            groupby=['milk_type'],
            aggregates=['quantity_kg:sum', 'total_amount:sum'],
        )
        avg_buf, avg_cow = 0.0, 0.0
        for mtype, qty_sum, amt_sum in data:
            if mtype == 'buffalo' and qty_sum:
                avg_buf = (amt_sum or 0.0) / qty_sum
            elif mtype == 'cow' and qty_sum:
                avg_cow = (amt_sum or 0.0) / qty_sum
        return avg_buf, avg_cow

    @api.model
    def compute_tank_stock(self, milk_type, company_id, week=None):
        if milk_type not in ('buffalo', 'cow') or not company_id:
            return 0.0

        actual_field = 'actual_buffalo_kg' if milk_type == 'buffalo' else 'actual_cow_kg'
        opening = 0.0
        if week:
            opening = week.opening_buffalo_kg if milk_type == 'buffalo' else week.opening_cow_kg

        rec_domain = [('company_id', '=', company_id), ('state', 'in', ['confirmed', 'paid'])]
        if week:
            rec_domain.append(('week_id', '=', week.id))
        r_data = self.env['dairy.milk.receipt'].sudo()._read_group(rec_domain, [], [f'{actual_field}:sum'])
        in_actual = (r_data[0][0] or 0.0) if r_data else 0.0

        ret_domain = [('company_id', '=', company_id), ('milk_type', '=', milk_type)]
        if week:
            ret_domain.append(('week_id', '=', week.id))
        ret_data = self.env['dairy.milk.return'].sudo()._read_group(ret_domain, ['entry_type'], ['quantity_kg:sum'])
        good_ret, wastage = 0.0, 0.0
        for etype, qsum in ret_data:
            if etype == 'customer_return_good':
                good_ret += qsum or 0.0
            elif etype == 'tank_wastage':
                wastage += qsum or 0.0

        delivered = 0.0
        if 'dairy.milk.delivery' in self.env:
            del_domain = [('company_id', '=', company_id), ('milk_type', '=', milk_type), ('state', '=', 'delivered')]
            if week:
                del_domain.extend([('date', '>=', week.start_date), ('date', '<=', week.end_date)])
            d_data = self.env['dairy.milk.delivery'].sudo()._read_group(del_domain, [], ['quantity_kg:sum'])
            delivered = (d_data[0][0] or 0.0) if d_data else 0.0

        transferred = 0.0
        if 'dairy.internal.transfer' in self.env:
            tr_domain = [('company_id', '=', company_id), ('milk_type', '=', milk_type), ('state', 'in', ['sent', 'received'])]
            if week:
                tr_domain.extend([('transfer_date', '>=', week.start_date), ('transfer_date', '<=', week.end_date)])
            t_data = self.env['dairy.internal.transfer'].sudo()._read_group(tr_domain, [], ['sent_qty_kg:sum'])
            transferred = (t_data[0][0] or 0.0) if t_data else 0.0

        consumed_mfg = 0.0
        if 'dairy.production.batch' in self.env:
            raw_field = 'raw_buffalo_kg' if milk_type == 'buffalo' else 'raw_cow_kg'
            mfg_domain = [('company_id', '=', company_id), ('state', '=', 'done')]
            if week:
                mfg_domain.extend([('production_date', '>=', week.start_date), ('production_date', '<=', week.end_date)])
            m_data = self.env['dairy.production.batch'].sudo()._read_group(mfg_domain, [], [f'{raw_field}:sum'])
            consumed_mfg = (m_data[0][0] or 0.0) if m_data else 0.0

        return opening + in_actual + good_ret - wastage - delivered - transferred - consumed_mfg

    def _prepare_expected_vals(self, week, cid):
        exp_buf = self.compute_tank_stock('buffalo', cid, week=week)
        exp_cow = self.compute_tank_stock('cow', cid, week=week)
        avg_buf, avg_cow = self.compute_week_avg_purchase_prices(week.id, cid)
        return {
            'expected_buffalo_kg': exp_buf,
            'expected_cow_kg': exp_cow,
            'avg_buffalo_price': avg_buf,
            'avg_cow_price': avg_cow,
        }

    @api.onchange('week_id', 'company_id')
    def _onchange_week_compute_expected(self):
        if self.week_id:
            cid = self.company_id.id or self.env.company.id
            for k, v in self._prepare_expected_vals(self.week_id, cid).items():
                setattr(self, k, v)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('week_id'):
                cid = vals.get('company_id') or self.env.company.id
                week = self.env['dairy.accounting.week'].browse(vals['week_id'])
                vals.update(self._prepare_expected_vals(week, cid))
        return super().create(vals_list)

    def action_compute_expected(self):
        for rec in self:
            if rec.state == 'approved':
                raise UserError(_("Cannot recompute an approved weekly audit. Reset to draft first."))
            rec.write(self._prepare_expected_vals(rec.week_id, rec.company_id.id))

    def action_approve(self):
        for rec in self:
            rec.write(self._prepare_expected_vals(rec.week_id, rec.company_id.id))
            rec.write({'state': 'approved'})

    def action_reset_draft(self):
        if not self.env.user.has_group('dairy_core.group_dairy_manager'):
            raise UserError(_("Only a Dairy Manager can reopen an approved weekly audit."))
        self.write({'state': 'draft'})
