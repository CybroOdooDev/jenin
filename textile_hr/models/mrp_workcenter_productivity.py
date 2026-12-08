from odoo import fields, models


class MrpWorkcenterProductivity(models.Model):
    _inherit = "mrp.workcenter.productivity"

    textile_operator_id = fields.Many2one(
        "hr.employee",
        string="Textile Operator",
        check_company=True,
        index="btree_not_null",
        help="Employee who performed this work. Textile rosters and payroll credit this employee for the logged time.",
    )
