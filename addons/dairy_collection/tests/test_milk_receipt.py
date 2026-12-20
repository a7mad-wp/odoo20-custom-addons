from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDairyMilkReceipt(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.supplier = cls.env['res.partner'].create({
            'name': 'Test Farm Supplier',
            'is_milk_supplier': True,
            'default_milk_price': 25.0,
        })

    def test_01_receipt_lifecycle_and_total(self):
        """Test sequence generation, computed total_amount, and state transitions."""
        receipt = self.env['dairy.milk.receipt'].create({
            'supplier_id': self.supplier.id,
            'milk_type': 'buffalo',
            'quantity_kg': 100.0,
            'fat_percentage': 6.5,
            'unit_price': 25.0,
        })
        self.assertNotEqual(receipt.name, 'New')
        self.assertEqual(receipt.total_amount, 2500.0)
        self.assertEqual(receipt.state, 'draft')

        receipt.action_confirm()
        self.assertEqual(receipt.state, 'confirmed')

        receipt.action_mark_paid()
        self.assertEqual(receipt.state, 'paid')

    def test_02_validation_constraints(self):
        """Test that negative quantity or invalid fat % raises ValidationError."""
        with self.assertRaises(ValidationError):
            self.env['dairy.milk.receipt'].create({
                'supplier_id': self.supplier.id,
                'milk_type': 'cow',
                'quantity_kg': -10.0,
                'unit_price': 20.0,
            })

        with self.assertRaises(ValidationError):
            self.env['dairy.milk.receipt'].create({
                'supplier_id': self.supplier.id,
                'milk_type': 'cow',
                'quantity_kg': 50.0,
                'fat_percentage': 25.0,
                'unit_price': 20.0,
            })

    def test_03_user_cannot_delete_receipt(self):
        """Test that Dairy / User (cru) cannot delete a receipt (AccessError)."""
        receipt = self.env['dairy.milk.receipt'].create({
            'supplier_id': self.supplier.id,
            'milk_type': 'buffalo',
            'quantity_kg': 40.0,
            'unit_price': 25.0,
        })
        clerk_user = self.env['res.users'].create({
            'name': 'Milk Clerk Test',
            'login': 'milk_clerk_unit_test',
            'group_ids': [Command.set([self.env.ref('dairy_collection.group_dairy_user').id])],
        })
        with self.assertRaises(AccessError):
            receipt.with_user(clerk_user).unlink()
