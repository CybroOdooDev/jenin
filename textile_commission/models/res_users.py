# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    commission_plan_users_ids = fields.One2many(
        'sale.commission.plan.user', 'user_id', 'Commission plans',
    )
    filtered_commission_plan_users_ids = fields.One2many(
        'sale.commission.plan.user',
        compute='_compute_filtered_commission_plan_users_ids',
    )

    def write(self, vals):
        res = super().write(vals)
        if 'sale_team_id' in vals:
            today = fields.Date.context_today(self)
            to_create = []
            for user in self:
                existing_plans = set(user.commission_plan_users_ids.mapped('plan_id').ids)
                for plan in user.sale_team_id.commission_plan_ids:
                    if plan.id not in existing_plans and (not plan.date_to or plan.date_to >= today):
                        to_create.append({
                            'plan_id': plan.id,
                            'user_id': user.id,
                        })
            if to_create:
                self.env['sale.commission.plan.user'].create(to_create)
        return res

    @api.depends('commission_plan_users_ids')
    def _compute_filtered_commission_plan_users_ids(self):
        today = fields.Date.context_today(self)
        for user in self:
            user.filtered_commission_plan_users_ids = user.commission_plan_users_ids.filtered(
                lambda x: (not x.date_from or x.date_from <= today)
                and (not x.date_to or x.date_to >= today)
            )

