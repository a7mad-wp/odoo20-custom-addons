from odoo import _, api, fields, models
from odoo.exceptions import UserError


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
    week_id = fields.Many2one("dairy.accounting.week", string="Accounting Week", readonly=True, index=True)
    state = fields.Selection(
        [("draft", "Draft Review"), ("closed", "Closed")],
        string="Status",
        default="closed",
        required=True,
        index=True,
        tracking=True,
    )

    # 100% System-Calculated Read-Only Metrics (NEVER editable manually in UI!)
    receipts_count = fields.Integer(string="Confirmed Receipts Count", readonly=True, default=0)
    dispatches_count = fields.Integer(string="Confirmed Deliveries Count", readonly=True, default=0)
    draft_pending_count = fields.Integer(string="Unconfirmed Drafts in Shift", compute="_compute_draft_pending_count")
    received_buffalo_kg = fields.Float(string="Received Buffalo (kg)", digits=(12, 3), readonly=True, default=0.0)
    received_cow_kg = fields.Float(string="Received Cow (kg)", digits=(12, 3), readonly=True, default=0.0)
    dispatched_buffalo_kg = fields.Float(string="Dispatched Buffalo (kg)", digits=(12, 3), readonly=True, default=0.0)
    dispatched_cow_kg = fields.Float(string="Dispatched Cow (kg)", digits=(12, 3), readonly=True, default=0.0)
    returns_wastage_kg = fields.Float(string="Returns / Wastage (kg)", digits=(12, 3), readonly=True, default=0.0)

    closed_by_id = fields.Many2one("res.users", string="Closed By", default=lambda self: self.env.user, readonly=True)
    closed_at = fields.Datetime(string="Closed At", default=fields.Datetime.now, readonly=True)
    notes = fields.Text(string="Shift Handover Notes")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )

    _unique_shift_closure_company = models.Constraint(
        "unique(closure_date, shift, company_id)",
        "This shift record already exists for the selected date and company!",
    )

    @api.model
    def _count_pending_drafts(self, closure_date, shift, company_id):
        if not closure_date or not shift:
            return 0
        cnt = 0
        if "dairy.milk.receipt" in self.env:
            cnt += self.env["dairy.milk.receipt"].sudo().search_count([
                ("date", "=", closure_date),
                ("shift", "=", shift),
                ("company_id", "=", company_id),
                ("state", "=", "draft"),
            ])
        if "dairy.milk.delivery" in self.env:
            cnt += self.env["dairy.milk.delivery"].sudo().search_count([
                ("date", "=", closure_date),
                ("shift", "=", shift),
                ("company_id", "=", company_id),
                ("state", "=", "draft"),
            ])
        return cnt

    @api.depends("closure_date", "shift", "company_id")
    def _compute_draft_pending_count(self):
        for rec in self:
            cid = rec.company_id.id or self.env.company.id
            rec.draft_pending_count = self._count_pending_drafts(rec.closure_date, rec.shift, cid)

    @api.model
    def _gather_shift_totals(self, closure_date, shift, company_id):
        totals = {
            "receipts_count": 0,
            "dispatches_count": 0,
            "received_buffalo_kg": 0.0,
            "received_cow_kg": 0.0,
            "dispatched_buffalo_kg": 0.0,
            "dispatched_cow_kg": 0.0,
            "returns_wastage_kg": 0.0,
        }
        if not closure_date or not shift:
            return totals
        if "dairy.milk.receipt" in self.env:
            r_dom = [
                ("date", "=", closure_date),
                ("shift", "=", shift),
                ("company_id", "=", company_id),
                ("state", "in", ["confirmed", "paid"]),
            ]
            totals["receipts_count"] = self.env["dairy.milk.receipt"].sudo().search_count(r_dom)
            r_data = self.env["dairy.milk.receipt"].sudo()._read_group(
                domain=r_dom,
                groupby=[],
                aggregates=["actual_buffalo_kg:sum", "actual_cow_kg:sum"],
            )
            if r_data:
                totals["received_buffalo_kg"] = r_data[0][0] or 0.0
                totals["received_cow_kg"] = r_data[0][1] or 0.0
        if "dairy.milk.delivery" in self.env:
            d_dom = [
                ("date", "=", closure_date),
                ("shift", "=", shift),
                ("company_id", "=", company_id),
                ("state", "=", "delivered"),
            ]
            totals["dispatches_count"] = self.env["dairy.milk.delivery"].sudo().search_count(d_dom)
            d_data = self.env["dairy.milk.delivery"].sudo()._read_group(
                domain=d_dom,
                groupby=["milk_type"],
                aggregates=["quantity_kg:sum"],
            )
            for mtype, qsum in d_data:
                if mtype == "buffalo":
                    totals["dispatched_buffalo_kg"] = qsum or 0.0
                elif mtype == "cow":
                    totals["dispatched_cow_kg"] = qsum or 0.0
        if "dairy.milk.return" in self.env:
            ret_data = self.env["dairy.milk.return"].sudo()._read_group(
                domain=[
                    ("entry_date", "=", closure_date),
                    ("shift", "=", shift),
                    ("company_id", "=", company_id),
                ],
                groupby=[],
                aggregates=["quantity_kg:sum"],
            )
            if ret_data:
                totals["returns_wastage_kg"] = ret_data[0][0] or 0.0
        return totals

    @api.onchange("closure_date", "shift", "company_id")
    def _onchange_compute_shift_totals(self):
        if self.closure_date and self.shift:
            cid = self.company_id.id or self.env.company.id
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
            computed = self._gather_shift_totals(cdate, shift, cid)
            for k, v in computed.items():
                vals.setdefault(k, v)
            target_state = vals.get("state") or self.env.context.get("default_state") or "closed"
            vals.setdefault("state", target_state)
            if target_state == "closed":
                pending = self._count_pending_drafts(cdate, shift, cid)
                if pending > 0:
                    raise UserError(
                        _("Cannot close shift! There are %d unconfirmed draft receipt(s)/delivery(s) in this shift. Confirm or cancel them first.")
                        % pending
                    )
        return super().create(vals_list)

    def write(self, vals):
        if not (self.env.su or self.env.user.has_group("dairy_core.group_dairy_manager")):
            if any(rec.state == "closed" for rec in self):
                raise UserError(_("This shift is already closed. Only a Dairy Manager can modify closed shifts."))
        return super().write(vals)

    def action_refresh_totals(self):
        for rec in self:
            if rec.state == "closed":
                raise UserError(_("Cannot refresh a closed shift."))
            vals = self._gather_shift_totals(rec.closure_date, rec.shift, rec.company_id.id)
            w = self.env["dairy.accounting.week"].find_week_for_date(rec.closure_date, rec.company_id.id)
            if w:
                vals["week_id"] = w.id
            rec.write(vals)
        self.invalidate_recordset(["draft_pending_count"])

    def action_close_shift(self):
        for rec in self:
            if rec.state == "closed":
                raise UserError(_("Shift is already closed."))
            pending = self._count_pending_drafts(rec.closure_date, rec.shift, rec.company_id.id)
            if pending > 0:
                raise UserError(
                    _("Cannot close shift! There are %d unconfirmed draft receipt(s)/delivery(s) in this shift. Confirm or cancel them first.")
                    % pending
                )
            vals = self._gather_shift_totals(rec.closure_date, rec.shift, rec.company_id.id)
            vals.update({
                "state": "closed",
                "closed_by_id": self.env.user.id,
                "closed_at": fields.Datetime.now(),
            })
            rec.write(vals)

    def action_reopen_shift(self):
        if not self.env.user.has_group("dairy_core.group_dairy_manager"):
            raise UserError(_("Only a Dairy Manager can reopen a closed shift."))
        self.write({"state": "draft"})

    @api.model
    def is_shift_closed(self, check_date, shift, company_id=None):
        company_id = company_id or self.env.company.id
        return bool(
            self.search_count([
                ("closure_date", "=", check_date),
                ("shift", "=", shift),
                ("company_id", "=", company_id),
                ("state", "=", "closed"),
            ])
        )
