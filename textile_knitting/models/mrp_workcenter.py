from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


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
    batch_capacity = fields.Float(
        string='Batch Capacity',
        default=0.0,
        help='Default batch size per Knitting Order when this machine is selected (0 = no automatic split).',
    )
    is_batch_assignment_enabled = fields.Boolean(
        compute='_compute_is_batch_assignment_enabled',
    )

    def _compute_is_batch_assignment_enabled(self):
        enabled = self.env['ir.config_parameter'].sudo().get_bool('textile_knitting.enable_batch_assignment')
        for wc in self:
            wc.is_batch_assignment_enabled = enabled

    @api.constrains('batch_capacity')
    def _check_batch_capacity(self):
        for wc in self:
            if wc.batch_capacity < 0:
                raise ValidationError(_('Batch capacity cannot be negative.'))
