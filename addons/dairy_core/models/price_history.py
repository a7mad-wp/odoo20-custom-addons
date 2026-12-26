from odoo import fields, models


class DairyPriceHistory(models.Model):
    _name = "dairy.price.history"
    _description = "Dairy Partner Price History"
    _order = "changed_at desc, id desc"

    partner_id = fields.Many2one("res.partner", string="Partner", required=True, index=True, ondelete="cascade")
    partner_role = fields.Selection(
        [("farm", "Farm / Supplier"), ("customer", "Customer / Factory")],
        string="Partner Role",
        required=True,
        index=True,
    )
    buffalo_price = fields.Float(string="Buffalo Fixed Price", digits=(14, 2))
    buffalo_pont_price = fields.Float(string="Buffalo Pont Price", digits=(14, 2))
    cow_price = fields.Float(string="Cow Fixed Price", digits=(14, 2))
    cow_pont_price = fields.Float(string="Cow Pont Price", digits=(14, 2))
    changed_by_id = fields.Many2one("res.users", string="Changed By", default=lambda self: self.env.user, readonly=True)
    changed_at = fields.Datetime(string="Changed At", default=fields.Datetime.now, readonly=True, index=True)
    notes = fields.Char(string="Notes")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
