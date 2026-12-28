from datetime import date
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDairyAccountBridge(TransactionCase):
    def test_01_auto_vendor_bill_and_customer_invoice_with_transport(self):
        comp = self.env.company
        comp.dairy_auto_post_gl = True
        farm = self.env["res.partner"].create({"name": "GL Farm", "is_milk_supplier": True, "is_dairy_farm": True})
        cust = self.env["res.partner"].create({"name": "GL Factory", "is_milk_customer": True, "is_dairy_customer": True})

        rec = self.env["dairy.milk.receipt"].create({
            "supplier_id": farm.id,
            "date": date(2027, 2, 2),
            "milk_type": "buffalo",
            "quantity_kg": 100.0,
            "unit_price": 30.0,
        })
        rec.action_confirm()
        if self.env["account.journal"].search([("type", "=", "purchase"), ("company_id", "=", comp.id)], limit=1):
            self.assertTrue(rec.account_move_id)
            self.assertAlmostEqual(rec.account_move_id.amount_untaxed, 3000.0)

        deliv = self.env["dairy.milk.delivery"].create({
            "customer_id": cust.id,
            "date": date(2027, 2, 3),
            "milk_type": "buffalo",
            "quantity_kg": 50.0,
            "unit_price": 35.0,
            "transport_mode": "flat",
            "transport_rate": 100.0,
        })
        deliv.action_deliver()
        if self.env["account.journal"].search([("type", "=", "sale"), ("company_id", "=", comp.id)], limit=1):
            self.assertTrue(deliv.account_move_id)
            self.assertEqual(len(deliv.account_move_id.invoice_line_ids), 2)
            self.assertAlmostEqual(deliv.account_move_id.amount_untaxed, 1850.0)
