# Textile Payroll

Stage 1 for Odoo Community. Install Textile Payroll and open **Textile Management → Payroll** as an HR officer or manager.

1. Open **Wage Profiles**, or use **Wage Profile** on the employee form. Select an effective date and wage type. A department can suggest a wage type. The employee's profile can override it.
2. Create daily assignments in **Employees and Shifts → Shift Roster**. Kiosk and imported attendance link automatically when exactly one roster matches. Use **Link Attendance** on a draft or computed payroll period to backfill earlier entries. Review unmatched or ambiguous attendance through **Shift Attendance**. For piece and hybrid profiles, enter the production quantity, output unit, and any rate override in **Piece-rate Review**.
3. Create a **Payroll Period** and click **Generate Payslips**. The dates default to the previous calendar month. Employees with work entries are included. Select **Include Employees Without Work** in draft to include all active employees in the company. Enable **Pay Monthly Rest Days** if all expected work dates are rostered.
4. Open **Payslips** to review work entries, earnings, deductions, and warnings. Enter adjustments on **Manual Lines**. Correct the underlying work or profile and click **Recompute**. Manual lines are retained. If a payslip has become ineligible and still has manual lines, payroll asks you to resolve those lines before removing that payslip.
5. An HR manager uses **Approve** once blocking warnings are resolved. Approval locks wage inputs and posts the total in chatter. **Reset to Computed** reopens an approved period before payment.
6. Enter a payment reference and click **Mark as Paid**. The period records today's date and the reference. The Print menu offers **Textile Payslip** on the payslip and **Department Wage Register** on the period.

## Examples

| Wage type | Inputs | Earnings |
|---|---|---|
| Time, daily | 20 attended dates at ₹500/day | ₹10,000 |
| Time, hourly | 7.5 hours inside the shift at ₹100/hour | ₹750 |
| Time, monthly | ₹30,000 monthly rate and 15 attended dates in a 30-day period | ₹15,000 |
| Piece | 120 meters at ₹2.50/meter | ₹300 |
| Hybrid | ₹500 daily base and 100 pieces at ₹3/piece | ₹800 |

Demo data provides three employees, a May 2026 period, and attendance and work entries for each weekday. Generate the demo payslips from that period. Amounts are in the demo company's currency.

## Calculation decisions

- Daily and monthly bases pay once per distinct attended roster date. A linked check-in counts toward days. Hourly pay requires a completed attendance interval and uses the union of intervals inside each shift, capped by the shift's net hours.
- Monthly pay is prorated over inclusive calendar days in the payroll period. With **Pay Monthly Rest Days** enabled, unscheduled dates within an effective monthly profile are paid. A scheduled date without attendance is unpaid. Record every expected work date on the roster so missing schedule entries cannot be mistaken for rest days. Each attended date uses that date's effective wage profile. If the wage type changes during a period, the payslip groups under the latest applicable type. Monthly base appears on the payslip, while the roster's Day Wage shows the daily, hourly, or piece amounts calculable for that shift.
- A blank or zero roster piece rate falls back to the profile rate. The existing Textile HR input format requires an output unit when entering nonzero production or a nonzero rate. Stage 1 flags incomplete piece inputs when they reach payroll.
- Piece pay uses each roster's quantity and rate. If work uses different output units, the total piece amount is still shown and the combined quantity and average rate display zero. Review the source work entries for quantities by unit.
- Amounts round to the company currency increment per payslip line. A manual line uses the entered amount. Deduction lines hold positive amounts that are subtracted from earnings.
- The payroll period owns payslip state. Cancelled periods release their work entries while retaining snapshot totals, so a replacement period can cover those dates. Approved and paid periods reserve their work entries.
- Approval preserves the last calculated lines. If payroll inputs changed, reload the period to see the warning, click **Recompute**, and review the payslips again before approving.
- Future profile changes can close an existing profile with an end date that preserves all approved work dates, then start a new profile.
- The payroll register reports recorded wages. Marking paid records the settlement reference and status.

## Next stage

Additional earning or deduction lines can represent overtime, PF/ESI/bonus, SAM incentives, and minimum-wage adjustments. Future rules can extend the engine and add pre-approval checks. An optional accounting or payment add-on can extend `_post_payment_hooks()`; it runs after approval and again after payment marking.

## Tests

Run the standalone checks with `python3 tests/test_wage_engine.py` and `python3 tests/test_no_enterprise_dependency.py` from this module. For ORM tests, use a fresh Community database and run Odoo with `-i textile_payroll --test-enable --test-tags /textile_payroll --stop-after-init`.
