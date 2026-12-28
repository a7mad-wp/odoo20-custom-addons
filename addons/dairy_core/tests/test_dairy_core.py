from datetime import date
from psycopg2 import IntegrityError
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestDairyCore(TransactionCase):
    def setUp(self):
        super().setUp()
        self.test_company = self.env["res.company"].create({"name": "Core Test Dairy Co"})
        self.operator_user = self.env["res.users"].create({
            "name": "Shift Operator",
            "login": "dairy_operator_test",
            "company_id": self.test_company.id,
            "company_ids": [(6, 0, [self.test_company.id])],
            "group_ids": [(6, 0, [self.env.ref("dairy_core.group_dairy_operator").id])],
        })
        self.accountant_user = self.env["res.users"].create({
            "name": "Dairy Accountant",
            "login": "dairy_accountant_test",
            "company_id": self.test_company.id,
            "company_ids": [(6, 0, [self.test_company.id])],
            "group_ids": [(6, 0, [self.env.ref("dairy_core.group_dairy_accountant").id])],
        })
        self.manager_user = self.env["res.users"].create({
            "name": "Dairy Manager",
            "login": "dairy_manager_test",
            "company_id": self.test_company.id,
            "company_ids": [(6, 0, [self.test_company.id])],
            "group_ids": [(6, 0, [self.env.ref("dairy_core.group_dairy_manager").id])],
        })

    def test_01_accounting_week_workflow_reopen_reason_and_overlap(self):
        week = self.env["dairy.accounting.week"].with_user(self.accountant_user).create({
            "name": "Week 1 - Jul 2027",
            "start_date": date(2027, 7, 1),
            "end_date": date(2027, 7, 7),
            "opening_buffalo_kg": 500.0,
            "opening_cow_kg": 250.0,
            "company_id": self.test_company.id,
        })
        self.assertEqual(week.state, "open")

        # Overlapping week in same company must be blocked
        with self.assertRaises(ValidationError):
            self.env["dairy.accounting.week"].create({
                "name": "Overlapping Week",
                "start_date": date(2027, 7, 5),
                "end_date": date(2027, 7, 11),
                "company_id": self.test_company.id,
            })

        week.with_user(self.accountant_user).action_submit()
        self.assertEqual(week.state, "pending")

        with self.assertRaises(UserError):
            week.with_user(self.accountant_user).action_approve_close()

        week.with_user(self.manager_user).action_approve_close()
        self.assertEqual(week.state, "closed")

        # Reopen without reason must be blocked
        with self.assertRaises(UserError):
            week.with_user(self.manager_user).action_reopen()

        week.with_user(self.manager_user).write({"reopen_reason": "Audit adjustment approved"})
        week.with_user(self.manager_user).action_reopen()
        self.assertEqual(week.state, "open")

    def test_02_accounting_week_invalid_dates(self):
        with self.assertRaises(ValidationError):
            self.env["dairy.accounting.week"].create({
                "name": "Bad Week",
                "start_date": date(2027, 8, 10),
                "end_date": date(2027, 8, 5),
                "company_id": self.test_company.id,
            })

    def test_03_shift_closure_helper_and_uniqueness(self):
        self.assertFalse(self.env["dairy.shift.closure"].is_shift_closed(date(2027, 7, 5), "morning", self.test_company.id))
        self.env["dairy.shift.closure"].create({
            "closure_date": date(2027, 7, 5),
            "shift": "morning",
            "received_buffalo_kg": 320.5,
            "company_id": self.test_company.id,
        })
        self.assertTrue(self.env["dairy.shift.closure"].is_shift_closed(date(2027, 7, 5), "morning", self.test_company.id))
        self.assertFalse(self.env["dairy.shift.closure"].is_shift_closed(date(2027, 7, 5), "evening", self.test_company.id))

        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
            with self.env.cr.savepoint():
                self.env["dairy.shift.closure"].create({
                    "closure_date": date(2027, 7, 5),
                    "shift": "morning",
                    "company_id": self.test_company.id,
                })

    def test_04_auto_price_history_farm_and_customer(self):
        farm = self.env["res.partner"].create({
            "name": "Al-Nour Farm",
            "is_dairy_farm": True,
            "dairy_buffalo_price": 30.0,
        })
        farm.write({"dairy_buffalo_price": 32.5})
        farm_hist = self.env["dairy.price.history"].search([
            ("partner_id", "=", farm.id),
            ("partner_role", "=", "farm"),
        ])
        self.assertTrue(farm_hist)
        self.assertEqual(farm_hist[0].buffalo_price, 32.5)

        cust = self.env["res.partner"].create({
            "name": "Al-Wadi Cheese Factory",
            "is_dairy_customer": True,
            "dairy_sale_cow_price": 22.0,
        })
        cust.write({"dairy_sale_cow_price": 24.0})
        cust_hist = self.env["dairy.price.history"].search([
            ("partner_id", "=", cust.id),
            ("partner_role", "=", "customer"),
        ])
        self.assertTrue(cust_hist)
        self.assertEqual(cust_hist[0].cow_price, 24.0)

    def test_05_approval_request_approve_and_reject(self):
        req1 = self.env["dairy.approval.request"].with_user(self.operator_user).create({
            "name": "Delete Receipt #10",
            "request_type": "delete_record",
            "reason": "Wrong weight entered",
            "company_id": self.test_company.id,
        })
        with self.assertRaises(UserError):
            req1.with_user(self.operator_user).action_approve()
        req1.with_user(self.manager_user).action_approve()
        self.assertEqual(req1.state, "approved")

        req2 = self.env["dairy.approval.request"].with_user(self.operator_user).create({
            "name": "Advance Over Limit #11",
            "request_type": "advance_over_limit",
            "reason": "Urgent farm advance",
            "company_id": self.test_company.id,
        })
        req2.with_user(self.manager_user).action_reject()
        self.assertEqual(req2.state, "rejected")

    def test_06_price_masking_for_operator(self):
        op_fields = self.env["res.partner"].with_user(self.operator_user).fields_get()
        acc_fields = self.env["res.partner"].with_user(self.accountant_user).fields_get()
        for secret_field in (
            "dairy_buffalo_price",
            "dairy_sale_buffalo_price",
            "dairy_credit_limit",
            "dairy_advance_limit",
            "dairy_farm_balance",
            "dairy_customer_balance",
        ):
            self.assertNotIn(secret_field, op_fields)
            self.assertIn(secret_field, acc_fields)

    def test_07_period_lock_date_blocks_locked_dates(self):
        self.test_company.dairy_lock_date = date(2027, 1, 15)
        with self.assertRaises(UserError):
            self.env["res.company"].check_dairy_period_open(date(2027, 1, 10), self.test_company)
        self.assertTrue(self.env["res.company"].check_dairy_period_open(date(2027, 1, 16), self.test_company))
