from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    production_type = fields.Selection(
        selection=[
            ('standard', 'Standard Manufacturing'),
            ('knitting', 'Knitting Order'),
        ],
        string='Production Type',
        default='standard',
        required=True,
        tracking=True,
    )
    knitting_program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        readonly=True,
        copy=False,
        tracking=True,
    )
    knitting_machine_id = fields.Many2one(
        'mrp.workcenter',
        string='Knitting Machine',
        tracking=True,
    )
    operator_id = fields.Many2one(
        'hr.employee',
        string='Operator',
        tracking=True,
    )

    def action_confirm(self):
        res = super().action_confirm()
        for mo in self:
            if mo.production_type == 'knitting' and mo.knitting_program_id:
                if mo.knitting_program_id.state == 'confirmed':
                    mo.knitting_program_id.state = 'in_progress'
        return res

    # def action_start_knitting(self):
    #     """Start knitting execution and move linked programme to In Progress."""
    #     for mo in self:
    #         if mo.production_type != 'knitting':
    #             continue
    #         if mo.state == 'draft':
    #             mo.action_confirm()
    #         if mo.knitting_program_id and mo.knitting_program_id.state == 'confirmed':
    #             mo.knitting_program_id.state = 'in_progress'

    def button_mark_done(self):
        res = super().button_mark_done()
        for mo in self:
            if mo.production_type == 'knitting' and mo.knitting_program_id:
                program = mo.knitting_program_id
                all_done = all(p.state == 'done' for p in program.production_ids)
                if all_done:
                    program.state = 'done'
        return res