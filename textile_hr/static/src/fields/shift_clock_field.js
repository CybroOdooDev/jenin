import { xml } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { FloatField, floatField } from "@web/views/fields/float/float_field";
import { InvalidNumberError } from "@web/views/fields/parsers";

function formatShiftClock(value, showPeriod = true) {
    if (value === false || value == null) {
        return "";
    }
    const totalMinutes = Math.round(value * 60);
    const hours = Math.floor(totalMinutes / 60);
    const minutes = String(totalMinutes % 60).padStart(2, "0");
    const period = hours < 12 ? "AM" : "PM";
    const time = `${hours % 12 || 12}:${minutes}`;
    return showPeriod ? `${time} ${period}` : time;
}

function parseShiftClock(value, defaultPeriod) {
    if (!value.trim()) {
        return false;
    }
    const match = /^(\d{1,2})(?::([0-5]\d))?\s*(AM|PM)?$/i.exec(value.trim());
    if (!match) {
        throw new InvalidNumberError(_t("Enter a time such as 8:30 AM or 16:00."));
    }
    const hours = Number(match[1]);
    const minutes = Number(match[2] || 0);
    const period = match[3]?.toUpperCase() || (hours >= 1 && hours <= 12 ? defaultPeriod : null);
    if (period ? hours < 1 || hours > 12 : hours > 23) {
        throw new InvalidNumberError(_t("Enter a time such as 8:30 AM or 16:00."));
    }
    const hour24 = period ? (hours % 12) + (period === "PM" ? 12 : 0) : hours;
    return hour24 + minutes / 60;
}

class ShiftClockField extends FloatField {
    static template = xml`
        <span t-if="this.props.readonly" t-out="this.formattedValue"/>
        <div t-else="" class="d-inline-flex align-items-center gap-2">
            <input t-att-id="this.props.id" t-ref="numpadDecimal"
                   type="text" class="o_input" size="6" placeholder="hh:mm" autocomplete="off"/>
            <select class="o_input w-auto" aria-label="AM or PM" t-on-change="this.onPeriodChange"
                    t-att-disabled="this.value === false">
                <option value="AM" t-att-selected="this.period === 'AM'">AM</option>
                <option value="PM" t-att-selected="this.period === 'PM'">PM</option>
            </select>
        </div>
    `;

    get period() {
        return this.value >= 12 ? "PM" : "AM";
    }

    parse(value) {
        return parseShiftClock(value, this.period);
    }

    get formattedValue() {
        return formatShiftClock(this.value, this.props.readonly);
    }

    async onPeriodChange(event) {
        const { record, name } = this.props;
        const inputEl = this.inputRef.el;
        if (!inputEl) {
            return;
        }
        const period = event.target.value;
        let value;
        try {
            value = parseShiftClock(inputEl.value, period);
        } catch (error) {
            if (!(error instanceof InvalidNumberError)) {
                throw error;
            }
            record.setInvalidField(name);
            return;
        }
        if (value !== false) {
            inputEl.value = formatShiftClock(value, false);
            const hours = (Math.floor(value) % 12) + (period === "PM" ? 12 : 0);
            await record.update({ [name]: hours + (value % 1) });
        }
    }
}

registry.category("fields").add("textile_shift_clock", {
    ...floatField,
    component: ShiftClockField,
    displayName: _t("Shift Time"),
});
registry.category("formatters").add("textile_shift_clock", (value) => formatShiftClock(value));
