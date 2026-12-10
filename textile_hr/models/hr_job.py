from odoo import fields, models


class HrJob(models.Model):
    _inherit = "hr.job"

    code = fields.Char(string="Job Code", copy=False, tracking=True)
    is_textile_job = fields.Boolean(string="Textile Job Position", default=False, copy=False)
