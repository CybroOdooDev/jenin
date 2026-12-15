# -*- coding: utf-8 -*-
from odoo import api, fields, models

from .textile_log import blocked


class TextileStandardCheck(models.TransientModel):
    _name = 'textile.standard.check'
    _description = 'Standard Check: Compare Sample with Standards'

    dip_id = fields.Many2one('textile.lab.dip', required=True, ondelete='cascade')
    sample_hex = fields.Char(related='dip_id.target_hex', string='Sample Colour')
    fabric_product_id = fields.Many2one(related='dip_id.fabric_product_id', string='Sample Fabric')
    threshold = fields.Float(string='Accepted Delta E', digits=(16, 1))
    line_ids = fields.One2many('textile.standard.check.line', 'check_id', string='Similar Standards')
    selected_line_id = fields.Many2one(
        'textile.standard.check.line', string='Compared With', domain="[('check_id', '=', id)]")
    selected_shade_id = fields.Many2one(related='selected_line_id.shade_id')
    selected_hex = fields.Char(related='selected_line_id.hex_code', string='Standard Colour')
    selected_recipe_id = fields.Many2one(related='selected_line_id.recipe_id')
    selected_fabric_id = fields.Many2one(related='selected_line_id.fabric_id')
    selected_delta_e = fields.Float(related='selected_line_id.delta_e', digits=(16, 2))
    selected_fabric_match = fields.Selection(related='selected_line_id.fabric_match')
    selected_hint = fields.Char(related='selected_line_id.hint')
    above_threshold = fields.Boolean(compute='_compute_above_threshold')

    @api.depends('selected_line_id.delta_e', 'threshold')
    def _compute_above_threshold(self):
        for check in self:
            check.above_threshold = bool(check.selected_line_id) and check.selected_line_id.delta_e > check.threshold

    @api.model
    def create_for_dip(self, dip, limit=15):
        threshold = dip._delta_e_threshold()
        rows = []
        for recipe in self.env['textile.lab.recipe'].search([('state', '=', 'approved')]):
            delta = dip._delta_e_to(recipe)
            if delta is None:
                continue
            fabric = dip._fabric_status(recipe)
            rank = 0 if fabric == 'same' else 1 if fabric == 'unknown' else 2
            rows.append((round(delta, 2), rank, recipe, fabric))
        rows.sort(key=lambda r: (r[0], r[1]))
        lines = [(0, 0, {
            'recipe_id': recipe.id, 'delta_e': delta, 'fabric_match': fabric,
            'hint': dip._standard_hint(delta, fabric, threshold),
            'is_close': fabric != 'different' and delta <= threshold,
        }) for delta, _rank, recipe, fabric in rows[:limit]]
        check = self.create({'dip_id': dip.id, 'threshold': threshold, 'line_ids': lines})
        # Pre-select a standard only when its colour code really matches (within the accepted Delta E).
        check.selected_line_id = check.line_ids.filtered(lambda l: l.delta_e <= threshold)[:1]
        return check._reopen()

    def _reopen(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._("Standard Check"),
            'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'new',
        }

    def action_matched(self):
        self.ensure_one()
        if not self.selected_line_id:
            raise blocked(self, self.env._("Select a standard to compare with first, or choose Not Matched."))
        self.dip_id.standard_recipe_id = self.selected_line_id.recipe_id
        self.dip_id.action_standard_matched()
        return {'type': 'ir.actions.act_window_close'}

    def action_not_matched(self):
        self.ensure_one()
        self.dip_id.action_standard_not_matched()
        return {'type': 'ir.actions.act_window_close'}


class TextileStandardCheckLine(models.TransientModel):
    _name = 'textile.standard.check.line'
    _description = 'Standard Check Candidate'
    _order = 'id'

    check_id = fields.Many2one('textile.standard.check', required=True, ondelete='cascade')
    recipe_id = fields.Many2one('textile.lab.recipe', required=True, string='Approved Recipe')
    shade_id = fields.Many2one(related='recipe_id.shade_id')
    hex_code = fields.Char(related='shade_id.hex_code', string='Colour')
    fabric_id = fields.Many2one(related='recipe_id.fabric_product_id', string='Recipe Fabric')
    delta_e = fields.Float(digits=(16, 2))
    fabric_match = fields.Selection(
        [('same', 'Same Fabric'), ('different', 'Different Fabric'), ('unknown', 'Unknown')], string='Fabric Check')
    hint = fields.Char(string='Suggestion')
    is_close = fields.Boolean()

    def action_compare(self):
        self.ensure_one()
        self.check_id.selected_line_id = self
        return self.check_id._reopen()
