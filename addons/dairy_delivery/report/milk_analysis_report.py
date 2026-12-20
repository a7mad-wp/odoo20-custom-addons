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
    out_qty = fields.Float(string='Delivered (kg)', readonly=True)
    net_qty = fields.Float(string='Net Stock (kg)', readonly=True)
    purchase_amount = fields.Float(string='Purchase Cost', readonly=True)
    sale_amount = fields.Float(string='Sale Revenue', readonly=True)
    profit = fields.Float(string='Net Profit', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT
                    ROW_NUMBER() OVER () AS id,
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
                    SELECT
                        r.date AS date,
                        r.milk_type AS milk_type,
                        r.company_id AS company_id,
                        r.quantity_kg AS in_qty,
                        0.0 AS out_qty,
                        r.total_amount AS purchase_amount,
                        0.0 AS sale_amount
                    FROM dairy_milk_receipt r
                    WHERE r.state IN ('confirmed', 'paid')
                    UNION ALL
                    SELECT
                        d.date AS date,
                        d.milk_type AS milk_type,
                        d.company_id AS company_id,
                        0.0 AS in_qty,
                        d.quantity_kg AS out_qty,
                        0.0 AS purchase_amount,
                        d.total_amount AS sale_amount
                    FROM dairy_milk_delivery d
                    WHERE d.state = 'delivered'
                ) AS sub
            )
        """)
