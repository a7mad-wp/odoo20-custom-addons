from datetime import date
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDairyDeliveryPhase3(TransactionCase):
    def setUp(self):
        super().setUp()
        self.co = self.env["res.company"].create({"name": "Delivery P3 Co"})
        self.week = self.env["dairy.accounting.week"].create({
            "name": "Week P3",
            "start_date": date(2027, 5, 1),
            "end_date": date(2027, 5, 7),
            "company_id": self.co.id,
        })
        self.farm = self.env["res.partner"].create({
            "name": "Farm P3",
            "is_milk_supplier": True,
            "is_dairy_farm": True,
        })
        self.customer = self.env["res.partner"].create({
            "name": "Factory P3",
            "is_milk_customer": True,
            "is_dairy_customer": True,
            "dairy_credit_limit": 2000.0,
        })
        self.operator = self.env["res.users"].create({
            "name": "Op Delivery P3",
            "login": "op_del_p3_test",
            "company_id": self.co.id,
            "company_ids": [(6, 0, [self.co.id])],
            "group_ids": [(6, 0, [self.env.ref("dairy_core.group_dairy_operator").id])],
        })
        # Seed 100 kg buffalo with 40 kg cow separated => 60 buffalo + 40 cow in tank!
        rec = self.env["dairy.milk.receipt"].create({
            "supplier_id": self.farm.id,
            "date": date(2027, 5, 2),
            "milk_type": "buffalo",
            "quantity_kg": 100.0,
            "cow_separated_kg": 40.0,
            "unit_price": 30.0,
            "company_id": self.co.id,
        })
        rec.action_confirm()

    def test_01_separation_transfers_wastage_and_tank_audit_dispatch(self):
        # Available stock must reflect 60 buffalo and 40 cow
        d_buf = self.env["dairy.milk.delivery"].create({
            "customer_id": self.customer.id,
            "date": date(2027, 5, 2),
            "milk_type": "buffalo",
            "quantity_kg": 20.0,
            "unit_price": 35.0,
            "company_id": self.co.id,
        })
        d_cow = self.env["dairy.milk.delivery"].create({
            "customer_id": self.customer.id,
            "date": date(2027, 5, 2),
            "milk_type": "cow",
            "quantity_kg": 10.0,
            "unit_price": 20.0,
            "company_id": self.co.id,
        })
        self.assertAlmostEqual(d_buf.available_qty, 60.0)
        self.assertAlmostEqual(d_cow.available_qty, 40.0)

        # Deliver 20 buffalo, transfer 15 buffalo to factory, wastage 5 buffalo => remaining = 20
        d_buf.action_deliver()
        tr = self.env["dairy.internal.transfer"].create({
            "transfer_date": date(2027, 5, 3),
            "milk_type": "buffalo",
            "sent_qty_kg": 15.0,
            "received_qty_kg": 14.5,
            "unit_cost": 30.0,
            "company_id": self.co.id,
        })
        tr.action_send()
        self.assertAlmostEqual(tr.loss_qty_kg, 0.5)

        self.env["dairy.milk.return"].create({
            "week_id": self.week.id,
            "entry_date": date(2027, 5, 3),
            "entry_type": "tank_wastage",
            "milk_type": "buffalo",
            "quantity_kg": 5.0,
            "company_id": self.co.id,
        })

        d_check = self.env["dairy.milk.delivery"].create({
            "customer_id": self.customer.id,
            "date": date(2027, 5, 4),
            "milk_type": "buffalo",
            "quantity_kg": 5.0,
            "unit_price": 35.0,
            "company_id": self.co.id,
        })
        self.assertAlmostEqual(d_check.available_qty, 20.0)

        audit = self.env["dairy.tank.audit"].create({
            "week_id": self.week.id,
            "audit_date": date(2027, 5, 7),
            "actual_buffalo_kg": 20.0,
            "actual_cow_kg": 40.0,
            "company_id": self.co.id,
        })
        audit.action_compute_expected()
        self.assertAlmostEqual(audit.expected_buffalo_kg, 20.0)

    def test_02_operator_price_masking_on_delivery_and_pont_transport(self):
        op_fields = self.env["dairy.milk.delivery"].with_user(self.operator).fields_get()
        for f in ("unit_price", "total_amount", "milk_subtotal", "transport_total"):
            self.assertNotIn(f, op_fields)

        d = self.env["dairy.milk.delivery"].create({
            "customer_id": self.customer.id,
            "date": date(2027, 5, 2),
            "milk_type": "buffalo",
            "pricing_mode": "pont",
            "pont": 6.0,
            "quantity_kg": 10.0,
            "unit_price": 5.5,
            "transport_mode": "per_kg",
            "transport_rate": 1.0,
            "company_id": self.co.id,
        })
        self.assertAlmostEqual(d.milk_subtotal, 330.0)
        self.assertAlmostEqual(d.transport_total, 10.0)
        self.assertAlmostEqual(d.total_amount, 340.0)

    def test_03_credit_limit_honours_customer_payments(self):
        # Limit is 2000. Deliver 50 kg * 35 = 1750 => passes
        d1 = self.env["dairy.milk.delivery"].create({
            "customer_id": self.customer.id,
            "date": date(2027, 5, 2),
            "milk_type": "buffalo",
            "quantity_kg": 50.0,
            "unit_price": 35.0,
            "company_id": self.co.id,
        })
        d1.action_deliver()
        self.assertAlmostEqual(self.customer.dairy_customer_balance, 1750.0)

        # Unpaid customer ordering another 400 (1750 + 400 = 2150 > 2000) => blocked!
        d2 = self.env["dairy.milk.delivery"].create({
            "customer_id": self.customer.id,
            "date": date(2027, 5, 3),
            "milk_type": "cow",
            "quantity_kg": 20.0,
            "unit_price": 20.0,
            "company_id": self.co.id,
        })
        with self.assertRaises(ValidationError):
            d2.action_deliver()

        if "dairy.financial.transaction" in self.env:
            safe = self.env["dairy.treasury.account"].create({
                "name": "P3 Safe",
                "opening_balance": 0.0,
                "company_id": self.co.id,
            })
            pay_v = self.env["dairy.financial.transaction"].create({
                "tx_date": date(2027, 5, 3),
                "tx_type": "customer_payment",
                "partner_id": self.customer.id,
                "treasury_id": safe.id,
                "amount": 1750.0,
                "company_id": self.co.id,
            })
            pay_v.action_post()
            self.assertAlmostEqual(self.customer.dairy_customer_balance, 0.0)
            # Now d2 (400 <= 2000) MUST succeed!
            d2.action_deliver()
            self.assertEqual(d2.state, "delivered")
