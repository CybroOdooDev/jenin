# -*- coding: utf-8 -*-
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_customer = fields.Boolean(string='Is Buyer', tracking=True)
    is_vendors = fields.Boolean(string='Is Supplier', tracking=True)
    is_agent = fields.Boolean(string='Is Agent', tracking=True)
    is_broker = fields.Boolean(string='Is Broker', tracking=True)
    is_transporter = fields.Boolean(string='Is Transporter', tracking=True)
