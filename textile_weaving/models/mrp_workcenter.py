from odoo import fields, models


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    max_reed_width = fields.Float(
        string='Max Reed Width (in)',
        help='Maximum fabric width (in inches) supported by this loom/machine. Leave 0 for no limit.',
    )
    max_capacity = fields.Float(
        string='Max Capacity (m)',
        help='Maximum batch or beam length (in meters) handled at one time on this work center. Leave 0 for no limit.',
    )
