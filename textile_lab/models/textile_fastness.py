# -*- coding: utf-8 -*-
from odoo import api, fields, models

TESTS = [
    ('wash', 'Wash Fastness'), ('rub_dry', 'Rubbing Fastness (Dry)'), ('rub_wet', 'Rubbing Fastness (Wet)'),
    ('light', 'Light Fastness'), ('perspiration', 'Perspiration Fastness'),
    ('meta_d65', 'Metamerism: Daylight D65'), ('meta_tl84', 'Metamerism: Store Light TL84'),
    ('meta_a', 'Metamerism: Incandescent A'),
]


class TextileLabFastness(models.Model):
    _name = 'textile.lab.fastness'
    _description = 'Lab Dip Fastness / Metamerism Test'
    _order = 'dip_id, id'

    dip_id = fields.Many2one('textile.lab.dip', required=True, ondelete='cascade')
    test = fields.Selection(TESTS, required=True)
    required = fields.Boolean(default=True, help="A required test must be passed before approval.")
    required_grade = fields.Float(string='Required Grade', digits=(3, 1), help="Minimum grade (1 to 5). Not used for metamerism.")
    achieved_grade = fields.Float(string='Achieved Grade', digits=(3, 1))
    result = fields.Selection(
        [('pending', 'Pending'), ('pass', 'Passed'), ('fail', 'Failed')], default='pending', required=True,
        compute='_compute_result', store=True, readonly=False)
    attempt_id = fields.Many2one('textile.lab.dip.attempt', string='Attempt', domain="[('dip_id', '=', dip_id)]")
    remarks = fields.Char()

    @api.depends('achieved_grade', 'required_grade', 'test')
    def _compute_result(self):
        for rec in self:
            if rec.test and not rec.test.startswith('meta_') and rec.achieved_grade:
                rec.result = 'pass' if rec.achieved_grade >= rec.required_grade else 'fail'
            elif not rec.result:
                rec.result = 'pending'
