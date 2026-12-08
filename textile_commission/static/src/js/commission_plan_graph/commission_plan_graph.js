import { useChart } from "@web/core/utils/chart_hook";
import { registry } from "@web/core/registry";
import { getColor } from "@web/core/colors/colors";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

import { Component, useProps } from "@odoo/owl";
import { cookie } from "@web/core/browser/cookie";

export class CommissionGraphField extends Component {
    static template = "textile_commission.GraphField";

    props = useProps(standardFieldProps);

    chart = useChart(() => {
        this.data = JSON.parse(this.props.record.data[this.props.name] || '{"values":[],"currency":""}');
        return this.getLineChartConfig();
    });

    gcd(a, b) {
        a = Math.abs(a);
        b = Math.abs(b);
        while (b !== 0) {
            const tmp = b;
            b = a % b;
            a = tmp;
        }
        return a;
    }

    getLineChartConfig() {
        const labels = this.data.values.map((pt) => pt.x);
        let stepGcd = 0;
        for (const v of this.data.values) {
            stepGcd = this.gcd(v.x, stepGcd);
        }

        const primaryColor = getColor(3, cookie.get("color_scheme"), "odoo");
        const currency = this.data.currency || "";
        return {
            type: "line",
            data: {
                labels,
                datasets: [
                    {
                        borderColor: primaryColor,
                        data: this.data.values,
                        fill: "start",
                        borderWidth: 2,
                    },
                ],
            },
            options: {
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        enabled: true,
                        intersect: false,
                        position: "nearest",
                        caretSize: 0,
                    },
                },
                scales: {
                    x: {
                        type: "linear",
                        ticks: {
                            stepSize: stepGcd || undefined,
                            callback: (value) => `${value}%`,
                        },
                    },
                    y: {
                        type: "linear",
                        ticks: {
                            callback: (value) => `${value}${currency}`,
                        },
                    },
                },
                elements: {
                    line: {
                        tension: 0.000001,
                    },
                },
            },
        };
    }
}

export const commissionGraphField = {
    component: CommissionGraphField,
    supportedTypes: ["text"],
};

registry.category("fields").add("textile_commission_graph", commissionGraphField);

