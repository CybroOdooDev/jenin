from odoo import api, fields, models


class HrDepartment(models.Model):
    _inherit = "hr.department"

    code = fields.Char(string="Department Code", copy=False, tracking=True)
    is_textile_department = fields.Boolean(string="Textile Department", default=False, copy=False)
    shift_ids = fields.Many2many(
        "textile.shift",
        string="Default Shifts",
        domain="['|', ('company_id', '=', False), ('company_id', 'in', allowed_company_ids)]",
    )

    @api.model
    def _cleanup_default_hr_records(self):
        """Remove default Odoo HR departments and job positions so Textile ERP starts clean."""
        default_data = self.env["ir.model.data"].sudo().search([
            ("module", "in", ("hr", "hr_recruitment")),
            ("model", "in", ("hr.department", "hr.job")),
        ])
        for data in default_data:
            record = self.env[data.model].sudo().browse(data.res_id).exists()
            if not record:
                continue
            try:
                with self.env.cr.savepoint():
                    record.unlink()
            except Exception:
                vals = {"active": False}
                if data.model == "hr.department":
                    vals["is_textile_department"] = False
                elif data.model == "hr.job":
                    vals["is_textile_job"] = False
                record.write(vals)
