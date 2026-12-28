from datetime import date
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDairyFinance(TransactionCase):
    def setUp(self):
        super().setUp()
        self.co = self.env["res.company"].create({"name": "Fin Test Co"})
        self.week = self.env["dairy.accounting.week"].create({
            "name": "Fin Week",
            "start_date": date(2027, 3, 1),
            "end_date": date(2027, 3, 7),
            "company_id": self.co.id,
        })
        self.cash = self.env["dairy.treasury.account"].create({
            "name": "Main Safe",
            "account_type": "cash",
            "opening_balance": 10000.0,
            "is_default": True,
            "company_id": self.co.id,
        })
        self.wallet = self.env["dairy.treasury.account"].create({
            "name": "Vodafone Cash",
            "account_type": "mobile_wallet",
            "opening_balance": 2000.0,
            "company_id": self.co.id,
        })
        self.accountant = self.env["res.users"].create({
            "name": "Acc Fin",
            "login": "acc_fin_test",
            "company_id": self.co.id,
            "company_ids": [(6, 0, [self.co.id])],
            "group_ids": [(6, 0, [self.env.ref("dairy_core.group_dairy_accountant").id])],
        })

    def test_01_draft_to_posted_treasury_immutability_and_worker_wage(self):
        # Draft expense exceeding balance does NOT fail until posting, and posting blocks negative treasury!
        bad_exp = self.env["dairy.financial.transaction"].create({
            "tx_date": date(2027, 3, 2),
            "tx_type": "general_expense",
            "treasury_id": self.cash.id,
            "amount": 15000.0,
            "company_id": self.co.id,
        })
        self.assertEqual(bad_exp.state, "draft")
        self.assertAlmostEqual(self.cash.current_balance, 10000.0)
        with self.assertRaises(ValidationError):
            bad_exp.action_post()

        v_in = self.env["dairy.financial.transaction"].create({
            "tx_date": date(2027, 3, 2),
            "tx_type": "customer_payment",
            "treasury_id": self.cash.id,
            "amount": 5000.0,
            "company_id": self.co.id,
        })
        # Still draft -> safe unchanged!
        self.assertAlmostEqual(self.cash.current_balance, 10000.0)
        v_in.action_post()
        self.assertAlmostEqual(self.cash.current_balance, 15000.0)

        # Posted voucher CANNOT have its amount modified!
        with self.assertRaises(UserError):
            v_in.write({"amount": 100.0})

        tr = self.env["dairy.treasury.transfer"].create({
            "transfer_date": date(2027, 3, 3),
            "from_treasury_id": self.cash.id,
            "to_treasury_id": self.wallet.id,
            "amount": 3000.0,
            "company_id": self.co.id,
        })
        tr.action_post()
        self.assertAlmostEqual(self.cash.current_balance, 12000.0)
        self.assertAlmostEqual(self.wallet.current_balance, 5000.0)

        w = self.env["dairy.worker"].create({
            "name": "Mohamed",
            "pay_structure": "daily",
            "rate_amount": 250.0,
            "company_id": self.co.id,
        })
        wp = self.env["dairy.worker.payment"].create({
            "worker_id": w.id,
            "treasury_id": self.cash.id,
            "payment_date": date(2027, 3, 4),
            "days_worked": 4.0,
            "company_id": self.co.id,
        })
        self.assertAlmostEqual(wp.amount, 1000.0)
        wp.action_post()
        self.assertAlmostEqual(self.cash.current_balance, 11000.0)

    def test_02_weekly_settlement_breakdown_and_auto_treasury_payout(self):
        farm = self.env["res.partner"].create({
            "name": "Limited Farm",
            "is_dairy_farm": True,
            "is_milk_supplier": True,
            "dairy_advance_limit": 1000.0,
        })
        with self.assertRaises(UserError):
            self.env["dairy.financial.transaction"].with_user(self.accountant).create({
                "tx_date": date(2027, 3, 3),
                "tx_type": "farm_advance",
                "partner_id": farm.id,
                "treasury_id": self.cash.id,
                "amount": 2500.0,
                "company_id": self.co.id,
            })

        if "dairy.milk.receipt" in self.env:
            r = self.env["dairy.milk.receipt"].create({
                "supplier_id": farm.id,
                "date": date(2027, 3, 2),
                "milk_type": "buffalo",
                "quantity_kg": 100.0,
                "unit_price": 30.0,
                "company_id": self.co.id,
            })
            r.action_confirm()  # +3000 earned
            adv_v = self.env["dairy.financial.transaction"].create({
                "tx_date": date(2027, 3, 3),
                "tx_type": "farm_advance",
                "partner_id": farm.id,
                "treasury_id": self.cash.id,
                "amount": 800.0,
                "company_id": self.co.id,
            })
            adv_v.action_post()  # Cash: 10000 -> 9200, Farm balance: 2200
            self.assertAlmostEqual(farm.dairy_farm_balance, 2200.0)
            self.assertAlmostEqual(self.cash.current_balance, 9200.0)

            # Bulk-generate weekly invoices directly from Accounting Week!
            self.week.action_generate_weekly_invoices()
            inv = self.env["dairy.partner.invoice"].search([
                ("week_id", "=", self.week.id),
                ("partner_type", "=", "farm"),
                ("partner_id", "=", farm.id),
            ], limit=1)
            self.assertTrue(inv)
            inv.treasury_id = self.cash.id
            self.assertAlmostEqual(inv.total_buffalo_kg, 100.0)
            self.assertEqual(inv.operations_count, 1)
            self.assertAlmostEqual(inv.gross_week_amount, 3000.0)
            self.assertAlmostEqual(inv.advances_paid_week_amount, 800.0)
            self.assertAlmostEqual(inv.amount, 2200.0)

            inv.action_submit()
            inv.action_approve()
            inv.action_mark_paid()

            # Paying settlement MUST generate & post a 2200 voucher, zero farm balance, and deduct safe to 7000!
            self.assertEqual(inv.state, "paid")
            self.assertTrue(inv.voucher_id)
            self.assertEqual(inv.voucher_id.state, "posted")
            self.assertAlmostEqual(farm.dairy_farm_balance, 0.0)
            self.assertAlmostEqual(self.cash.current_balance, 7000.0)
            self.assertEqual(r.state, "paid", "Farm receipt must automatically become PAID after weekly settlement!")
