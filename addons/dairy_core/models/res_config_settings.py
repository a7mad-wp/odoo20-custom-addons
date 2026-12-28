from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    dairy_lock_date = fields.Date(
        related="company_id.dairy_lock_date",
        readonly=False,
        string="Period Lock Date",
    )
    dairy_enforce_credit_limit = fields.Boolean(
        related="company_id.dairy_enforce_credit_limit",
        readonly=False,
        string="Enforce Customer Credit Limit",
    )
    dairy_prevent_negative_treasury = fields.Boolean(
        related="company_id.dairy_prevent_negative_treasury",
        readonly=False,
        string="Prevent Negative Treasury Balance",
    )
    dairy_receipt_footer = fields.Char(
        related="company_id.dairy_receipt_footer",
        readonly=False,
        string="Receipt Print Footer",
    )
    dairy_api_key = fields.Char(
        string="REST API Secret Key",
        config_parameter="dairy.api_key",
    )
