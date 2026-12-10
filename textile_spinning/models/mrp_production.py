from odoo import _, api, fields, models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    spinning_plan_id = fields.Many2one(
        'textile.spinning.plan',
        string='Spinning Plan',
        copy=False,
        help='Spinning plan associated with this manufacturing order.',
    )
    spinning_shift_entry_ids = fields.One2many(
        'textile.spinning.shift.entry',
        'production_id',
        string='Spinning Shift Entries',
    )
    spinning_shift_entry_count = fields.Integer(
        string='Shift Entries',
        compute='_compute_spinning_shift_totals',
    )
    total_spinning_shift_produced_qty = fields.Float(
        string='Total Shift Produced',
        compute='_compute_spinning_shift_totals',
    )
    total_spinning_shift_waste_qty = fields.Float(
        string='Total Shift Waste',
        compute='_compute_spinning_shift_totals',
    )

    @api.depends(
        'spinning_shift_entry_ids.produced_qty',
        'spinning_shift_entry_ids.waste_qty',
        'spinning_shift_entry_ids.state',
    )
    def _compute_spinning_shift_totals(self):
        for rec in self:
            confirmed = rec.spinning_shift_entry_ids.filtered(lambda s: s.state == 'confirmed')
            rec.spinning_shift_entry_count = len(rec.spinning_shift_entry_ids)
            rec.total_spinning_shift_produced_qty = sum(confirmed.mapped('produced_qty'))
            rec.total_spinning_shift_waste_qty = sum(confirmed.mapped('waste_qty'))

    def action_view_spinning_shift_entries(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Shift Production Entries'),
            'res_model': 'textile.spinning.shift.entry',
            'view_mode': 'list,form,pivot',
            'domain': [('production_id', '=', self.id)],
            'context': {'default_production_id': self.id},
        }

    def button_mark_done(self):
        res = super().button_mark_done()
        plans = self.filtered(
            lambda p: p.state == 'done'
            and p.spinning_plan_id
            and p.spinning_plan_id.state == 'confirmed'
        ).mapped('spinning_plan_id')
        done_plans = plans.filtered(
            lambda plan: all(
                mo.state == 'done'
                for mo in plan.production_ids.filtered(lambda m: m.state != 'cancel')
            )
        )
        if done_plans:
            done_plans.write({'state': 'done'})
        return res

    def action_cancel(self):
        res = super().action_cancel()
        if not self.env.context.get('skip_spinning_plan_cancel'):
            plans = self.filtered(
                lambda p: p.state == 'cancel'
                and p.spinning_plan_id
                and p.spinning_plan_id.state in ('confirmed', 'waiting_material')
            ).mapped('spinning_plan_id')
            cancel_plans = plans.filtered(
                lambda plan: all(mo.state == 'cancel' for mo in plan.production_ids)
            )
            if cancel_plans:
                cancel_plans.write({'state': 'cancelled'})
        return res
