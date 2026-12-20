from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDairyMilkDelivery(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.supplier = cls.env['res.partner'].create({
            'name': 'Test Farm',
            'is_milk_supplier': True,
            'default_milk_price': 25.0,
        })
        cls.customer = cls.env['res.partner'].create({
            'name': 'Test Factory',
            'is_milk_customer': True,
            'default_sale_price': 32.0,
        })

    def test_01_delivery_stock_check(self):
        """Test that delivery succeeds within stock and fails when exceeding stock."""
        receipt = self.env['dairy.milk.receipt'].create({
            'supplier_id': self.supplier.id,
            'milk_type': 'cow',
            'quantity_kg': 100.0,
            'unit_price': 20.0,
        })
        receipt.action_confirm()

        # Trying to deliver more than available stock must fail
        over_delivery = self.env['dairy.milk.delivery'].create({
            'customer_id': self.customer.id,
            'milk_type': 'cow',
            'quantity_kg': 100000.0,
            'unit_price': 30.0,
        })
        with self.assertRaises(ValidationError):
            over_delivery.action_deliver()

        # Delivering valid quantity must succeed
        valid_delivery = self.env['dairy.milk.delivery'].create({
            'customer_id': self.customer.id,
            'milk_type': 'cow',
            'quantity_kg': 60.0,
            'unit_price': 30.0,
        })
        valid_delivery.action_deliver()
        self.assertEqual(valid_delivery.state, 'delivered')
        self.assertEqual(valid_delivery.total_amount, 1800.0)
