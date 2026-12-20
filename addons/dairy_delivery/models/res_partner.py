from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_milk_customer = fields.Boolean(string='Milk Customer', default=False)
    default_sale_price = fields.Float(string='Default Sale Price (per kg)', digits=(10, 2))
