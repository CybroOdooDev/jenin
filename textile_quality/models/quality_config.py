# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import fields, models


class TextileQualityTeam(models.Model):
    """Quality inspection team with dashboard statistics."""

    _name = 'textile.quality.team'
    _inherit = ['mail.thread']
    _description = 'Quality Team'
    _order = 'sequence, id'

    name = fields.Char(string='Team Name', required=True, tracking=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer(string='Color Index', default=1)
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        index=True,
    )
    member_ids = fields.Many2many(
        'res.users',
        'textile_quality_team_users_rel',
        'team_id',
        'user_id',
        string='Quality Inspectors',
    )
    point_count = fields.Integer(string='Control Points', compute='_compute_dashboard_stats')
    check_todo_count = fields.Integer(string='Pending Checks', compute='_compute_dashboard_stats')
    check_fail_count = fields.Integer(string='Failed Checks', compute='_compute_dashboard_stats')
    alert_open_count = fields.Integer(string='Open Alerts', compute='_compute_dashboard_stats')

    def _compute_dashboard_stats(self):
        Point = self.env['textile.quality.point']
        Check = self.env['textile.quality.check']
        Alert = self.env['textile.quality.alert']

        point_data = {
            team.id: count
            for team, count in Point._read_group(
                [('team_id', 'in', self.ids), ('active', '=', True)],
                ['team_id'],
                ['__count'],
            )
        }
        todo_data = {
            team.id: count
            for team, count in Check._read_group(
                [('team_id', 'in', self.ids), ('quality_state', '=', 'none')],
                ['team_id'],
                ['__count'],
            )
        }
        fail_data = {
            team.id: count
            for team, count in Check._read_group(
                [('team_id', 'in', self.ids), ('quality_state', '=', 'fail')],
                ['team_id'],
                ['__count'],
            )
        }
        alert_data = {
            team.id: count
            for team, count in Alert._read_group(
                [
                    ('team_id', 'in', self.ids),
                    ('stage_id.done', '=', False),
                    ('stage_id.cancelled', '=', False),
                ],
                ['team_id'],
                ['__count'],
            )
        }
        for team in self:
            team.point_count = point_data.get(team.id, 0)
            team.check_todo_count = todo_data.get(team.id, 0)
            team.check_fail_count = fail_data.get(team.id, 0)
            team.alert_open_count = alert_data.get(team.id, 0)

    def _action_open_team_records(self, xml_id, extra_domain=None, default_key='default_team_id'):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id(xml_id)
        domain = [('team_id', '=', self.id)]
        if extra_domain:
            domain.extend(extra_domain)
        action['domain'] = domain
        action['context'] = {default_key: self.id}
        return action

    def action_view_checks_todo(self):
        """Open pending quality checks assigned to this team."""
        return self._action_open_team_records(
            'textile_quality.textile_quality_check_action',
            [('quality_state', '=', 'none')],
        )

    def action_view_checks(self):
        """Open all quality checks assigned to this team."""
        return self._action_open_team_records('textile_quality.textile_quality_check_action')

    def action_view_alerts_open(self):
        """Open unresolved quality alerts assigned to this team."""
        return self._action_open_team_records(
            'textile_quality.textile_quality_alert_action',
            [('stage_id.done', '=', False), ('stage_id.cancelled', '=', False)],
        )

    def action_view_points(self):
        """Open control points configured for this team."""
        return self._action_open_team_records('textile_quality.textile_quality_point_action')


class TextileQualityReason(models.Model):
    """Master record classifying quality failure root causes."""

    _name = 'textile.quality.reason'
    _description = 'Quality Failure Reason'
    _order = 'sequence, name'

    name = fields.Char(string='Reason', required=True, translate=True)
    code = fields.Char()
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    category = fields.Selection(
        selection=[
            ('yarn', 'Yarn'),
            ('fabric', 'Fabric / Knitting / Weaving'),
            ('dyeing', 'Dyeing / Shade'),
            ('moisture', 'Moisture / Contamination'),
            ('packaging', 'Packaging / Labeling'),
            ('other', 'Other'),
        ],
        default='fabric',
        required=True,
    )
    description = fields.Text()


class TextileQualityTag(models.Model):
    """Tag used to categorize quality alerts."""

    _name = 'textile.quality.tag'
    _description = 'Quality Tag'
    _order = 'name'

    name = fields.Char(string='Tag Name', required=True, translate=True)
    color = fields.Integer(string='Color Index', default=1)


class TextileQualityAlertStage(models.Model):
    """Workflow stage for tracking quality alert resolution."""

    _name = 'textile.quality.alert.stage'
    _description = 'Quality Alert Stage'
    _order = 'sequence, id'

    name = fields.Char(string='Stage Name', required=True, translate=True)
    sequence = fields.Integer(default=1)
    folded = fields.Boolean(string='Folded in Kanban')
    done = fields.Boolean(string='Closed / Resolved Stage')
    cancelled = fields.Boolean(string='Cancelled Stage')
