# -*- coding: utf-8 -*-
import base64
import io
from odoo import fields, models
from odoo.exceptions import UserError

try:
    import xlsxwriter
except ImportError:
    xlsxwriter = None


class WeavingReportWizard(models.TransientModel):
    _name = 'weaving.report.wizard'
    _description = 'Weaving Report Wizard'

    report_type = fields.Selection(
        [
            ('planning', 'Weaving Planning'),
            ('production', 'Weaving Production'),
        ],
        string='Report Type',
        required=True,
        default='planning',
    )
    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')
    fabric_id = fields.Many2one(
        'product.product',
        string='Fabric',
        domain="[('material_type', '=', 'greige_fabric')]",
    )
    state = fields.Selection(
        [
            ('all', 'All'),
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
        ],
        string='State',
        default='all',
        required=True,
    )
    workcenter_id = fields.Many2one('mrp.workcenter', string='Loom / Machine')
    shift = fields.Selection(
        [
            ('shift_a', 'Shift A (Morning)'),
            ('shift_b', 'Shift B (Evening)'),
            ('shift_c', 'Shift C (Night)'),
        ],
        string='Shift',
    )
    operator_id = fields.Many2one('hr.employee', string='Operator')

    def _get_planning_records(self):
        domain = []
        if self.date_from:
            domain.append(('planning_date', '>=', self.date_from))
        if self.date_to:
            domain.append(('planning_date', '<=', self.date_to))
        if self.fabric_id:
            domain.append(('fabric_id', '=', self.fabric_id.id))
        if self.state and self.state != 'all':
            domain.append(('state', '=', self.state))
        return self.env['textile.production.planning'].search(domain, order='planning_date desc, id desc')

    def _get_production_records(self):
        domain = []
        if self.date_from:
            domain.append(('date', '>=', self.date_from))
        if self.date_to:
            domain.append(('date', '<=', self.date_to))
        if self.fabric_id:
            domain.append(('fabric_id', '=', self.fabric_id.id))
        if self.state and self.state != 'all':
            domain.append(('state', '=', self.state))
        if self.workcenter_id:
            domain.append(('workcenter_id', '=', self.workcenter_id.id))
        if self.shift:
            domain.append(('shift', '=', self.shift))
        if self.operator_id:
            domain.append(('operator_id', '=', self.operator_id.id))
        return self.env['textile.weaving.shift.entry'].search(domain, order='date desc, id desc')

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('textile_weaving.action_report_weaving').report_action(self)

    def action_export_xlsx(self):
        self.ensure_one()
        if not xlsxwriter:
            raise UserError('xlsxwriter library is required to export XLSX.')

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        header_fmt = workbook.add_format({
            'bold': True, 'bg_color': '#2E5984', 'font_color': '#FFFFFF', 'border': 1
        })
        cell_fmt = workbook.add_format({'border': 1})
        num_fmt = workbook.add_format({'border': 1, 'num_format': '#,##0.00'})

        if self.report_type == 'planning':
            sheet = workbook.add_worksheet('Weaving Planning')
            headers = ['Reference', 'Planning Date', 'Fabric', 'Total Ends', 'Planned Length', 'State']
            for col, h in enumerate(headers):
                sheet.write(0, col, h, header_fmt)
            records = self._get_planning_records()
            for row, rec in enumerate(records, start=1):
                sheet.write(row, 0, rec.name or '', cell_fmt)
                sheet.write(row, 1, str(rec.planning_date or ''), cell_fmt)
                sheet.write(row, 2, rec.fabric_id.display_name or '', cell_fmt)
                sheet.write(row, 3, rec.total_ends or 0.0, num_fmt)
                sheet.write(row, 4, rec.planned_length or 0.0, num_fmt)
                sheet.write(row, 5, rec.state or '', cell_fmt)
            filename = 'weaving_planning_report.xlsx'
        else:
            sheet = workbook.add_worksheet('Weaving Production')
            headers = ['Reference', 'Date', 'Shift', 'Loom / Machine', 'Fabric', 'Produced Qty', 'Waste Qty', 'Downtime (min)', 'State']
            for col, h in enumerate(headers):
                sheet.write(0, col, h, header_fmt)
            records = self._get_production_records()
            for row, rec in enumerate(records, start=1):
                sheet.write(row, 0, rec.name or '', cell_fmt)
                sheet.write(row, 1, str(rec.date or ''), cell_fmt)
                sheet.write(row, 2, rec.shift or '', cell_fmt)
                sheet.write(row, 3, rec.workcenter_id.display_name or '', cell_fmt)
                sheet.write(row, 4, rec.fabric_id.display_name or '', cell_fmt)
                sheet.write(row, 5, rec.produced_qty or 0.0, num_fmt)
                sheet.write(row, 6, rec.waste_qty or 0.0, num_fmt)
                sheet.write(row, 7, rec.downtime_minutes or 0.0, num_fmt)
                sheet.write(row, 8, rec.state or '', cell_fmt)
            filename = 'weaving_production_report.xlsx'

        sheet.autofit()
        workbook.close()
        output.seek(0)

        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': base64.b64encode(output.read()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
