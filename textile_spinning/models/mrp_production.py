from odoo import fields, models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    spinning_plan_id = fields.Many2one(
        'textile.spinning.plan',
        string='Spinning Plan',
        copy=False,
        help='Spinning plan associated with this manufacturing order.',
    )

    def button_mark_done(self):
        res = super().button_mark_done()
        done_plans = self.filtered(
            lambda p: p.state == 'done'
            and p.spinning_plan_id
            and p.spinning_plan_id.state == 'confirmed'
        ).mapped('spinning_plan_id')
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
            if plans:
                plans.write({'state': 'cancelled'})
        return res
