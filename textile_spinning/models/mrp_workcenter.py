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
