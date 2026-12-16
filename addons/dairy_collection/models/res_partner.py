from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_milk_supplier = fields.Boolean(string='Milk Supplier', default=False)
    default_milk_price = fields.Float(string='Default Milk Price (per kg)', digits=(10, 2))
