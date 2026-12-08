# -*- coding: utf-8 -*-
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class TextileDyeBatchCorrection(models.Model):
    _name = 'textile.dye.batch.correction'
    _description = 'Dye Batch Correction'
    _order = 'date desc, id desc'

    batch_id = fields.Many2one('textile.dye.batch', required=True, ondelete='cascade')
    date = fields.Date(default=fields.Date.context_today, required=True)
    correction_type = fields.Selection(
        [('addition', 'Shade Addition (same bath)'), ('redye', 'Strip and Redye')],
        required=True, default='addition')
    reason = fields.Char(required=True)
    line_ids = fields.One2many('textile.dye.batch.correction.line', 'correction_id', string='Additions')

    @api.model_create_multi
    def create(self, vals_list):
        corrections = super().create(vals_list)
        for correction in corrections:
            correction._apply()
        return corrections

    def _apply(self):
        """Apply the correction to the batch and its manufacturing order when it is recorded."""
        self.ensure_one()
        batch = self.batch_id
        if batch.state not in ('confirmed', 'dyeing') or not batch.production_id:
            raise UserError(self.env._("Corrections can only be recorded on a confirmed or running batch."))
        production = batch.production_id
        if production.state in ('done', 'cancel'):
            raise UserError(self.env._("The manufacturing order %s is already closed.", production.name))
        if self.correction_type == 'addition':
            if not self.line_ids:
                raise UserError(self.env._("Add the materials used for the shade addition."))
            kg = self.env.ref('uom.product_uom_kgm')
            moves = self.env['stock.move']
            for line in self.line_ids:
                uom = line.product_id.uom_id
                qty = kg._compute_quantity(line.quantity, uom) if kg._has_common_reference(uom) else line.quantity
                moves |= self.env['stock.move'].create(
                    production._get_move_raw_values(line.product_id, qty, uom))
            moves._action_confirm()._action_assign()
        else:
            batch.state = 'dyeing'
        batch.message_post(body=self.env._(
            "Correction recorded (%(type)s): %(reason)s", type=dict(self._fields['correction_type'].selection)[self.correction_type],
            reason=self.reason))


class TextileDyeBatchCorrectionLine(models.Model):
    _name = 'textile.dye.batch.correction.line'
    _description = 'Dye Batch Correction Material'

    correction_id = fields.Many2one('textile.dye.batch.correction', required=True, ondelete='cascade')
    product_id = fields.Many2one(
        'product.product', string='Material', required=True, domain="[('is_material', '=', True)]")
    quantity = fields.Float(string='Quantity (kg)', digits=(16, 4), required=True)
