/** @odoo-module **/

import { Component, onWillStart, signal } from "@odoo/owl";
import { getColor } from "@web/core/colors/colors";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";

export class TextileDashboard extends Component {
    static template = "textile_dashboard.TextileDashboard";

    loading = signal(true);
    data = signal(null);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.deptChart = useChart(() => this.getDeptChartConfig());
        this.salesPurchaseChart = useChart(() => this.getSalesPurchaseChartConfig());

        onWillStart(async () => {
            await this.loadData();
        });
    }

    async loadData() {
        this.loading.set(true);
        try {
            const result = await this.orm.call("textile.dashboard", "get_dashboard_data", []);
            this.data.set(result);
        } finally {
            this.loading.set(false);
        }
    }

    async onRefresh() {
        await this.loadData();
    }

    formatMoney(value) {
        const data = this.data();
        const symbol = data ? data.currency_symbol : "";
        const formatted = (value || 0).toLocaleString(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
        return symbol ? `${symbol} ${formatted}` : formatted;
    }

    getDeptChartConfig() {
        const data = this.data();
        if (!data) {
            return { type: "doughnut", data: { labels: [], datasets: [] } };
        }
        const { labels, values } = data.charts.dept_output;
        return {
            type: "doughnut",
            data: {
                labels,
                datasets: [
                    {
                        data: values,
                        backgroundColor: labels.map((_, idx) => getColor(idx, "light")),
                        borderWidth: 1,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "62%",
                plugins: {
                    legend: {
                        position: "bottom",
                    },
                },
            },
        };
    }

    getSalesPurchaseChartConfig() {
        const data = this.data();
        if (!data) {
            return { type: "bar", data: { labels: [], datasets: [] } };
        }
        const { labels, sales, purchases } = data.charts.sales_purchase;
        return {
            type: "bar",
            data: {
                labels,
                datasets: [
                    {
                        label: _t("Sales"),
                        data: sales,
                        backgroundColor: getColor(0, "light"),
                        borderRadius: 4,
                    },
                    {
                        label: _t("Purchases"),
                        data: purchases,
                        backgroundColor: getColor(1, "light"),
                        borderRadius: 4,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: "bottom",
                    },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                    },
                },
            },
        };
    }

    openList(model, name, domain) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: domain || [],
            target: "current",
        });
    }
}

registry.category("actions").add("textile_dashboard.main_dashboard", TextileDashboard);
