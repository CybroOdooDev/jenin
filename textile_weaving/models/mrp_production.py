from odoo import _, api, fields, models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    production_planning_id = fields.Many2one(
        'textile.production.planning',
        string='Production Planning',
        copy=False,
        help='Production planning record associated with this manufacturing order.',
    )
    shift_entry_ids = fields.One2many(
        'textile.weaving.shift.entry',
        'production_id',
        string='Shift Production Entries',
    )
    shift_entry_count = fields.Integer(
        string='Shift Entries',
        compute='_compute_shift_totals',
    )
    total_shift_produced_qty = fields.Float(
        string='Total Shift Produced',
        compute='_compute_shift_totals',
    )
    total_shift_waste_qty = fields.Float(
        string='Total Shift Waste',
        compute='_compute_shift_totals',
    )

    @api.depends('shift_entry_ids.produced_qty', 'shift_entry_ids.waste_qty', 'shift_entry_ids.state')
    def _compute_shift_totals(self):
        for rec in self:
            confirmed = rec.shift_entry_ids.filtered(lambda s: s.state == 'confirmed')
            rec.shift_entry_count = len(rec.shift_entry_ids)
            rec.total_shift_produced_qty = sum(confirmed.mapped('produced_qty'))
            rec.total_shift_waste_qty = sum(confirmed.mapped('waste_qty'))

    def action_view_shift_entries(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Shift Production Entries'),
            'res_model': 'textile.weaving.shift.entry',
            'view_mode': 'list,form,pivot',
            'domain': [('production_id', '=', self.id)],
            'context': {'default_production_id': self.id},
        }

    def button_mark_done(self):
        res = super().button_mark_done()
        plannings = self.filtered(
            lambda p: p.state == 'done'
            and p.production_planning_id
            and p.production_planning_id.state == 'confirmed'
        ).mapped('production_planning_id')
        done_plannings = plannings.filtered(
            lambda plan: all(
                mo.state == 'done'
                for mo in plan.production_ids.filtered(lambda m: m.state != 'cancel')
            )
        )
        if done_plannings:
            done_plannings.write({'state': 'done'})
        return res

    def action_cancel(self):
        res = super().action_cancel()
        if not self.env.context.get('skip_production_planning_cancel'):
            plannings = self.filtered(
                lambda p: p.state == 'cancel'
                and p.production_planning_id
                and p.production_planning_id.state in ('confirmed', 'waiting_material')
            ).mapped('production_planning_id')
            cancel_plannings = plannings.filtered(
                lambda plan: all(mo.state == 'cancel' for mo in plan.production_ids)
            )
            if cancel_plannings:
                cancel_plannings.write({'state': 'cancelled'})
        return res