import { Component, onWillStart, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";
import { getTextileThemeColors } from "@textile_base/theme_colors";

const PERIODS = [
    { key: "today", label: "Today" },
    { key: "week", label: "This Week" },
    { key: "month", label: "This Month" },
    { key: "all", label: "All" },
];

export class LabDashboard extends Component {
    static template = "textile_lab.LabDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.periods = PERIODS;
        this.state = proxy({
            period: "month",
            loading: true,
            data: false,
        });

        this.trendChart = useChart(() => this.getTrendChartConfig());
        this.dipChart = useChart(() => this.getDipChartConfig());
        this.shadeChart = useChart(() => this.getShadeChartConfig());

        onWillStart(() => this.loadData());
    }

    async loadData(period = this.state.period) {
        this.state.loading = true;
        this.state.period = period;
        try {
            this.state.data = await this.orm.call("textile.lab.dashboard", "get_dashboard_data", [period]);
        } finally {
            this.state.loading = false;
        }
    }

    getTrendChartConfig() {
        const colors = getTextileThemeColors();
        const trend = this.state.data.trend || [];
        return {
            type: "line",
            data: {
                labels: trend.length ? trend.map((r) => r.date) : ["No Data"],
                datasets: [
                    {
                        label: "Dyed (kg)",
                        data: trend.length ? trend.map((r) => r.kg) : [0],
                        borderColor: colors.primary,
                        backgroundColor: `rgba(${colors.primaryRgb}, 0.12)`,
                        fill: true,
                        tension: 0.3,
                    },
                ],
            },
            options: {
                maintainAspectRatio: false,
                plugins: { legend: { position: "bottom" } },
                scales: { y: { beginAtZero: true } },
            },
        };
    }

    getDipChartConfig() {
        const colors = getTextileThemeColors();
        const dips = this.state.data.dips || {};
        const values = [dips.new || 0, dips.recipe || 0, dips.sampling || 0, dips.buyer || 0];
        const hasValues = values.some((v) => v > 0);
        return {
            type: "doughnut",
            data: {
                labels: hasValues ? ["New", "Recipe", "Sampling", "With Buyer"] : ["No open lab dips"],
                datasets: [
                    {
                        data: hasValues ? values : [1],
                        backgroundColor: hasValues
                            ? [colors.secondary, colors.primarySoft, colors.primary, colors.primaryDark]
                            : ["#E5E7EB"],
                    },
                ],
            },
            options: {
                maintainAspectRatio: false,
                plugins: { legend: { position: "bottom" } },
            },
        };
    }

    getShadeChartConfig() {
        const colors = getTextileThemeColors();
        const shades = this.state.data.top_shades || [];
        return {
            type: "bar",
            data: {
                labels: shades.length ? shades.map((s) => s.name) : ["No Data"],
                datasets: [
                    {
                        label: "Dyed (kg)",
                        data: shades.length ? shades.map((s) => s.kg) : [0],
                        // Each bar in its own shade; the outline keeps very pale shades visible.
                        backgroundColor: shades.map((s) => s.colour || colors.secondary),
                        borderColor: colors.secondary,
                        borderWidth: 1,
                    },
                ],
            },
            options: {
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { y: { beginAtZero: true } },
            },
        };
    }

    openList(resModel, name, domain = [], context = {}) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: resModel,
            views: [[false, "list"], [false, "form"]],
            domain,
            context,
            target: "current",
        });
    }

    openRecord(resModel, resId, name) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: resModel,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("textile_lab.dashboard", LabDashboard);
