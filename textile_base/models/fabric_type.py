# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TextileFabricType(models.Model):
    _name = 'textile.fabric.type'
    _description = 'Fabric Type'
    _order = 'name'

    name = fields.Char(
        string='Fabric Type',
        required=True,
        help='Name of the fabric type (e.g., Cotton, Polyester).',
    )
    code = fields.Char(
        string='Code',
        help='Short code identifying the fabric type.',
    )
    description = fields.Text(
        string='Description',
        help='Additional details about this fabric type.',
    )
    active = fields.Boolean(
        string='Active',
        default=True,
        help='Uncheck to archive this fabric type without deleting it.',
    )

    @api.constrains('name')
    def _check_unique_name(self):
        for record in self:
            if not record.name:
                continue
            duplicate = self.search([
                ('id', '!=', record.id),
                ('name', '=ilike', record.name.strip()),
            ], limit=1)
            if duplicate:
                raise ValidationError(
                    _("Fabric type '%s' already exists.") % record.name
                )
