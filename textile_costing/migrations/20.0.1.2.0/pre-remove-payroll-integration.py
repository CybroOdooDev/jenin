def migrate(cr, version):
    # Exclude the obsolete inherited views before Odoo validates their parents.
    # The normal end-of-upgrade cleanup removes the obsolete view records.
    cr.execute("""
        UPDATE ir_ui_view AS view
           SET active = false
          FROM ir_model_data AS data
         WHERE data.module = 'textile_costing'
           AND data.model = 'ir.ui.view'
           AND data.name IN (
               'production_form_payroll_comparison',
               'period_form_manufacturing_payroll_cost',
               'payslip_form_manufacturing_cost'
           )
           AND view.id = data.res_id
    """)

    # The old job was loaded with noupdate and survives normal upgrade cleanup.
    cr.execute("""
        UPDATE ir_cron AS cron
           SET active = false
          FROM ir_model_data AS data
         WHERE data.module = 'textile_costing'
           AND data.model = 'ir.cron'
           AND data.name = 'ir_cron_refresh_manufacturing_payroll'
           AND cron.id = data.res_id
    """)
