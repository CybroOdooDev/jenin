{
    "name": "Textile Employees and Shifts",
    "version": "20.0.1.8.0",
    "summary": "Employee directory, shift rosters, attendance, handovers and time off",
    "category": "Human Resources",
    "depends": ["textile_base", "hr_skills", "hr_attendance", "hr_holidays", "maintenance", "mrp", "web"],
    "data": [
        "security/textile_hr_security.xml",
        "security/ir.access.csv",
        "data/textile_hr_data.xml",
        "views/shift_assignment_wizard_views.xml",
        "views/textile_shift_views.xml",
        "views/hr_department_job_views.xml",
        "views/mrp_workorder_views.xml",
        "views/textile_hr_menus.xml",
        "views/textile_time_off_menus.xml",
        "views/textile_hr_reporting_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "textile_hr/static/src/fields/shift_clock_field.js",
        ],
    },
    "license": "LGPL-3",
    "installable": True,
}
