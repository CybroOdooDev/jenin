import { Component, onWillDestroy, proxy, signal, useEffect, useListener } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";

const APPS_PER_ROW = 6;
const ROWS_PER_PAGE = 4;
const APPS_PER_PAGE = APPS_PER_ROW * ROWS_PER_PAGE;

export class TextileAppGrid extends Component {
    static template = "textile_base.AppGrid";

    searchInputRef = signal.ref();
    scrollRef = signal.ref();

    setup() {
        this.menuService = useService("menu");
        this.titleService = useService("title");
        this.lastWheelAt = 0;
        this.state = proxy({
            isOpen: false,
            query: "",
            page: 0,
        });

        useListener(this.env.bus, "TEXTILE_THEME:OPEN_APP_GRID", () => {
            this.state.isOpen = true;
            this.state.query = "";
            this.state.page = 0;
        });
        useListener(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            this.state.isOpen = false;
        });
        useListener(window, "keydown", (ev) => {
            if (!this.state.isOpen || this.totalPages <= 1) {
                return;
            }
            if (ev.key === "PageDown" || (ev.key === "ArrowRight" && !this.state.query)) {
                ev.preventDefault();
                this.nextPage();
            } else if (ev.key === "PageUp" || (ev.key === "ArrowLeft" && !this.state.query)) {
                ev.preventDefault();
                this.prevPage();
            }
        });

        useEffect(
            () => {
                document.body.classList.toggle("o_textile_home_menu_open", this.state.isOpen);
                if (this.state.isOpen) {
                    const parts = this.titleService.getParts();
                    const cleared = Object.fromEntries(Object.keys(parts).map((k) => [k, null]));
                    this.titleService.setParts({ ...cleared, zopenerp: "Odoo" });
                    this.searchInputRef()?.focus();
                } else {
                    this.titleService.setParts({ zopenerp: null });
                }
            },
            () => [this.state.isOpen]
        );

        onWillDestroy(() => {
            document.body.classList.remove("o_textile_home_menu_open");
        });
    }

    get apps() {
        const allApps = this.menuService.getApps();
        const q = this.state.query.trim().toLowerCase();
        if (!q) {
            return allApps;
        }
        return allApps.filter((app) => (app.name || "").toLowerCase().includes(q));
    }

    get totalPages() {
        return Math.max(1, Math.ceil(this.apps.length / APPS_PER_PAGE));
    }

    get currentPage() {
        return Math.min(this.state.page, this.totalPages - 1);
    }

    get pages() {
        return Array.from({ length: this.totalPages }, (_, i) => i);
    }

    get pagedApps() {
        const start = this.currentPage * APPS_PER_PAGE;
        return this.apps.slice(start, start + APPS_PER_PAGE);
    }

    get positionedApps() {
        return this.pagedApps.map((app, index) => {
            const rowIndex = Math.floor(index / APPS_PER_ROW);
            const colInRow = index % APPS_PER_ROW;
            const startCol = Math.max(1, 4 - rowIndex);
            return {
                app,
                gridCol: startCol + colInRow,
                gridRow: rowIndex + 1,
            };
        });
    }

    isActive(app) {
        return this.menuService.getCurrentApp()?.id === app.id;
    }

    getAppInitials(app) {
        return ((app.name || "?").trim().slice(0, 2) || "?").toUpperCase();
    }

    getAppHref(app) {
        if (!app.actionID) {
            return `#menu_id=${app.id}`;
        }
        return `/odoo/${app.actionPath || "action-" + app.actionID}`;
    }

    onSearchInput(ev) {
        this.state.query = ev.target.value;
        this.state.page = 0;
    }

    onSearchKeydown(ev) {
        if (ev.key === "Enter" && this.apps.length) {
            ev.preventDefault();
            this.onAppClick(this.apps[0]);
        }
    }

    setPage(page) {
        const target = Math.max(0, Math.min(page, this.totalPages - 1));
        this.state.page = target;
    }

    prevPage() {
        this.setPage(this.currentPage - 1);
    }

    nextPage() {
        this.setPage(this.currentPage + 1);
    }

    onWheel(ev) {
        if (this.totalPages <= 1 || Math.abs(ev.deltaY) < 12) {
            return;
        }
        const scrollEl = this.scrollRef();
        if (scrollEl && scrollEl.scrollHeight > scrollEl.clientHeight + 4) {
            return;
        }
        const now = Date.now();
        if (now - this.lastWheelAt < 260) {
            return;
        }
        this.lastWheelAt = now;
        ev.preventDefault();
        if (ev.deltaY > 0) {
            this.nextPage();
        } else {
            this.prevPage();
        }
    }

    clearQuery() {
        this.state.query = "";
        this.state.page = 0;
        this.searchInputRef()?.focus();
    }

    async onAppClick(app) {
        this.state.isOpen = false;
        this.titleService.setParts({ zopenerp: null });
        await this.menuService.selectMenu(app);
    }
}

patch(NavBar.prototype, {
    openTextileAppGrid() {
        this.env.bus.trigger("TEXTILE_THEME:OPEN_APP_GRID");
    },
});

