# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

# Days added to raised_on to compute investigation deadline per severity.
_DEADLINE_DAYS = {
    'critical': 3,
    'major': 7,
    'minor': 14,
}


class TextileDeviation(models.Model):
    """Deviation — formal record of a non-conformance in textile operations."""

    _name = 'textile.deviation'
    _description = 'Textile Deviation'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'textile.capa.mixin']
    _order = 'name desc'
    _check_company_auto = True

    name = fields.Char(
        string='Deviation Number',
        default='New',
        copy=False,
        readonly=True,
        tracking=True,
        help='Auto-generated permanent reference.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    production_id = fields.Many2one(
        comodel_name='mrp.production',
        string='Manufacturing Order',
        ondelete='restrict',
        index=True,
        tracking=True,
        check_company=True,
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Transfer / Receipt',
        ondelete='restrict',
        index=True,
        tracking=True,
        check_company=True,
    )
    purchase_id = fields.Many2one(
        comodel_name='purchase.order',
        string='Purchase Order',
        ondelete='set null',
        index=True,
        tracking=True,
        check_company=True,
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Partner / Vendor',
        ondelete='set null',
        tracking=True,
        check_company=True,
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Product',
        ondelete='restrict',
        tracking=True,
        check_company=True,
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Lot / Batch',
        ondelete='restrict',
        tracking=True,
        check_company=True,
    )
    workcenter_id = fields.Many2one(
        comodel_name='mrp.workcenter',
        string='Work Center / Machine',
        ondelete='set null',
        tracking=True,
        check_company=True,
    )
    quality_check_id = fields.Many2one(
        comodel_name='textile.quality.check',
        string='Quality Check',
        ondelete='set null',
        index=True,
        check_company=True,
    )
    quality_alert_id = fields.Many2one(
        comodel_name='textile.quality.alert',
        string='Quality Alert',
        ondelete='set null',
        index=True,
        check_company=True,
    )
    source_model = fields.Char(string='Source Model', readonly=True, copy=False)
    source_res_id = fields.Integer(string='Source Record ID', readonly=True, copy=False)
    source_ref = fields.Char(string='Source Document', readonly=True, copy=False)

    stage = fields.Selection(
        selection=[
            ('incoming', 'Incoming Material / QC'),
            ('spinning', 'Spinning'),
            ('weaving', 'Weaving'),
            ('knitting', 'Knitting'),
            ('dyeing', 'Dyeing / Lab'),
            ('qc', 'Quality Control'),
            ('packaging', 'Packaging / Dispatch'),
        ],
        string='Process Stage',
        required=True,
        default='qc',
        tracking=True,
    )
    classification = fields.Selection(
        selection=[
            ('critical', 'Critical'),
            ('major', 'Major'),
            ('minor', 'Minor'),
        ],
        string='Classification',
        required=True,
        default='major',
        tracking=True,
        help='Severity of the deviation; sets the investigation deadline (3 / 7 / 14 days).',
    )
    root_cause_category = fields.Selection(
        selection=[
            ('human', 'Human'),
            ('equipment', 'Equipment'),
            ('material', 'Material'),
            ('method', 'Method'),
            ('environment', 'Environment'),
        ],
        string='Root Cause Category (5M)',
        tracking=True,
    )
    reason_id = fields.Many2one(
        comodel_name='textile.quality.reason',
        string='Failure Reason',
        tracking=True,
    )
    description = fields.Text(
        string='Description',
        required=True,
    )
    root_cause = fields.Text(
        string='Root Cause',
        tracking=True,
        help='Root cause identified by the investigation (5-Why / Ishikawa). '
             'CAPAs raised from this deviation inherit it unless overridden.',
    )
    immediate_action = fields.Text(
        string='Immediate Action Taken',
    )
    status = fields.Selection(
        selection=[
            ('open', 'Open'),
            ('under_investigation', 'Under Investigation'),
            ('closed', 'Closed'),
        ],
        string='Status',
        default='open',
        required=True,
        copy=False,
        tracking=True,
        index=True,
    )
    raised_by = fields.Many2one(
        comodel_name='res.users',
        string='Raised By',
        default=lambda self: self.env.user,
        readonly=True,
        tracking=True,
    )
    raised_on = fields.Datetime(
        string='Raised On',
        default=fields.Datetime.now,
        readonly=True,
        tracking=True,
    )
    deadline_date = fields.Date(
        string='Investigation Deadline',
        compute='_compute_deadline',
        store=True,
        tracking=True,
        help='Raised On + 3 / 7 / 14 days for Critical / Major / Minor.',
    )
    disposition = fields.Selection(
        selection=[
            ('release', 'Release'),
            ('rework', 'Rework / Re-process'),
            ('return', 'Return to Vendor'),
            ('reject', 'Reject'),
        ],
        string='Disposition',
        copy=False,
        tracking=True,
        help='Final decision on the affected material or batch — required before closing.',
    )
    closed_by = fields.Many2one(
        comodel_name='res.users',
        string='Closed By',
        copy=False,
        readonly=True,
        tracking=True,
    )
    closed_on = fields.Datetime(
        string='Closed On',
        copy=False,
        readonly=True,
        tracking=True,
    )

    capa_ids = fields.One2many(
        comodel_name='textile.capa',
        inverse_name='deviation_id',
        string='CAPAs',
    )
    capa_count = fields.Integer(
        string='CAPA Count',
        compute='_compute_capa_stats',
    )
    preventive_capa_count = fields.Integer(
        string='Preventive CAPAs',
        compute='_compute_capa_stats',
    )
    all_capas_closed = fields.Boolean(
        string='All CAPAs Closed',
        compute='_compute_capa_stats',
    )
    has_waste_module = fields.Boolean(
        string='Waste Module Installed',
        compute='_compute_has_waste_module',
    )

    def _compute_has_waste_module(self):
        installed = 'textile.waste' in self.env
        for rec in self:
            rec.has_waste_module = installed

    @api.depends('capa_ids', 'capa_ids.status', 'capa_ids.capa_type')
    def _compute_capa_stats(self):
        for rec in self:
            capas = rec.capa_ids
            rec.capa_count = len(capas)
            rec.preventive_capa_count = len(capas.filtered(lambda c: c.capa_type == 'preventive'))
            rec.all_capas_closed = bool(capas) and all(c.status == 'closed' for c in capas)

    @api.depends('raised_on', 'classification')
    def _compute_deadline(self):
        for rec in self:
            if rec.raised_on and rec.classification:
                days = _DEADLINE_DAYS.get(rec.classification, 7)
                rec.deadline_date = (rec.raised_on + timedelta(days=days)).date()
            else:
                rec.deadline_date = False

    def _textile_scope_product(self):
        """Return product.template watched by preventive CAPAs raised from this deviation."""
        self.ensure_one()
        product = self.product_id or self.production_id.product_id or self.lot_id.product_id
        return product.product_tmpl_id if product else self.env['product.template']

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = Sequence.next_by_code('textile.deviation') or 'New'
            if vals.get('picking_id') and not vals.get('purchase_id'):
                picking = self.env['stock.picking'].browse(vals['picking_id'])
                if picking.purchase_id:
                    vals['purchase_id'] = picking.purchase_id.id
                if not vals.get('partner_id') and picking.partner_id:
                    vals['partner_id'] = picking.partner_id.id
            if vals.get('production_id') and not vals.get('product_id'):
                mo = self.env['mrp.production'].browse(vals['production_id'])
                if mo.product_id:
                    vals['product_id'] = mo.product_id.id
        return super().create(vals_list)

    def write(self, vals):
        if 'name' in vals:
            for rec in self:
                if rec.name and rec.name != 'New':
                    raise UserError(self.env._(
                        'The deviation number "%s" is permanent and cannot be edited.', rec.name
                    ))
        return super().write(vals)

    def action_investigate(self):
        """Move deviation to Under Investigation and auto-raise one Corrective CAPA."""
        self._check_qc_manager(self.env._('Only a Quality Manager can start a deviation investigation.'))
        for rec in self:
            if rec.status != 'open':
                raise UserError(self.env._('Only Open deviations can be moved to Under Investigation.'))
            rec.status = 'under_investigation'
            rec.message_post(body=self.env._(
                'Deviation moved to Under Investigation by %s.', self.env.user.display_name
            ))
            if not rec.capa_ids:
                self.env['textile.capa'].sudo().create({
                    'deviation_id': rec.id,
                    'capa_type': 'corrective',
                    'assigned_to': self.env.user.id,
                    'due_date': rec.deadline_date,
                    'company_id': rec.company_id.id,
                })
                rec.message_post(body=self.env._(
                    'Corrective CAPA auto-raised from deviation %s.', rec.name
                ))

    def action_close(self):
        """Close the deviation once disposition is set and all linked CAPAs are closed."""
        self._check_qc_manager(self.env._('Only a Quality Manager can close a deviation.'))
        for rec in self:
            if rec.status != 'under_investigation':
                raise UserError(self.env._('Only deviations Under Investigation can be closed.'))
            if not rec.disposition:
                raise UserError(self.env._(
                    'Set a Disposition before closing deviation %s.', rec.name
                ))
            if not rec.capa_ids:
                raise UserError(self.env._(
                    'At least one CAPA must be raised before closing deviation %s.', rec.name
                ))
            open_capas = rec.capa_ids.filtered(lambda c: c.status != 'closed')
            if open_capas:
                raise UserError(self.env._(
                    'All CAPAs must be closed before closing deviation %(deviation)s. '
                    'Open CAPAs: %(capas)s',
                    deviation=rec.name,
                    capas=', '.join(open_capas.mapped('name')),
                ))
            rec.write({
                'status': 'closed',
                'closed_by': self.env.user.id,
                'closed_on': fields.Datetime.now(),
            })
            if rec.disposition == 'release' and rec.lot_id:
                rec.lot_id.sudo().action_approve_lot()
            elif rec.disposition == 'reject':
                rec._textile_dispose_rejected_lot()

            disposition_label = dict(rec._fields['disposition'].selection).get(
                rec.disposition, rec.disposition
            )
            rec.message_post(body=self.env._(
                'Deviation closed by %(user)s. Disposition: %(disposition)s.',
                user=self.env.user.display_name,
                disposition=disposition_label,
            ))

    def _textile_dispose_rejected_lot(self):
        """Mark rejected lot and segregate available stock when a Rejected Location is configured."""
        self.ensure_one()
        lot = self.lot_id
        if not lot:
            return
        lot.sudo().action_reject_lot()
        company = lot.company_id or self.company_id or self.env.company
        dest = company.textile_rejected_location_id
        if not dest:
            self.message_post(body=self.env._(
                'Deviation closed as Rejected, but no Rejected Material Location is '
                'configured, so lot %s was not moved. Set one under '
                'Settings > Textile Management > Quality & Logistics.',
                lot.name,
            ))
            return
        moved = lot.sudo()._textile_create_disposition_transfer(
            dest,
            origin=self.env._('Deviation %s Rejection (%s)', self.name, lot.name),
        )
        if moved:
            self.message_post(body=self.env._(
                'Lot %(lot)s moved to the Rejected location %(location)s.',
                lot=lot.name,
                location=dest.complete_name,
            ))

    def action_record_waste(self):
        """Open a pre-filled Waste Record form from this Deviation / rejected lot."""
        self.ensure_one()
        if 'textile.waste' not in self.env:
            raise UserError(self.env._('Install Textile Waste Management (textile_waste) to record waste.'))
        company = self.company_id or self.env.company
        rejected_loc = company.textile_rejected_location_id
        product = self.product_id or self.production_id.product_id or self.lot_id.product_id
        waste_type = 'disposal' if self.disposition == 'reject' else 'saleable'
        return {
            'name': self.env._('Record Waste'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.waste',
            'view_mode': 'form',
            'context': {
                'default_company_id': company.id,
                'default_stage': self.stage if self.stage in ('incoming', 'spinning', 'weaving', 'knitting', 'dyeing', 'qc') else 'qc',
                'default_product_id': product.id if product else False,
                'default_source_product_id': product.id if product else False,
                'default_lot_id': self.lot_id.id if self.lot_id else False,
                'default_production_id': self.production_id.id if self.production_id else False,
                'default_picking_id': self.picking_id.id if self.picking_id else False,
                'default_workcenter_id': self.workcenter_id.id if self.workcenter_id else False,
                'default_waste_type': waste_type,
                'default_source_location_id': rejected_loc.id if rejected_loc and self.disposition == 'reject' else False,
                'default_source_model': 'textile.deviation',
                'default_source_res_id': self.id,
                'default_source_ref': self.name,
            },
        }

    @api.model
    def _assert_no_open_deviations_capas(self, domain, target_label):
        """Raise UserError when open deviations or open CAPAs exist for ``domain``."""
        open_devs = self.sudo().search(domain + [('status', '!=', 'closed')])
        if open_devs:
            raise UserError(self.env._(
                'Cannot proceed on %(target)s — there are open Deviations:\n%(devs)s',
                target=target_label,
                devs=', '.join(open_devs.mapped('name')),
            ))
        capa_domain = [('deviation_id.' + leaf[0], leaf[1], leaf[2]) for leaf in domain if isinstance(leaf, (tuple, list))]
        if capa_domain:
            open_capas = self.env['textile.capa'].sudo().search(capa_domain + [('status', '!=', 'closed')])
            if open_capas:
                raise UserError(self.env._(
                    'Cannot proceed on %(target)s — there are open CAPAs:\n%(capas)s',
                    target=target_label,
                    capas=', '.join(open_capas.mapped('name')),
                ))

