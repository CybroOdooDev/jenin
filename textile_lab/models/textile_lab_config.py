# -*- coding: utf-8 -*-
from odoo import fields, models


class TextileLabConfigMixin(models.AbstractModel):
    _name = 'textile.lab.config.mixin'
    _description = 'Lab Configuration List'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)


class TextileSubstrate(models.Model):
    _name = 'textile.lab.substrate'
    _description = 'Substrate'
    _inherit = ['textile.lab.config.mixin']

    _name_uniq = models.Constraint('unique(name)', 'This substrate already exists.')


class TextileShadeDepth(models.Model):
    _name = 'textile.lab.shade.depth'
    _description = 'Shade Depth'
    _inherit = ['textile.lab.config.mixin']

    _name_uniq = models.Constraint('unique(name)', 'This shade depth already exists.')


class TextileProcessStage(models.Model):
    _name = 'textile.lab.process.stage'
    _description = 'Recipe Process Stage'
    _inherit = ['textile.lab.config.mixin']

    _name_uniq = models.Constraint('unique(name)', 'This process stage already exists.')


class TextileDyeClass(models.Model):
    _name = 'textile.lab.dye.class'
    _description = 'Dye Class'
    _inherit = ['textile.lab.config.mixin']

    _name_uniq = models.Constraint('unique(name)', 'This dye class already exists.')
