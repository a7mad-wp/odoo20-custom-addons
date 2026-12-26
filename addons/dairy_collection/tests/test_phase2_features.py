from datetime import date
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDairyCollectionPhase2(TransactionCase):
    def setUp(self):
        super().setUp()
        self.co = self.env["res.company"].create({"name": "Collection Test Co"})
        self.week = self.env["dairy.accounting.week"].create({
            "name": "Week Phase 2",
            "start_date": date(2027, 6, 1),
            "end_date": date(2027, 6, 7),
            "opening_buffalo_kg": 100.0,
            "opening_cow_kg": 50.0,
            "company_id": self.co.id,
        })
        self.farm = self.env["res.partner"].create({
            "name": "Farm Pont Test",
            "is_milk_supplier": True,
            "is_dairy_farm": True,
            "dairy_buffalo_price": 31.0,
            "dairy_buffalo_pont_price": 5.0,
        })
        self.operator = self.env["res.users"].create({
            "name": "Op Phase 2",
            "login": "op_phase2_test",
            "company_id": self.co.id,
            "company_ids": [(6, 0, [self.co.id])],
            "group_ids": [(6, 0, [self.env.ref("dairy_core.group_dairy_operator").id])],
        })
        self.accountant = self.env["res.users"].create({
            "name": "Acc Phase 2",
            "login": "acc_phase2_test",
            "company_id": self.co.id,
            "company_ids": [(6, 0, [self.co.id])],
            "group_ids": [(6, 0, [
                self.env.ref("dairy_core.group_dairy_accountant").id,
                self.env.ref("dairy_collection.group_dairy_manager").id,
            ])],
        })
        self.manager = self.env["res.users"].create({
            "name": "Mgr Phase 2",
            "login": "mgr_phase2_test",
            "company_id": self.co.id,
            "company_ids": [(6, 0, [self.co.id])],
            "group_ids": [(6, 0, [self.env.ref("dairy_core.group_dairy_manager").id])],
        })

    def test_01_pont_pricing_cow_separation_and_auto_week(self):
        # Omit week_id -> must auto-assign self.week by date!
        rec = self.env["dairy.milk.receipt"].create({
            "supplier_id": self.farm.id,
            "date": date(2027, 6, 2),
            "shift": "morning",
            "milk_type": "buffalo",
            "pricing_mode": "pont",
            "quantity_kg": 100.0,
            "cow_separated_kg": 20.0,
            "fat_percentage": 6.5,
            "unit_price": 5.0,
            "company_id": self.co.id,
        })
        self.assertEqual(rec.week_id, self.week)
        self.assertAlmostEqual(rec.total_amount, 3250.0)
        self.assertAlmostEqual(rec.actual_buffalo_kg, 80.0)
        self.assertAlmostEqual(rec.actual_cow_kg, 20.0)

    def test_02_operator_price_masking_onchange_and_server_pricing(self):
        # 1. Operator cannot see price fields on dairy.milk.receipt
        op_fields = self.env["dairy.milk.receipt"].with_user(self.operator).fields_get()
        self.assertNotIn("unit_price", op_fields)
        self.assertNotIn("total_amount", op_fields)

        # 2. Operator onchange does NOT raise AccessError
        draft_new = self.env["dairy.milk.receipt"].with_user(self.operator).new({
            "supplier_id": self.farm.id,
            "milk_type": "buffalo",
            "company_id": self.co.id,
        })
        draft_new._onchange_supplier_id()

        # 3. Operator creates receipt without unit_price -> server fills 31.0 via sudo!
        op_rec = self.env["dairy.milk.receipt"].with_user(self.operator).create({
            "supplier_id": self.farm.id,
            "date": date(2027, 6, 2),
            "shift": "morning",
            "milk_type": "buffalo",
            "quantity_kg": 50.0,
            "company_id": self.co.id,
        })
        self.assertAlmostEqual(op_rec.sudo().unit_price, 31.0)
        self.assertAlmostEqual(op_rec.sudo().total_amount, 1550.0)

    def test_03_shift_closure_auto_totals_and_blocks_operator_receipt_and_return(self):
        r = self.env["dairy.milk.receipt"].create({
            "supplier_id": self.farm.id,
            "date": date(2027, 6, 3),
            "shift": "evening",
            "milk_type": "buffalo",
            "quantity_kg": 75.0,
            "cow_separated_kg": 15.0,
            "unit_price": 30.0,
            "company_id": self.co.id,
        })
        r.action_confirm()

        closure = self.env["dairy.shift.closure"].create({
            "closure_date": date(2027, 6, 3),
            "shift": "evening",
            "company_id": self.co.id,
        })
        self.assertEqual(closure.week_id, self.week)
        self.assertAlmostEqual(closure.received_buffalo_kg, 60.0)
        self.assertAlmostEqual(closure.received_cow_kg, 15.0)

        with self.assertRaises(UserError):
            self.env["dairy.milk.receipt"].with_user(self.operator).create({
                "supplier_id": self.farm.id,
                "date": date(2027, 6, 3),
                "shift": "evening",
                "milk_type": "buffalo",
                "quantity_kg": 50.0,
                "company_id": self.co.id,
            })

        with self.assertRaises(UserError):
            self.env["dairy.milk.return"].with_user(self.operator).create({
                "week_id": self.week.id,
                "entry_date": date(2027, 6, 3),
                "shift": "evening",
                "entry_type": "tank_wastage",
                "milk_type": "buffalo",
                "quantity_kg": 5.0,
                "company_id": self.co.id,
            })

        # Out-of-week return date must fail
        with self.assertRaises(ValidationError):
            self.env["dairy.milk.return"].create({
                "week_id": self.week.id,
                "entry_date": date(2027, 6, 25),
                "entry_type": "tank_wastage",
                "milk_type": "buffalo",
                "quantity_kg": 5.0,
                "company_id": self.co.id,
            })

    def test_04_confirmed_only_tank_audit_and_approval_gated_delete(self):
        r = self.env["dairy.milk.receipt"].create({
            "week_id": self.week.id,
            "supplier_id": self.farm.id,
            "date": date(2027, 6, 2),
            "shift": "morning",
            "milk_type": "buffalo",
            "quantity_kg": 200.0,
            "unit_price": 30.0,
            "company_id": self.co.id,
        })
        r.action_confirm()

        # Draft receipt must NOT inflate tank audit
        self.env["dairy.milk.receipt"].create({
            "week_id": self.week.id,
            "supplier_id": self.farm.id,
            "date": date(2027, 6, 2),
            "shift": "morning",
            "milk_type": "buffalo",
            "quantity_kg": 999.0,
            "unit_price": 30.0,
            "company_id": self.co.id,
        })

        self.env["dairy.milk.return"].create({
            "week_id": self.week.id,
            "entry_date": date(2027, 6, 3),
            "entry_type": "customer_return_good",
            "milk_type": "buffalo",
            "quantity_kg": 10.0,
            "unit_price": 30.0,
            "company_id": self.co.id,
        })
        self.env["dairy.milk.return"].create({
            "week_id": self.week.id,
            "entry_date": date(2027, 6, 3),
            "entry_type": "tank_wastage",
            "milk_type": "buffalo",
            "quantity_kg": 5.0,
            "unit_price": 30.0,
            "company_id": self.co.id,
        })

        audit = self.env["dairy.tank.audit"].create({
            "week_id": self.week.id,
            "audit_date": date(2027, 6, 7),
            "actual_buffalo_kg": 300.0,
            "actual_cow_kg": 50.0,
            "company_id": self.co.id,
        })
        audit.action_compute_expected()
        self.assertAlmostEqual(audit.expected_buffalo_kg, 305.0)
        self.assertAlmostEqual(audit.variance_buffalo_kg, -5.0)
        self.assertAlmostEqual(audit.variance_buffalo_value, -150.0)

        # Deleting confirmed receipt without approval request must fail for non-manager
        with self.assertRaises(UserError):
            r.with_user(self.accountant).unlink()

        req = self.env["dairy.approval.request"].with_user(self.accountant).create({
            "name": "Approve Delete",
            "request_type": "delete_record",
            "res_model": "dairy.milk.receipt",
            "res_id": r.id,
            "reason": "Duplicate scale entry",
            "company_id": self.co.id,
        })
        req.with_user(self.manager).action_approve()
        r.with_user(self.accountant).unlink()
