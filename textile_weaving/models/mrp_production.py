from odoo import fields, models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    warp_planning_id = fields.Many2one(
        'textile.warp.planning',
        string='Warp Planning',
        copy=False,
        help='Warp planning record associated with this manufacturing order.',
    )

    def button_mark_done(self):
        res = super().button_mark_done()
        done_plannings = self.filtered(
            lambda p: p.state == 'done'
            and p.warp_planning_id
            and p.warp_planning_id.state == 'confirmed'
        ).mapped('warp_planning_id')
        if done_plannings:
            done_plannings.write({'state': 'done'})
        return res

    def action_cancel(self):
        res = super().action_cancel()
        if not self.env.context.get('skip_warp_planning_cancel'):
            plannings = self.filtered(
                lambda p: p.state == 'cancel'
                and p.warp_planning_id
                and p.warp_planning_id.state in ('confirmed', 'waiting_material')
            ).mapped('warp_planning_id')
            if plannings:
                plannings.write({'state': 'cancelled'})
        return res