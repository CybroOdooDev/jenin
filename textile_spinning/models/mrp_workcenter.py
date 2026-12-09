from odoo import fields, models


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    spinning_stage = fields.Selection([
        ('blow_room', 'Blow Room'),
        ('carding', 'Carding'),
        ('draw_frame', 'Draw Frame'),
        ('combing', 'Combing'),
        ('roving', 'Simplex / Roving'),
        ('ring_spinning', 'Ring Frame'),
        ('winding', 'Winding / Autoconer'),
    ], string='Spinning Stage',
        help='Spinning process stage handled by this machine/work center.')

    spindle_count = fields.Integer(
        string='Spindles / Drums',
        help='Number of spindles or winding drums on this machine.',
    )

    spinning_max_capacity = fields.Float(
        string='Spinning Max Capacity (kg)',
        help='Maximum yarn/fiber batch capacity (kg) for this machine.',
    )
