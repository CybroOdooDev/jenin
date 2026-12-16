# -*- coding: utf-8 -*-
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestWeavingSecurity(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.operator_group = cls.env.ref('textile_weaving.group_weaving_operator')
        cls.supervisor_group = cls.env.ref('textile_weaving.group_weaving_supervisor')
        cls.manager_group = cls.env.ref('textile_weaving.group_weaving_manager')

        cls.operator_user = cls.env['res.users'].create({
            'name': 'Weaving Operator',
            'login': 'weaving_operator_test',
            'group_ids': [(6, 0, [cls.operator_group.id])],
        })
        cls.supervisor_user = cls.env['res.users'].create({
            'name': 'Weaving Supervisor',
            'login': 'weaving_supervisor_test',
            'group_ids': [(6, 0, [cls.supervisor_group.id])],
        })
        cls.manager_user = cls.env['res.users'].create({
            'name': 'Weaving Manager',
            'login': 'weaving_manager_test',
            'group_ids': [(6, 0, [cls.manager_group.id])],
        })

    def test_01_group_hierarchy_and_textile_base_implications(self):
        """Verify 3-tier weaving hierarchy and links from textile_base roles."""
        self.assertTrue(self.supervisor_user.has_group('textile_weaving.group_weaving_operator'))
        self.assertTrue(self.manager_user.has_group('textile_weaving.group_weaving_supervisor'))
        self.assertTrue(self.manager_user.has_group('textile_weaving.group_weaving_operator'))

        base_op = self.env.ref('textile_base.group_textile_operator')
        base_sup = self.env.ref('textile_base.group_textile_supervisor')
        base_mgr = self.env.ref('textile_base.group_textile_manager')
        self.assertIn(self.operator_group, base_op.implied_ids)
        self.assertIn(self.supervisor_group, base_sup.implied_ids)
        self.assertIn(self.manager_group, base_mgr.implied_ids)

    def test_02_planning_access_rights(self):
        """Operator can read planning; Supervisor can create/write; only Manager can unlink."""
        planning_model = self.env['textile.production.planning']
        with self.assertRaises(AccessError):
            planning_model.with_user(self.operator_user).create({})

        planning = planning_model.with_user(self.supervisor_user).create({})
        self.assertTrue(planning.with_user(self.operator_user).read(['name']))

        with self.assertRaises(AccessError):
            planning.with_user(self.supervisor_user).unlink()

        planning.with_user(self.manager_user).unlink()
        self.assertFalse(planning.exists())

    def test_03_record_rules_company_and_operator_scope(self):
        """Multi-company isolation and Operator own-record filtering on requisitions."""
        company_b = self.env['res.company'].create({'name': 'Weaving Test Company B'})
        req_model = self.env['textile.material.requisition']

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
