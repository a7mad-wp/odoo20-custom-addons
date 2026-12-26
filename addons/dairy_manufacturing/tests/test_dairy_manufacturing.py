from datetime import date
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDairyManufacturing(TransactionCase):
    def setUp(self):
        super().setUp()
        self.co = self.env["res.company"].create({"name": "Mfg Test Co"})
        self.week = self.env["dairy.accounting.week"].create({
            "name": "Mfg Week",
            "start_date": date(2027, 4, 1),
            "end_date": date(2027, 4, 7),
            "company_id": self.co.id,
        })
        self.farm = self.env["res.partner"].create({"name": "Mfg Farm", "is_dairy_farm": True, "is_milk_supplier": True})
        r_buf = self.env["dairy.milk.receipt"].create({
            "week_id": self.week.id,
            "supplier_id": self.farm.id,
            "date": date(2027, 4, 2),
            "milk_type": "buffalo",
            "quantity_kg": 150.0,
            "unit_price": 25.0,
            "company_id": self.co.id,
        })
        r_cow = self.env["dairy.milk.receipt"].create({
            "week_id": self.week.id,
            "supplier_id": self.farm.id,
            "date": date(2027, 4, 2),
            "milk_type": "cow",
            "quantity_kg": 150.0,
            "unit_price": 15.0,
            "company_id": self.co.id,
        })
        r_buf.action_confirm()
        r_cow.action_confirm()

        self.cheese = self.env["dairy.inventory.item"].create({
            "code": "CHS-01",
            "name": "White Cheese",
            "category": "finished_good",
            "default_sale_price": 160.0,
            "min_stock_qty": 10.0,
            "company_id": self.co.id,
        })
        self.customer = self.env["res.partner"].create({
            "name": "Trader A",
            "is_dairy_customer": True,
        })

    def test_01_production_batch_auto_milk_cost_tank_deduction_and_sale_cogs(self):
        # 100 kg buf (@25 = 2500) + 100 kg cow (@15 = 1500) => auto milk_cost_total = 4000!
        batch = self.env["dairy.production.batch"].create({
            "production_date": date(2027, 4, 4),
            "output_item_id": self.cheese.id,
            "raw_buffalo_kg": 100.0,
            "raw_cow_kg": 100.0,
            "other_materials_cost": 200.0,
            "labor_overhead_cost": 200.0,
            "produced_qty": 40.0,
            "company_id": self.co.id,
        })
        self.assertEqual(batch.week_id, self.week)
        self.assertAlmostEqual(batch.milk_cost_total, 4000.0)
        self.assertAlmostEqual(batch.yield_pct, 20.0)
        self.assertAlmostEqual(batch.unit_cost, 110.0)
        batch.action_confirm()
        self.assertEqual(batch.state, "done")
        self.assertAlmostEqual(self.cheese.current_stock, 40.0)
        self.assertAlmostEqual(self.cheese.avg_unit_cost, 110.0)

        # Tank buffalo remaining = 150 - 100 = 50 kg -> trying to consume 80 kg must fail!
        over_batch = self.env["dairy.production.batch"].create({
            "production_date": date(2027, 4, 5),
            "output_item_id": self.cheese.id,
            "raw_buffalo_kg": 80.0,
            "produced_qty": 15.0,
            "company_id": self.co.id,
        })
        with self.assertRaises(ValidationError):
            over_batch.action_confirm()

        sale = self.env["dairy.product.sale"].create({
            "sale_date": date(2027, 4, 5),
            "customer_id": self.customer.id,
            "item_id": self.cheese.id,
            "quantity": 10.0,
            "unit_price": 160.0,
            "company_id": self.co.id,
        })
        sale.action_confirm()
        self.assertAlmostEqual(sale.cogs_amount, 1100.0)
        self.assertAlmostEqual(sale.gross_profit, 500.0)
        self.assertAlmostEqual(self.cheese.current_stock, 30.0)
