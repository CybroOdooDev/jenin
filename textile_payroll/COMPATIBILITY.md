# Community compatibility

Use the repository's top-level Textile add-ons directory on Odoo 20. For 19, 18, or 17, use only the matching `backports/<series>.0` add-ons directory. Each backport ships its matching Textile Base and Textile HR prerequisites as well as Textile Payroll. These folders cover the wage workflow and its dependencies. Textile Purchase is outside these backports.

| Check | 20.0 | 19.0 | 18.0 | 17.0 |
|---|---|---|---|---|
| Manifest series | 20.0.1.0.0 | 19.0.1.0.0 | 18.0.1.0.0 | 17.0.1.0.0 |
| SQL constraints | `models.Constraint` | `models.Constraint` | `_sql_constraints` | `_sql_constraints` |
| List view root | `list` | `list` | `list` | `tree` |
| Dynamic view attributes | Inline expressions | Inline expressions | Inline expressions | Inline expressions |
| ACLs and record rules | `ir.access.csv` | `ir.model.access.csv` and XML rules | `ir.model.access.csv` and XML rules | `ir.model.access.csv` and XML rules |
| Grouped roster reads | `_aggregate_by` using `_read_group` | Same API | Same API | Same API |
| Chatter | `chatter` | `chatter` | `chatter` | `oe_chatter` with followers and messages |
| Explicit ORM access checks | `check_access` | `check_access` | `check_access` | `check_access_rights` and `check_access_rule` |

The wage engine and its standalone test file are byte-identical in every folder. The module uses the ORM display-name API. The older Textile HR copies use the standard Float Time widget and company resource-calendar timezone. The 17 and 18 copies use the Attendance Officer group for the attendance menu because those versions lack the later Attendance User group XML ID.

## Verification status

For all four series, the standalone wage engine tests and manifest denylist pass. The manifests resolve against the matching local Community add-ons. Python and XML parse, and standalone list, search, and calendar views pass each series' Relax NG schema.

Database-backed verification is pending. The sandbox denied PostgreSQL socket access before Odoo could initialize its database. Run the following on each target series with its Community add-ons and matching Textile folder. Use a fresh UTF-8 PostgreSQL database and enable demo data when checking the demo workflow.

```sh
python odoo-bin --addons-path=/path/to/community/addons,/path/to/textile-addons \
  -d textile_payroll_check -i textile_payroll --test-enable \
  --test-tags /textile_payroll --stop-after-init
```

Then upgrade the installed add-ons and print both reports. The database checks cover model initialization, inherited view validation, record rules, state transitions, and report rendering.
