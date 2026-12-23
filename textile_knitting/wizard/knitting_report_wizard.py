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
import io

import xlsxwriter

from odoo import fields, models


class KnittingReportWizard(models.TransientModel):
    _name = 'knitting.report.wizard'
    _description = 'Knitting Report Wizard'

    report_type = fields.Selection(
        selection=[
            ('program', 'Knitting Programme'),
            ('production', 'Knitting Production'),
            ('production_log', 'Production Logs'),
            ('machine_break', 'Machine Breaks'),
            ('material_requisition', 'Material Requisitions'),
        ],
        default='production',
        required=True,
    )
    date_from = fields.Date()
    date_to = fields.Date()
    machine_ids = fields.Many2many(
        'mrp.workcenter',
        string='Knitting Machines',
        domain="[('is_knitting_machine', '=', True)]",
    )

    def _get_report_title(self):
        self.ensure_one()
        return dict(self._fields['report_type'].selection).get(self.report_type, self.env._('Knitting Report'))

    def _get_report_lines(self):
        """Return rows for the legacy program/production templates and generic exports."""
        self.ensure_one()
        return self._get_report_payload()['rows']

    def _get_report_payload(self):
        """Return structured title, columns, rows, and totals for PDF & XLSX rendering."""
        self.ensure_one()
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
            columns = [
                {'key': 'reference', 'label': self.env._('Reference'), 'type': 'text'},
                {'key': 'date', 'label': self.env._('Date'), 'type': 'text'},
                {'key': 'machine', 'label': self.env._('Machine'), 'type': 'text'},
                {'key': 'product', 'label': self.env._('Product'), 'type': 'text'},
                {'key': 'planned_qty', 'label': self.env._('Planned Qty'), 'type': 'float', 'sum': True},
                {'key': 'produced_qty', 'label': self.env._('Produced Qty'), 'type': 'float', 'sum': True},
                {'key': 'state', 'label': self.env._('Status'), 'type': 'text'},
            ]
            rows = [{
                'reference': rec.name or '',
                'date': str(rec.date or ''),
                'machine': rec.machine_id.name or '',
                'product': rec.product_id.display_name or '',
                'planned_qty': rec.planned_qty or 0.0,
                'produced_qty': rec.produced_qty or 0.0,
                'state': state_labels.get(rec.state, rec.state or ''),
            } for rec in records]
        elif self.report_type == 'production':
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
            columns = [
                {'key': 'reference', 'label': self.env._('Reference'), 'type': 'text'},
                {'key': 'date', 'label': self.env._('Date'), 'type': 'text'},
                {'key': 'machine', 'label': self.env._('Machine'), 'type': 'text'},
                {'key': 'product', 'label': self.env._('Product'), 'type': 'text'},
                {'key': 'planned_qty', 'label': self.env._('Planned Qty'), 'type': 'float', 'sum': True},
                {'key': 'produced_qty', 'label': self.env._('Produced Qty'), 'type': 'float', 'sum': True},
                {'key': 'state', 'label': self.env._('Status'), 'type': 'text'},
            ]
            rows = [{
                'reference': rec.name or '',
                'date': rec.date_start.strftime('%Y-%m-%d') if rec.date_start else '',
                'machine': rec.knitting_machine_id.name or '',
                'product': rec.product_id.display_name or '',
                'planned_qty': rec.product_qty or 0.0,
                'produced_qty': rec.qty_producing or 0.0,
                'state': state_labels.get(rec.state, rec.state or ''),
            } for rec in records]
        elif self.report_type == 'production_log':
            domain = []
            if self.date_from:
                domain.append(('start_time', '>=', fields.Datetime.to_datetime(self.date_from)))
            if self.date_to:
                domain.append(('start_time', '<=', fields.Datetime.to_datetime(f'{self.date_to} 23:59:59')))
            if self.machine_ids:
                domain.append(('machine_id', 'in', self.machine_ids.ids))
            records = self.env['knitting.production.log'].search(domain, order='start_time desc, id desc')
            state_labels = dict(self.env['knitting.production.log']._fields['state']._description_selection(self.env))
            columns = [
                {'key': 'order', 'label': self.env._('Knitting Order'), 'type': 'text'},
                {'key': 'date', 'label': self.env._('Start Date'), 'type': 'text'},
                {'key': 'machine', 'label': self.env._('Machine'), 'type': 'text'},
                {'key': 'operator', 'label': self.env._('Operator'), 'type': 'text'},
                {'key': 'product', 'label': self.env._('Product'), 'type': 'text'},
                {'key': 'produced_qty', 'label': self.env._('Produced Qty'), 'type': 'float', 'sum': True},
                {'key': 'waste_qty', 'label': self.env._('Waste Qty'), 'type': 'float', 'sum': True},
                {'key': 'duration_hours', 'label': self.env._('Duration (Hrs)'), 'type': 'float', 'sum': True},
                {'key': 'state', 'label': self.env._('Status'), 'type': 'text'},
            ]
            rows = [{
                'order': rec.production_id.name or '',
                'date': rec.start_time.strftime('%Y-%m-%d %H:%M') if rec.start_time else '',
                'machine': rec.machine_id.name or '',
                'operator': rec.operator_id.name or '',
                'product': rec.product_id.display_name or '',
                'produced_qty': rec.produced_qty or 0.0,
                'waste_qty': rec.waste_qty or 0.0,
                'duration_hours': rec.duration_hours or 0.0,
                'state': state_labels.get(rec.state, rec.state or ''),
            } for rec in records]
        elif self.report_type == 'machine_break':
            domain = []
            if self.date_from:
                domain.append(('start_time', '>=', fields.Datetime.to_datetime(self.date_from)))
            if self.date_to:
                domain.append(('start_time', '<=', fields.Datetime.to_datetime(f'{self.date_to} 23:59:59')))
            if self.machine_ids:
                domain.append(('machine_id', 'in', self.machine_ids.ids))
            records = self.env['knitting.machine.break'].search(domain, order='start_time desc, id desc')
            columns = [
                {'key': 'order', 'label': self.env._('Knitting Order'), 'type': 'text'},
                {'key': 'start_time', 'label': self.env._('Start Time'), 'type': 'text'},
                {'key': 'machine', 'label': self.env._('Machine'), 'type': 'text'},
                {'key': 'operator', 'label': self.env._('Operator'), 'type': 'text'},
                {'key': 'reason', 'label': self.env._('Break Reason'), 'type': 'text'},
                {'key': 'duration_minutes', 'label': self.env._('Duration (Min)'), 'type': 'float', 'sum': True},
                {'key': 'remarks', 'label': self.env._('Remarks'), 'type': 'text'},
            ]
            rows = [{
                'order': rec.production_id.name or '',
                'start_time': rec.start_time.strftime('%Y-%m-%d %H:%M') if rec.start_time else '',
                'machine': rec.machine_id.name or '',
                'operator': rec.operator_id.name or '',
                'reason': rec.reason_id.name or '',
                'duration_minutes': rec.duration_minutes or 0.0,
                'remarks': rec.remarks or '',
            } for rec in records]
        else:
            domain = []
            if self.date_from:
                domain.append(('request_date', '>=', self.date_from))
            if self.date_to:
                domain.append(('request_date', '<=', self.date_to))
            records = self.env['knitting.material.requisition'].search(domain, order='request_date desc, id desc')
            state_labels = dict(
                self.env['knitting.material.requisition']._fields['state']._description_selection(self.env)
            )
            columns = [
                {'key': 'reference', 'label': self.env._('Requisition No.'), 'type': 'text'},
                {'key': 'request_date', 'label': self.env._('Request Date'), 'type': 'text'},
                {'key': 'required_date', 'label': self.env._('Required Date'), 'type': 'text'},
                {'key': 'program', 'label': self.env._('Programme'), 'type': 'text'},
                {'key': 'requested_by', 'label': self.env._('Requested By'), 'type': 'text'},
                {'key': 'picking', 'label': self.env._('Material Transfer'), 'type': 'text'},
                {'key': 'state', 'label': self.env._('Status'), 'type': 'text'},
            ]
            rows = [{
                'reference': rec.name or '',
                'request_date': str(rec.request_date or ''),
                'required_date': str(rec.required_date or ''),
                'program': rec.program_id.name or '',
                'requested_by': rec.requested_by.name or '',
                'picking': rec.picking_id.name or '',
                'state': state_labels.get(rec.state, rec.state or ''),
            } for rec in records]

        totals = {
            col['key']: sum(row[col['key']] for row in rows)
            for col in columns
            if col.get('sum')
        }
        return {
            'title': self._get_report_title(),
            'columns': columns,
            'rows': rows,
            'totals': totals,
        }

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('textile_knitting.action_report_knitting_summary').report_action(self)

    def action_print_xlsx(self):
        self.ensure_one()
        payload = self._get_report_payload()
        columns = payload['columns']
        rows = payload['rows']
        totals = payload['totals']

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet(payload['title'][:31])

        header_fmt = workbook.add_format({'bold': True, 'bg_color': '#F6EBF0', 'border': 1})
        text_fmt = workbook.add_format({'border': 1})
        num_fmt = workbook.add_format({'border': 1, 'num_format': '#,##0.00'})
        total_fmt = workbook.add_format({'bold': True, 'border': 1, 'num_format': '#,##0.00', 'bg_color': '#F2F2F2'})

        for col_idx, col in enumerate(columns):
            sheet.write(0, col_idx, col['label'], header_fmt)
            sheet.set_column(col_idx, col_idx, 18)

        for row_idx, line in enumerate(rows, start=1):
            for col_idx, col in enumerate(columns):
                val = line[col['key']]
                fmt = num_fmt if col['type'] == 'float' else text_fmt
                sheet.write(row_idx, col_idx, val, fmt)

        if totals:
            total_row = len(rows) + 1
            first_sum_idx = next(idx for idx, col in enumerate(columns) if col.get('sum'))
            if first_sum_idx > 0:
                sheet.write(total_row, first_sum_idx - 1, self.env._('Total'), header_fmt)
            for col_idx, col in enumerate(columns):
                if col.get('sum'):
                    sheet.write(total_row, col_idx, totals[col['key']], total_fmt)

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
