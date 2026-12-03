from odoo import fields, models


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    is_knitting_machine = fields.Boolean(
        string='Is Knitting Machine',
        default=False,
        tracking=True,
    )
    knitting_type = fields.Selection(
        selection=[
            ('weft', 'Weft Knitting'),
            ('warp', 'Warp Knitting'),
        ],
        string='Knitting Type',
        default='weft',
        tracking=True,
    )
    machine_gauge = fields.Char(string='Gauge / Needles')
    machine_diameter = fields.Char(string='Cylinder Diameter')
