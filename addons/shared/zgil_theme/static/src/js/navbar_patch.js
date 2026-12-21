/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";
import { registry } from "@web/core/registry";
import { browser } from "@web/core/browser/browser";
import { useBus } from "@web/core/utils/hooks";
import { useState, onMounted } from "@odoo/owl";
import { getGlyphForApp, loadIconsConfig } from "./icons";

const SIDEBAR_COLLAPSED_KEY = "zgil_sidebar_collapsed";

// Enhance menuService to support clearing active app when returning Home
const menuService = registry.category("services").get("menu");
if (menuService && menuService.start) {
    const origStart = menuService.start;
    menuService.start = async function (env, deps) {
        const api = await origStart.call(this, env, deps);
        const origGetCurrentApp = api.getCurrentApp.bind(api);
        const origSetCurrentMenu = api.setCurrentMenu.bind(api);
        let isHomeActive = false;

        api.getCurrentApp = function () {
            if (isHomeActive) {
                return undefined;
            }
            return origGetCurrentApp();
        };

        api.setCurrentMenu = function (menu) {
            if (!menu) {
                isHomeActive = true;
                browser.sessionStorage.removeItem("menu_id");
                env.bus.trigger("MENUS:APP-CHANGED");
                return;
            }
            isHomeActive = false;
            const res = origSetCurrentMenu(menu);
            env.bus.trigger("MENUS:APP-CHANGED");
            return res;
        };

        return api;
    };
}

patch(NavBar.prototype, {
    setup() {
        super.setup(...arguments);
        loadIconsConfig();

        const savedCollapsed = browser.localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === "1";
        this.sidebarState = useState({ collapsed: savedCollapsed });

        onMounted(() => {
            document.body.classList.toggle("zg-sidebar-collapsed", this.sidebarState.collapsed);
        });

        useBus(this.env.bus, "ACTION_MANAGER:UPDATE", () => {
            const currentController = this.actionService.currentController;
            const action = currentController && currentController.action;
            if (!action) return;

            // If it's the home action, ensure home is active and active app is cleared
            if (action.tag === "zgil_home" || action.xml_id === "zgil_theme.action_zgil_home") {
                if (this.currentApp) {
                    this.menuService.setCurrentMenu(null);
                }
                return;
            }

            // For all standard views and actions, resolve the active app menu if unassigned or mismatched
            const actionId = action.id;
            const actionPath = action.path;
            const allMenus = this.menuService.getAll ? this.menuService.getAll() : [];
            const matchingMenu = allMenus.find(
                (m) => (actionId && m.actionID === actionId) || (actionPath && m.actionPath === actionPath)
            );
            if (matchingMenu && matchingMenu.appID) {
                if (!this.currentApp || this.currentApp.id !== matchingMenu.appID) {
                    this.menuService.setCurrentMenu(matchingMenu.appID);
                }
            }
        });
    },

    get currentAppGlyphPath() {
        if (!this.currentApp) {
            return null;
        }
        return getGlyphForApp(this.currentApp);
    },

    getMenuItemHref(payload) {
        return `/easorar/${payload.actionPath || "action-" + payload.actionID}`;
    },

    onToggleSidebar(ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
        }
        const nextCollapsed = !this.sidebarState.collapsed;
        this.sidebarState.collapsed = nextCollapsed;
        browser.localStorage.setItem(SIDEBAR_COLLAPSED_KEY, nextCollapsed ? "1" : "0");
        document.body.classList.toggle("zg-sidebar-collapsed", nextCollapsed);
        // Notify responsive listeners (e.g. control panel, charts, statusbar) after transition
        window.dispatchEvent(new Event("resize"));
        setTimeout(() => window.dispatchEvent(new Event("resize")), 220);
    },

    async onHomeMenuClick(ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
        }
        try {
            if (this.menuService && typeof this.menuService.setCurrentMenu === "function") {
                this.menuService.setCurrentMenu(null);
            }
            await this.actionService.doAction("zgil_theme.action_zgil_home", {
                clearBreadcrumbs: true,
            });
            if (window.location.pathname.includes("/discuss")) {
                window.history.pushState({}, "", "/easorar/home");
            }
        } catch (err) {
            console.warn("Home navigation error, navigating directly to /easorar:", err);
            window.location.href = "/easorar";
        }
    },
});
