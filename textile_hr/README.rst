.. image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

Textile Employees and Shifts
============================

Textile Employees and Shifts plans who works which shift on which machine,
links attendance to the shift, flags approved leave that overlaps a shift, and records shift handovers and piece-rate wages for
Textile ERP on Odoo 20.

Features
--------

- **Shifts**: Define shifts with start and end times, break minutes and a time
  zone. Night shifts that run past midnight are supported, and net hours are
  computed.
- **Assign Shifts Wizard**: Assign a shift to selected employees, or to all
  active employees of the company, for one date or a date range, optionally
  Monday to Friday only. Days fully covered by approved leave are skipped, and
  so are employees who already have a shift on that date or an overlapping one.
- **Shift Roster**: One shift per employee per date with no overlapping shifts,
  the machine the employee runs, and list and calendar views.
- **Leave Conflicts**: Roster entries are flagged when approved time off covers
  part or all of the shift.
- **Shift Attendance**: Attendances can be linked to a roster entry, which must
  be for the same employee and overlap the shift.
- **Handovers and Piece-rate Wages**: Record handover notes for the next shift,
  and output quantity, unit and rate to compute piece wages in company currency.
- **Departments and Job Positions**: Department and job codes, textile flags and
  default shifts for each department.
- **Reporting**: Shift assignments by department, shift and month, and
  attendance hours per employee.

Installation
------------

1. Place ``textile_hr`` in your Odoo 20 addons path, together with
   ``textile_base``.
2. Update the Apps list in Odoo 20.
3. Install **Textile Employees and Shifts**.

No additional third-party PyPI packages are required beyond standard Odoo 20
dependencies.

Configuration
-------------

Navigate to ``Textile Management -> Configuration -> Employees and Shifts`` to
configure:

- ``Departments``: department code, head, parent and default shifts.
- ``Job Positions``: job code, department and employee type.

Navigate to ``Textile Management -> Employee -> Employees and Shifts -> Shifts``
to create shifts with their times, break and time zone.

Access follows the Textile ERP roles: Operators check in and request time off,
Supervisors plan rosters and approve leave, and Managers also manage shifts and
leave types.

Usage
-----

- **Plan Shifts**: Open a shift and click ``Assign Employees`` to create roster
  entries for a date or a date range.
- **Review the Roster**: Open ``Shift Roster`` or ``Shift Planning`` to see who
  works which shift and machine, and leave conflicts.
- **Close the Shift**: Add handover notes and piece-rate output on the roster
  entry, or open ``Shift Handovers`` and ``Piece-rate Wages``.
- **Time Off**: Request, approve and allocate leave under
  ``Textile Management -> Employee -> Time Off``.
- **Reports**: Open ``Textile Management -> Reporting -> Employees and Shifts``.

License
-------

General Public License, Version 3 (LGPL-3).
(See https://www.gnu.org/licenses/lgpl-3.0.html)

Bug Tracker
-----------

Bugs are tracked on GitHub Issues at
https://github.com/CybroOdoo/CybroAddons/issues. In case of trouble, please
check whether your issue has already been reported.

Credits
-------

Developers
~~~~~~~~~~

* Cybrosys Techno Solutions

Contacts
--------

* Mail Contact: odoo@cybrosys.com
* Website: https://www.cybrosys.com

Maintainer
----------

This module is maintained by Cybrosys Techno Solutions.
