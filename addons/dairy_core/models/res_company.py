from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ResCompany(models.Model):
    _inherit = "res.company"

    dairy_lock_date = fields.Date(
        string="Dairy Period Lock Date",
        help="No operational or financial dairy document dated on or before this date can be created, modified, or deleted.",
    )
    dairy_enforce_credit_limit = fields.Boolean(
        string="Enforce Customer Credit Limit",
        default=True,
    )
    dairy_prevent_negative_treasury = fields.Boolean(
        string="Prevent Negative Treasury Balance",
        default=True,
    )
    dairy_receipt_footer = fields.Char(
        string="Receipt Print Footer",
        default="Thank you for dealing with us — All weights verified on scale.",
    )

    @api.model
    def check_dairy_period_open(self, doc_date, company=None):
        if not doc_date:
            return True
        if isinstance(doc_date, str):
            doc_date = fields.Date.to_date(doc_date)
        comp = (company or self.env.company).sudo()
        if comp.dairy_lock_date and doc_date <= comp.dairy_lock_date:
            raise UserError(
                _("Period is locked up to %s! Cannot create, modify, or delete records on or before the lock date.")
                % (comp.dairy_lock_date,)
            )
        return True
