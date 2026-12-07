# -*- coding: utf-8 -*-
from datetime import date

from odoo import _, api, fields, models
from odoo.fields import Domain
from odoo.tools import SQL

from odoo.addons.resource.models.utils import filter_map_domain


class SaleCommissionReport(models.Model):
    _name = 'sale.commission.report'
    _description = 'Sales Commission Report'
    _order = 'id'
    _auto = False

    target_id = fields.Many2one('sale.commission.plan.target', 'Period', readonly=True)
    target_amount = fields.Monetary('Target Amount', readonly=True, currency_field='currency_id', aggregator='avg')
    plan_id = fields.Many2one('sale.commission.plan', 'Commission Plan', readonly=True)
    state = fields.Selection(related='plan_id.state')
    user_id = fields.Many2one('res.users', 'Sales Person', readonly=True)
    plan_user_id = fields.Many2one('sale.commission.plan.user', readonly=True)
    achieved = fields.Monetary('Achieved', readonly=True, currency_field='currency_id')
    achieved_rate = fields.Float('Target completion', readonly=True, aggregator=None)
    commission = fields.Monetary('Commission', readonly=True, currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', 'Currency', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    forecast_id = fields.Many2one('sale.commission.plan.target.forecast', 'fc')
    payment_date = fields.Date('Payment Date', readonly=True)
    forecast = fields.Monetary(
        'Forecast',
        help='Entered manually by the salesperson. No impact on commission calculation.',
        readonly=True, currency_field='currency_id',
    )
    date_from = fields.Date(related='target_id.date_from')
    date_to = fields.Date(related='target_id.date_to')
    notes = fields.Text(related='forecast_id.notes', readonly=True)

    # Read/group methods require RW cursor because _query creates a TEMPORARY VIEW.
    @api.model
    def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
        return super().web_search_read(domain, specification, offset=offset, limit=limit, order=order, count_limit=count_limit)
    web_search_read._readonly = False

    @api.model
    def formatted_read_group(self, domain, groupby=(), aggregates=(), having=(), offset=0, limit=None, order=None) -> list[dict]:
        return super().formatted_read_group(domain, groupby, aggregates, having, offset, limit, order)
    formatted_read_group._readonly = False

    @api.model
    def formatted_read_grouping_sets(self, domain, grouping_sets, aggregates=(), *, order=None):
        return super().formatted_read_grouping_sets(domain, grouping_sets, aggregates, order=order)
    formatted_read_grouping_sets._readonly = False

    @api.model
    def _search(self, domain, *args, **kwargs):
        """Extract currency conversion date from date_to filters so historic views stay stable."""
        model = self
        domain = Domain(domain)

        def _map_condition(condition):
            field_expr = condition.field_expr
            if 'date_to' in field_expr and field_expr != 'plan_id.date_to':
                return condition
            return None

        date_to_domain = filter_map_domain(domain, _map_condition)
        date_to_domain = date_to_domain.optimize_full(model)
        date_to_list = [cond.value for cond in date_to_domain.iter_conditions() if isinstance(cond.value, date)]
        if date_to_list:
            date_to = max(date_to_list)
            model = model.with_context(conversion_date=date_to.strftime('%Y-%m-%d'))
        return super(SaleCommissionReport, model)._search(domain, *args, **kwargs)

    def action_achievement_detail(self):
        self.ensure_one()
        domain = [
            ('plan_id', '=', self.plan_id.id),
            ('user_id', '=', self.user_id.id),
        ]
        target_ids = self.plan_id.target_ids.filtered(lambda t: t.payment_date == self.target_id.payment_date)
        if target_ids:
            date_from = min(target_ids.mapped('date_from'))
            date_to = max(target_ids.mapped('date_to'))
            domain = Domain.AND([
                domain,
                Domain([('date', '>=', date_from), ('date', '<=', date_to)]),
            ])
        context = {
            'active_plan_ids': self.plan_id.ids,
            'active_target_ids': target_ids.ids,
        }
        if self.plan_id.user_type == 'team':
            team_ids = self.env['crm.team'].search([('user_id', '=', self.user_id.id)])
            context['commission_team_ids'] = self.user_id.sale_team_id.ids + team_ids.ids
        else:
            if self.plan_id.target_type == 'static':
                user_ids = self.user_id.ids
            else:
                user_ids = (self.user_id | self.plan_user_id.user_ids).ids
            context['commission_user_ids'] = user_ids
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.commission.achievement.report',
            'name': _('Commission Detail: %(name)s', name=self.target_id.name),
            'views': [[self.env.ref('textile_commission.sale_achievement_report_view_list').id, 'list']],
            'context': context,
            'domain': domain,
        }

    def write(self, vals):
        if 'forecast' in vals or 'notes' in vals:
            forecast = vals.get('forecast')
            notes = vals.get('notes')
            currency_sudo = self.env.company.currency_id.sudo()
            for line in self:
                converted_forecast = (
                    currency_sudo._convert(forecast, line.sudo().plan_id.currency_id, line.sudo().plan_id.company_id)
                    if forecast else 0
                )
                if line.forecast_id:
                    if forecast is not None:
                        line.sudo().forecast_id.amount = converted_forecast
                    if notes is not None:
                        line.sudo().forecast_id.notes = notes
                else:
                    forecast_rec = self.env['sale.commission.plan.target.forecast'].sudo().create({
                        'target_id': line.target_id.id,
                        'amount': converted_forecast,
                        'plan_id': line.plan_id.id,
                        'user_id': line.user_id.id,
                        'notes': notes or False,
                    })
                    self._fields['forecast_id']._update_cache(line, forecast_rec.id)
            if forecast is not None:
                self._fields['forecast']._update_cache(self, forecast)
            if notes is not None:
                self._fields['notes']._update_cache(self, notes)
        return True

    @property
    def _table_sql(self):
        return SQL('(%s)', self._query())

    def _query(self):
        users = self.env.context.get('commission_user_ids', [])
        if users:
            users = self.env['res.users'].browse(users).exists()
        teams = self.env.context.get('commission_team_ids', [])
        if teams:
            teams = self.env['crm.team'].browse(teams).exists()
        achievement_report = self.env['sale.commission.achievement.report']
        achievement_view = achievement_report._get_report_view(users=users, teams=teams)
        if not achievement_report._is_materialized_view() and achievement_view:
            self.env.execute_query(achievement_view)
        return SQL("""
        WITH %(currency_rate)s,
        %(target_query)s,
        commission_lines AS (
            SELECT id,
                   target_id,
                   user_id,
                   team_id,
                   achieved * cr.rate AS achieved,
                   ca.currency_id,
                   plan_company_id,
                   achievement_company_id,
                   plan_id,
                   related_res_model,
                   related_res_id,
                   date,
                   partner_id
              FROM sale_commission_achievement_report_view ca
              LEFT JOIN currency_rate cr
                ON cr.company_id = ca.achievement_company_id
        ), achievement AS (
            SELECT
                ROW_NUMBER() OVER (ORDER BY era.plan_id, u.user_id, scp.company_id, era.id) AS id,
                era.id AS target_id,
                era.plan_id AS plan_id,
                u.user_id AS user_id,
                MAX(era.plan_user_id) AS plan_user_id,
                MAX(era.company_id) AS company_id,
                SUM(achieved) AS achieved,
                CASE
                    WHEN MAX(era.amount) > 0 THEN GREATEST(SUM(achieved), 0) / MAX(era.amount)
                    ELSE 0
                END AS achieved_rate,
                MAX(era.amount) AS amount,
                MAX(era.payment_date) AS payment_date,
                MAX(scpf.id) AS forecast_id,
                MAX(scpf.amount) AS forecast,
                MAX(scpf.notes) AS notes
            FROM targets era
            LEFT JOIN sale_commission_plan_user u
                   ON u.plan_id = era.plan_id
                  AND COALESCE(u.date_from, era.date_from) < era.date_to
                  AND COALESCE(u.date_to, era.date_to) > era.date_from
            LEFT JOIN commission_lines cl
                   ON cl.plan_id = era.plan_id
                  AND cl.date::date >= era.date_from
                  AND cl.date::date <= era.date_to
                  AND cl.user_id = u.user_id
            LEFT JOIN sale_commission_plan_target_forecast scpf
                   ON (scpf.target_id = era.id AND u.user_id = scpf.user_id)
            LEFT JOIN sale_commission_plan scp ON scp.id = era.plan_id
            LEFT JOIN currency_rate cr ON cr.company_id = scp.company_id
            WHERE scp.active
              AND scp.state IN ('approved', 'done')
              AND era.plan_user_id = u.id
            GROUP BY
                era.id,
                era.date_from,
                era.plan_id,
                u.user_id,
                scp.company_id,
                cr.rate
        ), target_com AS (
            SELECT
                amount * cr.rate AS before,
                target_rate AS rate_low,
                LEAD(amount) OVER (PARTITION BY plan_id ORDER BY target_rate) * cr.rate AS amount,
                LEAD(target_rate) OVER (PARTITION BY plan_id ORDER BY target_rate) AS rate_high,
                plan_id
            FROM sale_commission_plan_target_commission scpta
            JOIN sale_commission_plan scp ON scp.id = scpta.plan_id
            LEFT JOIN currency_rate cr ON cr.company_id = scp.company_id
            WHERE scp.type = 'target'
        ), achievement_target AS (
            SELECT
                MIN(a.id) AS id,
                MIN(a.target_id) AS target_id,
                a.plan_id,
                a.user_id,
                MAX(a.plan_user_id) AS plan_user_id,
                a.company_id,
                %(company_currency_id)s AS currency_id,
                MIN(a.forecast_id) AS forecast_id,
                MIN(a.payment_date) AS payment_date,
                SUM(a.achieved) AS achieved,
                CASE
                    WHEN (SUM(a.amount) > 0 AND SUM(a.achieved) > 0) THEN SUM(a.achieved) / SUM(a.amount)
                    ELSE 0
                END AS achieved_rate,
                SUM(a.amount) AS target_amount,
                SUM(a.forecast) AS forecast,
                MAX(a.notes) AS notes,
                COUNT(1) AS ct
            FROM achievement a
            LEFT JOIN currency_rate cr ON cr.company_id = a.company_id
            GROUP BY
                a.plan_id, a.user_id, a.company_id, cr.rate, a.payment_date
        )
        SELECT
            a.*,
            CASE
                WHEN tc.before IS NULL THEN a.achieved
                WHEN tc.rate_high IS NULL THEN tc.before * a.ct
                ELSE (tc.before + (tc.amount - tc.before) * (a.achieved_rate - tc.rate_low) / (tc.rate_high - tc.rate_low)) * a.ct
            END AS commission
         FROM achievement_target a
            LEFT JOIN target_com tc ON (
                tc.plan_id = a.plan_id AND
                tc.rate_low <= a.achieved_rate AND
                (tc.rate_high IS NULL OR tc.rate_high > a.achieved_rate)
            )
        """,
            currency_rate=achievement_report._get_currency_rate(),
            target_query=achievement_report._get_target_query(),
            company_currency_id=self.env.company.currency_id.id,
        )

