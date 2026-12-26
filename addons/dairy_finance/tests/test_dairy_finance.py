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

    def test_01_treasury_balance_no_negative_and_auto_worker_wage(self):
        # Outflow exceeding balance (15000 > 10000) MUST fail!
        with self.assertRaises(ValidationError):
            self.env["dairy.financial.transaction"].create({
                "tx_date": date(2027, 3, 2),
                "tx_type": "general_expense",
                "treasury_id": self.cash.id,
                "amount": 15000.0,
                "company_id": self.co.id,
            })

        self.env["dairy.financial.transaction"].create({
            "tx_date": date(2027, 3, 2),
            "tx_type": "customer_payment",
            "treasury_id": self.cash.id,
            "amount": 5000.0,
            "company_id": self.co.id,
        })
        self.assertAlmostEqual(self.cash.current_balance, 15000.0)

        self.env["dairy.treasury.transfer"].create({
            "transfer_date": date(2027, 3, 3),
            "from_treasury_id": self.cash.id,
            "to_treasury_id": self.wallet.id,
            "amount": 3000.0,
            "company_id": self.co.id,
        })
        self.assertAlmostEqual(self.cash.current_balance, 12000.0)
        self.assertAlmostEqual(self.wallet.current_balance, 5000.0)

        # Daily worker: 4 days * 250 = 1000 auto-computed!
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
        self.assertAlmostEqual(self.cash.current_balance, 11000.0)

    def test_02_farm_advance_limit_and_auto_weekly_settlement(self):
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
            self.env["dairy.financial.transaction"].create({
                "tx_date": date(2027, 3, 3),
                "tx_type": "farm_advance",
                "partner_id": farm.id,
                "treasury_id": self.cash.id,
                "amount": 800.0,
                "company_id": self.co.id,
            })  # -800 advance
            self.assertAlmostEqual(farm.dairy_farm_balance, 2200.0)

            inv = self.env["dairy.partner.invoice"].create({
                "week_id": self.week.id,
                "partner_type": "farm",
                "partner_id": farm.id,
                "company_id": self.co.id,
            })
            self.assertAlmostEqual(inv.amount, 2200.0)
