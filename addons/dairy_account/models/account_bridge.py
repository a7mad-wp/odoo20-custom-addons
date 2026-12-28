from odoo import _, fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    dairy_auto_post_gl = fields.Boolean(
        string="Auto-Generate Odoo Invoices / Bills",
        default=True,
        help="Automatically create draft/posted account.move documents from confirmed dairy receipts, deliveries, and factory sales.",
    )
    dairy_milk_purchase_account_id = fields.Many2one("account.account", string="Milk Purchases Expense Account")
    dairy_milk_sales_account_id = fields.Many2one("account.account", string="Milk Sales Revenue Account")
    dairy_transport_revenue_account_id = fields.Many2one("account.account", string="Transport Revenue Account")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    dairy_auto_post_gl = fields.Boolean(related="company_id.dairy_auto_post_gl", readonly=False)
    dairy_milk_purchase_account_id = fields.Many2one(related="company_id.dairy_milk_purchase_account_id", readonly=False)
    dairy_milk_sales_account_id = fields.Many2one(related="company_id.dairy_milk_sales_account_id", readonly=False)
    dairy_transport_revenue_account_id = fields.Many2one(related="company_id.dairy_transport_revenue_account_id", readonly=False)


class DairyTreasuryAccount(models.Model):
    _inherit = "dairy.treasury.account"

    journal_id = fields.Many2one(
        "account.journal",
        string="Linked Accounting Journal",
        domain="[('type', 'in', ('cash', 'bank'))]",
    )


class DairyMilkReceipt(models.Model):
    _inherit = "dairy.milk.receipt"

    account_move_id = fields.Many2one("account.move", string="Vendor Bill", readonly=True, copy=False)

    def action_confirm(self):
        res = super().action_confirm()
        Move = self.env["account.move"].sudo()
        for rec in self.sudo():
            comp = rec.company_id
            if not comp.dairy_auto_post_gl or rec.account_move_id or rec.total_amount <= 0:
                continue
            journal = self.env["account.journal"].sudo().search([("type", "=", "purchase"), ("company_id", "=", comp.id)], limit=1)
            if not journal:
                continue
            line_vals = {
                "name": _("Raw Milk Receipt %s (%s)") % (rec.name, rec.milk_type),
                "quantity": rec.quantity_kg,
                "price_unit": rec.total_amount / rec.quantity_kg if rec.quantity_kg else rec.total_amount,
            }
            if comp.dairy_milk_purchase_account_id:
                line_vals["account_id"] = comp.dairy_milk_purchase_account_id.id
            bill = Move.create({
                "move_type": "in_invoice",
                "partner_id": rec.supplier_id.id,
                "invoice_date": rec.date,
                "date": rec.date,
                "journal_id": journal.id,
                "company_id": comp.id,
                "ref": rec.name,
                "invoice_line_ids": [(0, 0, line_vals)],
            })
            rec.account_move_id = bill.id
        return res


class DairyMilkDelivery(models.Model):
    _inherit = "dairy.milk.delivery"

    account_move_id = fields.Many2one("account.move", string="Customer Invoice", readonly=True, copy=False)

    def action_deliver(self):
        res = super().action_deliver()
        Move = self.env["account.move"].sudo()
        for rec in self.sudo():
            comp = rec.company_id
            if not comp.dairy_auto_post_gl or rec.account_move_id or rec.total_amount <= 0:
                continue
            journal = self.env["account.journal"].sudo().search([("type", "=", "sale"), ("company_id", "=", comp.id)], limit=1)
            if not journal:
                continue
            lines = []
            if rec.milk_subtotal > 0:
                l1 = {
                    "name": _("Milk Delivery %s (%s)") % (rec.name, rec.milk_type),
                    "quantity": rec.quantity_kg,
                    "price_unit": rec.milk_subtotal / rec.quantity_kg if rec.quantity_kg else rec.milk_subtotal,
                }
                if comp.dairy_milk_sales_account_id:
                    l1["account_id"] = comp.dairy_milk_sales_account_id.id
                lines.append((0, 0, l1))
            if rec.transport_total > 0:
                l2 = {
                    "name": _("Transport & Cooling Fees (%s)") % rec.name,
                    "quantity": 1.0,
                    "price_unit": rec.transport_total,
                }
                if comp.dairy_transport_revenue_account_id:
                    l2["account_id"] = comp.dairy_transport_revenue_account_id.id
                lines.append((0, 0, l2))
            if lines:
                inv = Move.create({
                    "move_type": "out_invoice",
                    "partner_id": rec.customer_id.id,
                    "invoice_date": rec.date,
                    "date": rec.date,
                    "journal_id": journal.id,
                    "company_id": comp.id,
                    "ref": rec.name,
                    "invoice_line_ids": lines,
                })
                rec.account_move_id = inv.id
        return res
