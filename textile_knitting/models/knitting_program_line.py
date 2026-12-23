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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_round, sql


class KnittingProgramLine(models.Model):
    _name = 'knitting.program.line'
    _description = 'Knitting Programme Yarn Requirement'

    program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        required=True,
        ondelete='cascade',
    )
    yarn_product_id = fields.Many2one(
        'product.product',
        string='Yarn',
        required=True,
        domain="[('material_type', '=', 'yarn')]",
    )
    yarn_count = fields.Char(string='Yarn Count / Spec')
    yarn_pct = fields.Float(
        string='Yarn Mix (%)',
        default=100.0,
        help='Weight percentage share of this yarn in the knitted fabric (0-100%).',
    )
    net_yarn_qty = fields.Float(
        compute='_compute_net_yarn_qty',
        store=True,
        help='Theoretical yarn quantity before adding Expected Wastage %.',
    )
    required_qty = fields.Float(
        string='Required Quantity',
        required=True,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='Unit of Measure',
        required=True,
    )
    preferred_lot_id = fields.Many2one(
        'stock.lot',
        domain="[('product_id', '=', yarn_product_id)]",
    )

    available_qty = fields.Float(
        related='yarn_product_id.qty_available',
        readonly=True,
    )
    shortage_qty = fields.Float(
        compute='_compute_shortage_qty',
    )

    def _auto_init(self):
        yarn_pct_exists = sql.column_exists(self.env.cr, self._table, 'yarn_pct')
        res = super()._auto_init()
        if not yarn_pct_exists:
            # Backfill legacy multi-line programmes proportionally instead of setting every line to 100%.
            self.env.cr.execute("""
                UPDATE knitting_program_line AS l
                SET yarn_pct = CASE
                    WHEN totals.line_count > 1 AND totals.total_qty > 0 THEN
                        TRUNC((l.required_qty / totals.total_qty * 100.0)::numeric, 2)::double precision
                    WHEN totals.line_count > 1 THEN
                        TRUNC((100.0 / totals.line_count)::numeric, 2)::double precision
                    ELSE 100.0
                END
                FROM (
                    SELECT program_id, COUNT(*) AS line_count, SUM(COALESCE(required_qty, 0)) AS total_qty
                    FROM knitting_program_line
                    GROUP BY program_id
                ) AS totals
                WHERE l.program_id = totals.program_id
            """)
        return res

    def _compute_line_net_qty(self, fabric_weight_kg=None):
        """Return theoretical net yarn quantity converted into this line's UoM."""
        self.ensure_one()
        if fabric_weight_kg is None:
            fabric_weight_kg = self.program_id._compute_fabric_weight_kg() if self.program_id else 0.0
        if fabric_weight_kg <= 0 or self.yarn_pct <= 0 or not self.uom_id:
            return 0.0

        kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        if not kg_uom or not self.uom_id._has_common_reference(kg_uom):
            return 0.0

        net_kg = fabric_weight_kg * (self.yarn_pct / 100.0)
        net_qty = kg_uom._compute_quantity(net_kg, self.uom_id, round=False)
        return self.uom_id.round(net_qty)

    def _get_gross_required_qty(self, net_qty):
        """Return required yarn quantity including expected wastage allowance."""
        self.ensure_one()
        wastage_pct = self.program_id.expected_wastage_pct if self.program_id else 0.0
        gross_qty = net_qty * (1.0 + ((wastage_pct or 0.0) / 100.0))
        if self.uom_id:
            return self.uom_id.round(gross_qty)
        return float_round(gross_qty, precision_digits=4)

    def _update_qty_from_program_specs(self):
        for line in self:
            net_qty = line._compute_line_net_qty()
            line.net_yarn_qty = net_qty
            if net_qty > 0:
                line.required_qty = line._get_gross_required_qty(net_qty)

    @api.depends(
        'yarn_pct',
        'uom_id',
        'program_id.estimated_fabric_weight',
        'program_id.planned_qty',
        'program_id.uom_id',
        'program_id.target_gsm',
        'program_id.target_width',
        'program_id.fabric_form',
    )
    def _compute_net_yarn_qty(self):
        for line in self:
            line.net_yarn_qty = line._compute_line_net_qty()

    @api.depends('required_qty', 'available_qty')
    def _compute_shortage_qty(self):
        for line in self:
            diff = line.required_qty - line.available_qty
            line.shortage_qty = diff if diff > 0 else 0.0

    @api.constrains('yarn_pct')
    def _check_yarn_pct(self):
        for line in self:
            if line.yarn_pct < 0 or line.yarn_pct > 100:
                raise ValidationError(self.env._('Yarn Mix % must be between 0% and 100%.'))

    @api.constrains('required_qty')
    def _check_required_qty(self):
        for line in self:
            if line.required_qty <= 0:
                raise ValidationError(self.env._(
                    'Yarn required quantity must be greater than zero for %s.'
                ) % (line.yarn_product_id.display_name or self.env._('selected yarn')))

    @api.constrains('yarn_product_id', 'uom_id')
    def _check_uom_compatibility(self):
        for line in self:
            if (
                line.yarn_product_id
                and line.uom_id
                and not line.uom_id._has_common_reference(line.yarn_product_id.uom_id)
            ):
                raise ValidationError(self.env._(
                    'Unit of Measure "%(uom)s" is incompatible with yarn "%(yarn)s" (%(yarn_uom)s).',
                    uom=line.uom_id.name,
                    yarn=line.yarn_product_id.display_name,
                    yarn_uom=line.yarn_product_id.uom_id.name,
                ))

    def _non_weight_uom_warning(self):
        self.ensure_one()
        kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        fabric_weight = self.program_id._compute_fabric_weight_kg() if self.program_id else 0.0
        if (
            fabric_weight > 0
            and self.uom_id
            and kg_uom
            and not self.uom_id._has_common_reference(kg_uom)
        ):
            return {
                'warning': {
                    'title': self.env._('Manual Yarn Quantity Needed'),
                    'message': self.env._(
                        'Yarn "%(yarn)s" uses Unit of Measure "%(uom)s", which cannot be auto-converted from kg. '
                        'Change the yarn product UoM to kg/g for weight-based calculation, '
                        'or enter Required Quantity manually.',
                        yarn=self.yarn_product_id.display_name or self.env._('selected yarn'),
                        uom=self.uom_id.name,
                    ),
                }
            }
        return None

    @api.onchange('yarn_product_id')
    def _onchange_yarn_product_id(self):
        if self.yarn_product_id:
            self.yarn_count = self.yarn_product_id.material_spec
            self.uom_id = self.yarn_product_id.uom_id
            self._update_qty_from_program_specs()
            return self._non_weight_uom_warning()

    @api.onchange('yarn_pct', 'uom_id')
    def _onchange_yarn_pct_uom(self):
        self._update_qty_from_program_specs()
        return self._non_weight_uom_warning()
