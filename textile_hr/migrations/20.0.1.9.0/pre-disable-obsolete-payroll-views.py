from odoo.modules.module import get_manifest


def migrate(cr, version):
    if get_manifest('textile_payroll'):
        return

    # Deleted add-on files leave inherited views in existing databases.
    cr.execute("""
        UPDATE ir_ui_view AS view
           SET active = false
          FROM ir_model_data AS data
         WHERE data.module = 'textile_payroll'
           AND data.model = 'ir.ui.view'
           AND data.name IN (
               'employee_wage_profile',
               'department_wage_type',
               'textile_department_wage_type',
               'roster_wage_form',
               'roster_wage_list',
               'piece_wage_payroll_lock'
           )
           AND view.id = data.res_id
    """)
