import base64
import io

import xlsxwriter

from odoo import fields, models


class KnittingReportWizard(models.TransientModel):
    _name = 'knitting.report.wizard'
    _description = 'Knitting Report Wizard'

    report_type = fields.Selection(
        selection=[
            ('program', 'Knitting Program'),
            ('production', 'Knitting Production'),
        ],
        string='Report Type',
        default='production',
        required=True,
    )
    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')
    machine_ids = fields.Many2many(
        'mrp.workcenter',
        string='Knitting Machines',
        domain="[('is_knitting_machine', '=', True)]",
    )

    def _get_report_lines(self):
        self.ensure_one()
        lines = []
        if self.report_type == 'program':
            domain = [('machine_id.is_knitting_machine', '=', True)]
            if self.date_from:
                domain.append(('date', '>=', self.date_from))
            if self.date_to:
                domain.append(('date', '<=', self.date_to))
            if self.machine_ids:
                domain.append(('machine_id', 'in', self.machine_ids.ids))
            records = self.env['knitting.program'].search(domain, order='date desc, id desc')
            state_labels = dict(self.env['knitting.program']._fields['state']._description_selection(self.env))
            for rec in records:
                lines.append({
                    'reference': rec.name or '',
                    'date': str(rec.date or ''),
                    'machine': rec.machine_id.name or '',
                    'product': rec.product_id.display_name or '',
                    'planned_qty': rec.planned_qty,
                    'produced_qty': rec.produced_qty,
                    'state': state_labels.get(rec.state, rec.state or ''),
                })
        else:
            domain = [
                ('production_type', '=', 'knitting'),
                ('knitting_machine_id.is_knitting_machine', '=', True),
            ]
            if self.date_from:
                domain.append(('date_start', '>=', fields.Datetime.to_datetime(self.date_from)))
            if self.date_to:
                domain.append(('date_start', '<=', fields.Datetime.to_datetime(f'{self.date_to} 23:59:59')))
            if self.machine_ids:
                domain.append(('knitting_machine_id', 'in', self.machine_ids.ids))
            records = self.env['mrp.production'].search(domain, order='date_start desc, id desc')
            state_labels = dict(self.env['mrp.production']._fields['state']._description_selection(self.env))
            for rec in records:
                lines.append({
                    'reference': rec.name or '',
                    'date': rec.date_start.strftime('%Y-%m-%d') if rec.date_start else '',
                    'machine': rec.knitting_machine_id.name or '',
                    'product': rec.product_id.display_name or '',
                    'planned_qty': rec.product_qty,
                    'produced_qty': rec.qty_producing,
                    'state': state_labels.get(rec.state, rec.state or ''),
                })
        return lines

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('textile_knitting.action_report_knitting_summary').report_action(self)

    def action_print_xlsx(self):
        self.ensure_one()
        lines = self._get_report_lines()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Knitting Report')

        header_fmt = workbook.add_format({'bold': True, 'bg_color': '#D9E1F2', 'border': 1})
        text_fmt = workbook.add_format({'border': 1})
        num_fmt = workbook.add_format({'border': 1, 'num_format': '#,##0.00'})
        total_fmt = workbook.add_format({'bold': True, 'border': 1, 'num_format': '#,##0.00', 'bg_color': '#F2F2F2'})

        headers = ['Reference', 'Date', 'Machine', 'Product', 'Planned Qty', 'Produced Qty', 'Status']
        for col, h in enumerate(headers):
            sheet.write(0, col, h, header_fmt)
            sheet.set_column(col, col, 18)

        row = 1
        total_planned = 0.0
        total_produced = 0.0
        for line in lines:
            sheet.write(row, 0, line['reference'], text_fmt)
            sheet.write(row, 1, line['date'], text_fmt)
            sheet.write(row, 2, line['machine'], text_fmt)
            sheet.write(row, 3, line['product'], text_fmt)
            sheet.write(row, 4, line['planned_qty'], num_fmt)
            sheet.write(row, 5, line['produced_qty'], num_fmt)
            sheet.write(row, 6, line['state'], text_fmt)
            total_planned += line['planned_qty']
            total_produced += line['produced_qty']
            row += 1

        sheet.write(row, 3, 'Total', header_fmt)
        sheet.write(row, 4, total_planned, total_fmt)
        sheet.write(row, 5, total_produced, total_fmt)
        workbook.close()
        output.seek(0)

        filename = f'knitting_{self.report_type}_report.xlsx'
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'raw': output.read(),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
