from odoo import api, fields, models


class DairyShiftClosure(models.Model):
    _name = "dairy.shift.closure"
    _description = "Dairy Shift Closure"
    _inherit = ["mail.thread"]
    _order = "closure_date desc, shift desc"

    closure_date = fields.Date(string="Shift Date", required=True, index=True, default=fields.Date.context_today)
    shift = fields.Selection(
        [("morning", "Morning"), ("evening", "Evening")],
        string="Shift",
        required=True,
        default="morning",
        index=True,
    )
    week_id = fields.Many2one("dairy.accounting.week", string="Accounting Week", index=True)
    received_buffalo_kg = fields.Float(string="Received Buffalo (kg)", digits=(12, 3), default=0.0)
    received_cow_kg = fields.Float(string="Received Cow (kg)", digits=(12, 3), default=0.0)
    dispatched_buffalo_kg = fields.Float(string="Dispatched Buffalo (kg)", digits=(12, 3), default=0.0)
    dispatched_cow_kg = fields.Float(string="Dispatched Cow (kg)", digits=(12, 3), default=0.0)
    closed_by_id = fields.Many2one("res.users", string="Closed By", default=lambda self: self.env.user, readonly=True)
    closed_at = fields.Datetime(string="Closed At", default=fields.Datetime.now, readonly=True)
    notes = fields.Text(string="Notes")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )

    _unique_shift_closure_company = models.Constraint(
        "unique(closure_date, shift, company_id)",
        "This shift is already closed for the selected date and company!",
    )

    @api.model
    def _gather_shift_totals(self, closure_date, shift, company_id):
        totals = {
            "received_buffalo_kg": 0.0,
            "received_cow_kg": 0.0,
            "dispatched_buffalo_kg": 0.0,
            "dispatched_cow_kg": 0.0,
        }
        if not closure_date or not shift:
            return totals
        if "dairy.milk.receipt" in self.env:
            r_data = self.env["dairy.milk.receipt"].sudo()._read_group(
                domain=[
                    ("date", "=", closure_date),
                    ("shift", "=", shift),
                    ("company_id", "=", company_id),
                    ("state", "in", ["confirmed", "paid"]),
                ],
                groupby=[],
                aggregates=["actual_buffalo_kg:sum", "actual_cow_kg:sum"],
            )
            if r_data:
                totals["received_buffalo_kg"] = r_data[0][0] or 0.0
                totals["received_cow_kg"] = r_data[0][1] or 0.0
        if "dairy.milk.delivery" in self.env:
            d_data = self.env["dairy.milk.delivery"].sudo()._read_group(
                domain=[
                    ("date", "=", closure_date),
                    ("shift", "=", shift),
                    ("company_id", "=", company_id),
                    ("state", "=", "delivered"),
                ],
                groupby=["milk_type"],
                aggregates=["quantity_kg:sum"],
            )
            for mtype, qsum in d_data:
                if mtype == "buffalo":
                    totals["dispatched_buffalo_kg"] = qsum or 0.0
                elif mtype == "cow":
                    totals["dispatched_cow_kg"] = qsum or 0.0
        return totals

    @api.onchange("closure_date", "shift", "company_id")
    def _onchange_compute_shift_totals(self):
        if self.closure_date and self.shift:
            cid = self.company_id.id or self.env.company.id
            if not self.week_id:
                self.week_id = self.env["dairy.accounting.week"].find_week_for_date(self.closure_date, cid)
            totals = self._gather_shift_totals(self.closure_date, self.shift, cid)
            for k, v in totals.items():
                setattr(self, k, v)

    @api.model_create_multi
    def create(self, vals_list):
        Week = self.env["dairy.accounting.week"]
        for vals in vals_list:
            cdate = vals.get("closure_date") or fields.Date.context_today(self)
            shift = vals.get("shift") or "morning"
            cid = vals.get("company_id") or self.env.company.id
            if not vals.get("week_id"):
                w = Week.find_week_for_date(cdate, cid)
                if w:
                    vals["week_id"] = w.id
            if not any(vals.get(k) for k in ("received_buffalo_kg", "received_cow_kg", "dispatched_buffalo_kg", "dispatched_cow_kg")):
                vals.update(self._gather_shift_totals(cdate, shift, cid))
        return super().create(vals_list)

    @api.model
    def is_shift_closed(self, check_date, shift, company_id=None):
        company_id = company_id or self.env.company.id
        return bool(
            self.search_count([
                ("closure_date", "=", check_date),
                ("shift", "=", shift),
                ("company_id", "=", company_id),
            ])
        )
