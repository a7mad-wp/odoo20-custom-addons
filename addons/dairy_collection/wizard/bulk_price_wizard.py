from odoo import fields, models
from odoo.exceptions import UserError, ValidationError


class DairyBulkPriceWizard(models.TransientModel):
    _name = 'dairy.bulk.price.wizard'
    _description = 'Bulk Update Milk Unit Price'

    new_unit_price = fields.Float(
        string='New Unit Price (per kg)', required=True, digits=(10, 2)
    )

    def action_apply(self):
        self.ensure_one()
        if self.new_unit_price < 0:
            raise ValidationError("New unit price cannot be negative.")

        active_ids = self.env.context.get('active_ids', [])
        draft_receipts = self.env['dairy.milk.receipt'].browse(active_ids).filtered(
            lambda r: r.state == 'draft'
        )
        if not draft_receipts:
            raise UserError("No draft receipts selected. Only draft receipts can be updated.")

        # Batch write: 1 SQL query updates all selected draft receipts at once!
        draft_receipts.write({'unit_price': self.new_unit_price})
        return {'type': 'ir.actions.act_window_close'}
