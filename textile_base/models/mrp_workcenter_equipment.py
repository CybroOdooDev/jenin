# -*- coding: utf-8 -*-
from odoo import api, fields, models


class MrpWorkcenterEquipment(models.Model):
    _name = 'mrp.workcenter.equipment'
    _description = 'Work Center Equipment Line'
    _order = 'id'

    workcenter_id = fields.Many2one(
        'mrp.workcenter',
        string='Work Center',
        required=True,
        ondelete='cascade',
    )
    company_id = fields.Many2one(
        'res.company',
        related='workcenter_id.company_id',
        store=True,
    )
    equipment_id = fields.Many2one(
        'maintenance.equipment',
        string='Equipment',
        required=True,
        check_company=True,
    )
    asset_no = fields.Char(
        string='Asset No',
        related='equipment_id.asset_no',
        readonly=True,
    )
    category_id = fields.Many2one(
        'maintenance.equipment.category',
        string='Category',
        related='equipment_id.category_id',
        readonly=True,
    )
    model = fields.Char(
        string='Model',
        related='equipment_id.model',
        readonly=True,
    )
    serial_no = fields.Char(
        string='Serial Number',
        related='equipment_id.serial_no',
        readonly=True,
    )
    maintenance_team_id = fields.Many2one(
        'maintenance.team',
        string='Maintenance Team',
        related='equipment_id.maintenance_team_id',
        readonly=True,
    )
    technician_user_id = fields.Many2one(
        'res.users',
        string='Technician',
        related='equipment_id.technician_user_id',
        readonly=True,
    )
    next_schedule_date = fields.Date(
        string='Next Scheduled Date',
        related='equipment_id.next_schedule_date',
        readonly=True,
    )

    _unique_workcenter_equipment = models.UniqueIndex(
        '(workcenter_id, equipment_id)',
        'This equipment is already added to this work center.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.equipment_id and rec.workcenter_id:
                rec.equipment_id.workcenter_id = rec.workcenter_id
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'equipment_id' in vals or 'workcenter_id' in vals:
            for rec in self:
                if rec.equipment_id and rec.workcenter_id:
                    rec.equipment_id.workcenter_id = rec.workcenter_id
        return res

    def unlink(self):
        to_clear = [(rec.equipment_id, rec.workcenter_id) for rec in self if rec.equipment_id.workcenter_id == rec.workcenter_id]
        res = super().unlink()
        for equipment, wc in to_clear:
            if equipment.exists() and equipment.workcenter_id == wc:
                equipment.workcenter_id = False
        return res
