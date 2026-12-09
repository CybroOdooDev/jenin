/** @odoo-module **/

import { Component, onWillStart, signal } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";

export class TextileDashboard extends Component {
    static template = "textile_dashboard.TextileDashboard";

    loading = signal(true);
    data = signal(null);
    dateRange = signal("this_month");
    lastUpdated = signal("");

    dateRanges = [
        { key: "this_month", label: _t("This Month") },
        { key: "last_30_days", label: _t("30 Days") },
        { key: "last_6_months", label: _t("6 Months") },
        { key: "this_year", label: _t("This Year") },
    ];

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
            const result = await this.orm.call("textile.dashboard", "get_dashboard_data", [
                this.dateRange(),
            ]);
            this.data.set(result);
            this.lastUpdated.set(
                new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
            );
        } finally {
            this.loading.set(false);
        }
    }

    async onRefresh() {
        await this.loadData();
    }

    async onSelectDateRange(rangeKey) {
        if (this.dateRange() === rangeKey) {
            return;
        }
        this.dateRange.set(rangeKey);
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
        const { labels, values, quantities, total_orders } = data.charts.dept_output;
        const centerTextPlugin = {
            id: "deptCenterText",
            afterDraw(chart) {
                const { ctx, chartArea } = chart;
                if (!chartArea) {
                    return;
                }
                const cx = (chartArea.left + chartArea.right) / 2;
                const cy = (chartArea.top + chartArea.bottom) / 2;
                ctx.save();
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
                ctx.font = "bold 22px sans-serif";
                ctx.fillStyle = "#212529";
                ctx.fillText(String(total_orders || 0), cx, cy - 8);
                ctx.font = "12px sans-serif";
                ctx.fillStyle = "#6c757d";
                ctx.fillText(_t("Completed"), cx, cy + 14);
                ctx.restore();
            },
        };

        return {
            type: "doughnut",
            data: {
                labels,
                datasets: [
                    {
                        data: values,
                        backgroundColor: ["#0d9488", "#4f46e5"],
                        borderWidth: 2,
                        borderColor: "#ffffff",
                    },
                ],
            },
            plugins: [centerTextPlugin],
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "65%",
                plugins: {
                    legend: {
                        position: "bottom",
                    },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const count = ctx.raw || 0;
                                const qty = quantities[ctx.dataIndex] || 0;
                                const unit = ctx.dataIndex === 0 ? "kg" : "m";
                                return ` ${ctx.label}: ${count} orders (${qty.toLocaleString()} ${unit})`;
                            },
                        },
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
        const symbol = data.currency_symbol || "";
        return {
            type: "bar",
            data: {
                labels,
                datasets: [
                    {
                        label: _t("Sales"),
                        data: sales,
                        backgroundColor: "#059669",
                        borderRadius: 4,
                        minBarLength: 4,
                    },
                    {
                        label: _t("Purchases"),
                        data: purchases,
                        backgroundColor: "#d97706",
                        borderRadius: 4,
                        minBarLength: 4,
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
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${this.formatMoney(ctx.parsed.y)}`,
                        },
                    },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: (value) => {
                                if (value >= 1000000) {
                                    return `${symbol}${(value / 1000000).toFixed(1).replace(/\.0$/, "")}M`;
                                }
                                if (value >= 1000) {
                                    return `${symbol}${(value / 1000).toFixed(0)}k`;
                                }
                                return `${symbol}${value}`;
                            },
                        },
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
