from odoo import fields, models, tools


class DairyMilkAnalysis(models.Model):
    _name = 'dairy.milk.analysis'
    _description = 'Dairy Milk In/Out & Profit Analysis'
    _auto = False
    _rec_name = 'date'

    date = fields.Date(string='Date', readonly=True)
    milk_type = fields.Selection(
        [('cow', 'Cow Milk'), ('buffalo', 'Buffalo Milk')],
        string='Milk Type',
        readonly=True,
    )
    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    in_qty = fields.Float(string='Received (kg)', readonly=True)
    out_qty = fields.Float(string='Delivered / Used (kg)', readonly=True)
    net_qty = fields.Float(string='Net Balance (kg)', readonly=True)
    purchase_amount = fields.Float(
        string='Purchase Cost', readonly=True, groups='dairy_core.group_dairy_accountant'
    )
    sale_amount = fields.Float(
        string='Sale Revenue', readonly=True, groups='dairy_core.group_dairy_accountant'
    )
    profit = fields.Float(
        string='Net Profit', readonly=True, groups='dairy_core.group_dairy_accountant'
    )

    def init(self):
        self.env.cr.execute("SELECT to_regclass('public.dairy_production_batch')")
        has_mfg_table = bool(self.env.cr.fetchone()[0])

        mfg_union = ""
        if has_mfg_table:
            mfg_union = """
                    UNION ALL
                    -- 6a. Cheese Factory raw buffalo milk consumption
                    SELECT
                        (700000000 + b.id) AS id,
                        b.production_date AS date,
                        'buffalo'::varchar AS milk_type,
                        b.company_id AS company_id,
                        0.0 AS in_qty,
                        COALESCE(b.raw_buffalo_kg, 0.0) AS out_qty,
                        0.0 AS purchase_amount,
                        0.0 AS sale_amount
                    FROM dairy_production_batch b
                    WHERE b.state = 'done' AND COALESCE(b.raw_buffalo_kg, 0.0) > 0
                    UNION ALL
                    -- 6b. Cheese Factory raw cow milk consumption
                    SELECT
                        (800000000 + b.id) AS id,
                        b.production_date AS date,
                        'cow'::varchar AS milk_type,
                        b.company_id AS company_id,
                        0.0 AS in_qty,
                        COALESCE(b.raw_cow_kg, 0.0) AS out_qty,
                        0.0 AS purchase_amount,
                        0.0 AS sale_amount
                    FROM dairy_production_batch b
                    WHERE b.state = 'done' AND COALESCE(b.raw_cow_kg, 0.0) > 0
            """

        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT
                    sub.id,
                    sub.date,
                    sub.milk_type,
                    sub.company_id,
                    sub.in_qty,
                    sub.out_qty,
                    (sub.in_qty - sub.out_qty) AS net_qty,
                    sub.purchase_amount,
                    sub.sale_amount,
                    (sub.sale_amount - sub.purchase_amount) AS profit
                FROM (
                    -- 1a. Actual Buffalo received (plus billed purchase cost on primary milk_type)
                    SELECT
                        (100000000 + r.id) AS id,
                        r.date AS date,
                        'buffalo'::varchar AS milk_type,
                        r.company_id AS company_id,
                        COALESCE(r.actual_buffalo_kg, 0.0) AS in_qty,
                        0.0 AS out_qty,
                        CASE WHEN r.milk_type = 'buffalo' THEN COALESCE(r.total_amount, 0.0) ELSE 0.0 END AS purchase_amount,
                        0.0 AS sale_amount
                    FROM dairy_milk_receipt r
                    WHERE r.state IN ('confirmed', 'paid')
                      AND (COALESCE(r.actual_buffalo_kg, 0.0) > 0 OR r.milk_type = 'buffalo')
                    UNION ALL
                    -- 1b. Actual Cow received (including cow separated from buffalo)
                    SELECT
                        (200000000 + r.id) AS id,
                        r.date AS date,
                        'cow'::varchar AS milk_type,
                        r.company_id AS company_id,
                        COALESCE(r.actual_cow_kg, 0.0) AS in_qty,
                        0.0 AS out_qty,
                        CASE WHEN r.milk_type = 'cow' THEN COALESCE(r.total_amount, 0.0) ELSE 0.0 END AS purchase_amount,
                        0.0 AS sale_amount
                    FROM dairy_milk_receipt r
                    WHERE r.state IN ('confirmed', 'paid')
                      AND (COALESCE(r.actual_cow_kg, 0.0) > 0 OR r.milk_type = 'cow')
                    UNION ALL
                    -- 2. Good customer returns back to balance (reduces net sales revenue)
                    SELECT
                        (300000000 + ret.id) AS id,
                        ret.entry_date AS date,
                        ret.milk_type AS milk_type,
                        ret.company_id AS company_id,
                        COALESCE(ret.quantity_kg, 0.0) AS in_qty,
                        0.0 AS out_qty,
                        0.0 AS purchase_amount,
                        -COALESCE(ret.credit_or_loss_amount, 0.0) AS sale_amount
                    FROM dairy_milk_return ret
                    WHERE ret.entry_type = 'customer_return_good'
                    UNION ALL
                    -- 3. Operational wastage (deducts available stock)
                    SELECT
                        (400000000 + ret.id) AS id,
                        ret.entry_date AS date,
                        ret.milk_type AS milk_type,
                        ret.company_id AS company_id,
                        0.0 AS in_qty,
                        COALESCE(ret.quantity_kg, 0.0) AS out_qty,
                        0.0 AS purchase_amount,
                        0.0 AS sale_amount
                    FROM dairy_milk_return ret
                    WHERE ret.entry_type = 'tank_wastage'
                    UNION ALL
                    -- 4. Customer deliveries
                    SELECT
                        (500000000 + d.id) AS id,
                        d.date AS date,
                        d.milk_type AS milk_type,
                        d.company_id AS company_id,
                        0.0 AS in_qty,
                        COALESCE(d.quantity_kg, 0.0) AS out_qty,
                        0.0 AS purchase_amount,
                        COALESCE(d.total_amount, 0.0) AS sale_amount
                    FROM dairy_milk_delivery d
                    WHERE d.state = 'delivered'
                    UNION ALL
                    -- 5. Internal transfers to factory
                    SELECT
                        (600000000 + t.id) AS id,
                        t.transfer_date AS date,
                        t.milk_type AS milk_type,
                        t.company_id AS company_id,
                        0.0 AS in_qty,
                        COALESCE(t.sent_qty_kg, 0.0) AS out_qty,
                        0.0 AS purchase_amount,
                        0.0 AS sale_amount
                    FROM dairy_internal_transfer t
                    WHERE t.state IN ('sent', 'received') AND t.milk_type IN ('buffalo', 'cow')
                    {mfg_union}
                ) AS sub
            )
        """)
