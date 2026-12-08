{
    "name": "Textile Payroll",
    "version": "20.0.1.3.0",
    "summary": "Time, piece-rate, and hybrid wages for textile employees",
    "category": "Human Resources",
    "depends": ["textile_hr", "hr", "hr_attendance", "mail"],
    "data": [
        "security/ir.access.csv",
        "views/payroll_views.xml",
        "views/employee_roster_views.xml",
        "report/payroll_reports.xml",
    ],
    "demo": ["demo/payroll_demo.xml"],
    "license": "LGPL-3",
    "installable": True,
}
