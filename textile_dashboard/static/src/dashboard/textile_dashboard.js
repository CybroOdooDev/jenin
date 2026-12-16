/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, signal } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const GAUGE_CX = 160;
const GAUGE_CY = 160;
const DONUT_R = 78;
const DONUT_GAP = 6;

const STOCK_COLORS = {
    raw_fiber: "#D97706",
    yarn: "#800D37",
    greige_fabric: "#475569",
    finished_fabric: "#9E1A4C",
    dye_batches: "#334155",
};

export class TextileDashboard extends Component {
    static template = "textile_dashboard.TextileDashboard";

    loading = signal(true);
    data = signal(null);
    lastUpdated = signal("");

    // Period for sales KPI + capacity card, and for the completed-orders donut.
    period = signal("this_month");
    orderPeriod = signal("this_month");

    // Pure UI state.
    hoverSeg = signal(null); // 'k' | 'w' | null
    hoverMonth = signal(-1);
    showSales = signal(true);
    showPurch = signal(true);
    isFullscreen = signal(false);

    periods = [
        { key: "last_7_days", label: _t("Last Week") },
        { key: "this_month", label: _t("This Month") },
        { key: "all_time", label: _t("All Time") },
    ];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this._onFullscreenChange = () => {
            this.isFullscreen.set(Boolean(document.fullscreenElement));
        };
        onWillStart(() => this.loadData());
        onMounted(() => {
            document.addEventListener("fullscreenchange", this._onFullscreenChange);
        });
        onWillUnmount(() => {
            document.removeEventListener("fullscreenchange", this._onFullscreenChange);
        });
    }

    async loadData() {
        this.loading.set(true);
        try {
            const result = await this.orm.call("textile.dashboard", "get_dashboard_data", [
                this.period(),
                this.orderPeriod(),
            ]);
            this.data.set(result);
            this.lastUpdated.set(
                new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
            );
        } finally {
            this.loading.set(false);
        }
    }

    onRefresh() {
        return this.loadData();
    }

    async toggleFullscreen() {
        if (document.fullscreenElement) {
            await document.exitFullscreen();
        } else {
            const el = document.querySelector(".o_textile_dashboard");
            if (el?.requestFullscreen) {
                await el.requestFullscreen();
            }
        }
    }

    async setPeriod(which, key) {
        const sig = which === "orders" ? this.orderPeriod : this.period;
        if (sig() === key) {
            return;
        }
        sig.set(key);
        await this.loadData();
    }

    // ------------------------------------------------------------------
    // Formatting
    // ------------------------------------------------------------------

    get symbol() {
        return this.data()?.currency_symbol || "";
    }

    formatMoney(value) {
        const formatted = (value || 0).toLocaleString(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
        return `${this.symbol}${formatted}`;
    }

    compactMoney(value) {
        const v = value || 0;
        if (Math.abs(v) >= 1e6) {
            return `${this.symbol}${(v / 1e6).toFixed(1)}M`;
        }
        if (Math.abs(v) >= 1e3) {
            return `${this.symbol}${(v / 1e3).toFixed(1)}K`;
        }
        return `${this.symbol}${v.toFixed(2)}`;
    }

    axisMoney(value) {
        if (value >= 1e6) {
            return `${this.symbol}${+(value / 1e6).toFixed(1)}M`;
        }
        if (value >= 1e3) {
            return `${this.symbol}${+(value / 1e3).toFixed(1)}k`;
        }
        return `${this.symbol}${+value.toFixed(0)}`;
    }

    // ------------------------------------------------------------------
    // Hero card: open purchases + last-6-month purchase bars
    // ------------------------------------------------------------------

    get heroBars() {
        const { labels, purchases } = this.data().charts.sales_purchase;
        const max = Math.max(...purchases, 0);
        return labels.map((label, i) => ({
            label: `${label}: ${this.compactMoney(purchases[i])}`,
            height: Math.max(max ? (purchases[i] / max) * 100 : 0, 14),
            current: i === labels.length - 1,
        }));
    }

    // ------------------------------------------------------------------
    // Capacity gauge
    // ------------------------------------------------------------------

    arc(p, r) {
        if (p <= 0) {
            return "";
        }
        const a = Math.PI * Math.min(p, 0.999);
        const x = (GAUGE_CX - r * Math.cos(a)).toFixed(2);
        const y = (GAUGE_CY - r * Math.sin(a)).toFixed(2);
        return `M ${GAUGE_CX - r} ${GAUGE_CY} A ${r} ${r} 0 0 1 ${x} ${y}`;
    }

    get gauge() {
        const c = this.data().capacity;
        return {
            knit: Math.round(c.knitting_pct),
            weave: Math.round(c.weaving_pct),
            spin: Math.round(c.spinning_pct || 0),
            knitPath: this.arc(c.knitting_pct / 100, 130),
            weavePath: this.arc(c.weaving_pct / 100, 100),
            spinPath: this.arc((c.spinning_pct || 0) / 100, 72),
        };
    }

    get capacityLines() {
        const c = this.data().capacity;
        const d = this.data().domains;
        const lines = [
            {
                key: "knit",
                label: _t("Knitting machines"),
                value: _t("%(running)s / %(total)s running", {
                    running: c.knitting_running,
                    total: c.knitting_total,
                }),
                pct: c.knitting_pct,
                mod: "knit",
                open: () => this.openList("mrp.workcenter", _t("Knitting Machines"), d.knitting_machines),
            },
            {
                key: "weave",
                label: _t("Weaving looms"),
                value: _t("%(running)s / %(total)s running", {
                    running: c.weaving_running,
                    total: c.weaving_total,
                }),
                pct: c.weaving_pct,
                mod: "weave",
                open: () => this.openList("mrp.workcenter", _t("Weaving Looms"), d.weaving_machines),
            },
            {
                key: "spin",
                label: _t("Spinning machines"),
                value: _t("%(running)s / %(total)s running", {
                    running: c.spinning_running || 0,
                    total: c.spinning_total || 0,
                }),
                pct: c.spinning_pct || 0,
                mod: "spin",
                open: () => this.openList("mrp.workcenter", _t("Spinning Machines"), d.spinning_machines),
            },
            {
                key: "fulfil",
                label: _t("Order fulfillment"),
                value: `${c.fulfillment_rate}% · ${c.delivered_count} / ${c.sales_count}`,
                pct: c.fulfillment_rate,
                mod: "fulfil",
                open: () => this.openList("sale.order", _t("Sales Orders"), d.sales_range),
            },
            {
                key: "waste",
                label: _t("Knitting wastage"),
                value: `${c.avg_wastage_pct}%`,
                pct: c.avg_wastage_pct,
                mod: "waste",
                open: null,
            },
        ];
        // A full bar has no room for the trailing value: fold it into the label.
        return lines.map((l) =>
            l.pct >= 100 ? { ...l, label: `${l.label} · ${l.value}`, value: "" } : l
        );
    }

    // ------------------------------------------------------------------
    // Completed orders donut
    // ------------------------------------------------------------------

    get donut() {
        const { values } = this.data().charts.dept_output;
        const knit = values[0] || 0;
        const weave = values[1] || 0;
        const spin = values[2] || 0;
        const total = knit + weave + spin;
        const C = 2 * Math.PI * DONUT_R;
        const pk = total ? knit / total : 0;
        const pw = total ? weave / total : 0;
        const ps = total ? spin / total : 0;
        const nonZeroCount = [pk, pw, ps].filter((p) => p > 0).length;
        const gap = nonZeroCount > 1 ? DONUT_GAP : 0;
        const pos = (start, frac) => {
            const a = (start + frac / 2) * 2 * Math.PI - Math.PI / 2;
            return { x: 50 + 37 * Math.cos(a), y: 50 + 37 * Math.sin(a) };
        };
        const hs = this.hoverSeg();
        return {
            knit,
            weave,
            spin,
            total,
            knitDash: `${Math.max(C * pk - gap, 0)} ${C}`,
            weaveDash: `${Math.max(C * pw - gap, 0)} ${C}`,
            spinDash: `${Math.max(C * ps - gap, 0)} ${C}`,
            weaveOff: -C * pk,
            spinOff: -C * (pk + pw),
            knitW: hs === "k" ? 42 : 34,
            weaveW: hs === "w" ? 42 : 34,
            spinW: hs === "s" ? 42 : 34,
            knitPct: Math.round(pk * 100),
            weavePct: Math.round(pw * 100),
            spinPct: Math.round(ps * 100),
            knitPos: pos(0, pk),
            weavePos: pos(pk, pw),
            spinPos: pos(pk + pw, ps),
            center: hs === "k" ? knit : hs === "w" ? weave : hs === "s" ? spin : total,
            centerLabel:
                hs === "k"
                    ? _t("Knitting orders")
                    : hs === "w"
                        ? _t("Weaving orders")
                        : hs === "s"
                            ? _t("Spinning orders")
                            : _t("Completed"),
        };
    }

    // ------------------------------------------------------------------
    // Alerts & queue
    // ------------------------------------------------------------------

    get alerts() {
        const a = this.data().alerts;
        const d = this.data().domains;
        const inst = this.data().installed;
        const tone = (value, active) => (value ? active : "muted");
        return [
            {
                key: "shortage",
                label: _t("Yarn requisition shortages"),
                value: a.shortage_slips,
                tone: tone(a.shortage_slips, "danger"),
                open: inst.knit_req
                    ? () => this.openList("knitting.material.requisition", _t("Yarn Shortage Requisitions"), d.shortage_knit)
                    : null,
            },
            {
                key: "maint",
                label: _t("Equipment maintenance open"),
                value: a.open_maintenance,
                tone: tone(a.open_maintenance, "warning"),
                open: () => this.openList("maintenance.request", _t("Open Maintenance Requests"), d.open_maintenance),
            },
            {
                key: "gate",
                label: _t("Pending gate passes"),
                value: a.pending_gatepasses,
                tone: tone(a.pending_gatepasses, "info"),
                open: () => this.openList("stock.picking", _t("Pending Gate Passes"), d.pending_gatepasses),
            },
            {
                key: "qc",
                label: _t("Failed QC checks"),
                note: a.failed_qc_checks ? _t("%s%% reject rate", a.qc_rejection_rate) : "",
                value: a.failed_qc_checks,
                tone: tone(a.failed_qc_checks, "danger"),
                open: inst.quality_check
                    ? () => this.openList("textile.quality.check", _t("Failed Quality Checks"), d.qc_failed)
                    : null,
            },
            {
                key: "waste",
                label: _t("Avg. knitting wastage"),
                value: `${a.avg_wastage_pct}%`,
                tone: "primary",
                open: null,
            },
            {
                key: "dye",
                label: _t("Active dye batches"),
                value: a.active_dye_batches,
                tone: tone(a.active_dye_batches, "info"),
                open: inst.dye_batch
                    ? () => this.openList("textile.dye.batch", _t("Active Dye Batches"), d.dye_batches)
                    : null,
            },
            {
                key: "emp",
                label: _t("Total employees"),
                value: a.employees_total,
                tone: "success",
                open: () => this.openList("hr.employee", _t("Employees"), d.employees),
            },
        ];
    }

    get alertTotal() {
        const a = this.data().alerts;
        return a.shortage_slips + a.open_maintenance + a.pending_gatepasses + a.failed_qc_checks;
    }

    // ------------------------------------------------------------------
    // Sales vs purchases bars
    // ------------------------------------------------------------------

    niceCeil(v) {
        if (v <= 0) {
            return 1000;
        }
        const step = v / 5;
        const mag = 10 ** Math.floor(Math.log10(step));
        const norm = step / mag;
        const nice = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
        return nice * mag * 5;
    }

    get salesChart() {
        const { labels, sales, purchases } = this.data().charts.sales_purchase;
        const visible = [
            ...(this.showSales() ? sales : []),
            ...(this.showPurch() ? purchases : []),
        ];
        const max = this.niceCeil(Math.max(...visible, 0));
        const ticks = [5, 4, 3, 2, 1, 0].map((i) => this.axisMoney((max / 5) * i));
        const hover = this.hoverMonth();
        const months = labels.map((label, i) => ({
            index: i,
            label,
            hover: hover === i,
            current: i === labels.length - 1,
            salesH: Math.min((sales[i] / max) * 100, 100),
            purchH: Math.min((purchases[i] / max) * 100, 100),
            salesT: this.compactMoney(sales[i]),
            purchT: this.compactMoney(purchases[i]),
        }));
        return { ticks, months };
    }

    // ------------------------------------------------------------------
    // Inventory
    // ------------------------------------------------------------------

    get stock() {
        return this.data().stock.map((s) => ({ ...s, color: STOCK_COLORS[s.key] || "#800D37" }));
    }

    openStock(row) {
        if (!row.domain) {
            return;
        }
        if (row.key === "dye_batches") {
            this.openList("textile.dye.batch", _t("Active Dye Batches"), row.domain);
        } else {
            this.openList("product.product", row.label, row.domain);
        }
    }

    // ------------------------------------------------------------------

    openList(model, name, domain) {
        if (document.fullscreenElement) {
            document.exitFullscreen().catch(() => { });
        }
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
