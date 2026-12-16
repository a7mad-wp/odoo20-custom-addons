from odoo import models

class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        result = super().session_info()
        user_name = self.env.user.name
        db_name = self.env.cr.dbname
        return result
