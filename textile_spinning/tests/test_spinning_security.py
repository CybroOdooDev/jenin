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
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSpinningSecurity(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.operator_group = cls.env.ref('textile_spinning.group_spinning_operator')
        cls.supervisor_group = cls.env.ref('textile_spinning.group_spinning_supervisor')
        cls.manager_group = cls.env.ref('textile_spinning.group_spinning_manager')

        cls.yarn = cls.env['product.template'].create({
            'name': 'Security Test Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
        }).product_variant_id

        cls.operator_user = cls.env['res.users'].create({
            'name': 'Spinning Operator',
            'login': 'spinning_operator_test',
            'group_ids': [(6, 0, [cls.operator_group.id])],
        })
        cls.supervisor_user = cls.env['res.users'].create({
            'name': 'Spinning Supervisor',
            'login': 'spinning_supervisor_test',
            'group_ids': [(6, 0, [cls.supervisor_group.id])],
        })
        cls.manager_user = cls.env['res.users'].create({
            'name': 'Spinning Manager',
            'login': 'spinning_manager_test',
            'group_ids': [(6, 0, [cls.manager_group.id])],
        })

    def test_01_group_hierarchy_and_textile_base_implications(self):
        """Verify 3-tier spinning hierarchy and links from textile_base roles."""
        self.assertTrue(self.supervisor_user.has_group('textile_spinning.group_spinning_operator'))
        self.assertTrue(self.manager_user.has_group('textile_spinning.group_spinning_supervisor'))
        self.assertTrue(self.manager_user.has_group('textile_spinning.group_spinning_operator'))

        base_op = self.env.ref('textile_base.group_textile_operator')
        base_sup = self.env.ref('textile_base.group_textile_supervisor')
        base_mgr = self.env.ref('textile_base.group_textile_manager')
        self.assertIn(self.operator_group, base_op.implied_ids)
        self.assertIn(self.supervisor_group, base_sup.implied_ids)
        self.assertIn(self.manager_group, base_mgr.implied_ids)

    def test_02_plan_access_rights(self):
        """Operator can read plan; Supervisor can create/write; only Manager can unlink."""
        plan_model = self.env['textile.spinning.plan']
        with self.assertRaises(AccessError):
            plan_model.with_user(self.operator_user).create({})

        plan = plan_model.with_user(self.supervisor_user).create({
            'yarn_id': self.yarn.id,
        })
        self.assertTrue(plan.with_user(self.operator_user).read(['name']))

        with self.assertRaises(AccessError):
            plan.with_user(self.supervisor_user).unlink()

        plan.with_user(self.manager_user).unlink()
        self.assertFalse(plan.exists())

    def test_03_record_rules_company_and_operator_scope(self):
        """Multi-company isolation and Operator own-record filtering on requisitions."""
        company_b = self.env['res.company'].create({'name': 'Spinning Test Company B'})
        req_model = self.env['textile.spinning.material.requisition']

        req_own = req_model.with_user(self.operator_user).create({})
        req_sup = req_model.with_user(self.supervisor_user).create({})
        req_other_co = req_model.sudo().create({'company_id': company_b.id})

        op_visible = req_model.with_user(self.operator_user).search([
            ('id', 'in', [req_own.id, req_sup.id, req_other_co.id]),
        ])
        self.assertEqual(op_visible, req_own)

        sup_visible = req_model.with_user(self.supervisor_user).search([
            ('id', 'in', [req_own.id, req_sup.id, req_other_co.id]),
        ])
        self.assertEqual(sup_visible, req_own | req_sup)
