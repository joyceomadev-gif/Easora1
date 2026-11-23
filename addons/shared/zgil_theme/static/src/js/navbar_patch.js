/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";
import { registry } from "@web/core/registry";
import { browser } from "@web/core/browser/browser";
import { getGlyphForApp, loadIconsConfig } from "./icons";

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
            return origSetCurrentMenu(menu);
        };

        return api;
    };
}

patch(NavBar.prototype, {
    setup() {
        super.setup(...arguments);
        loadIconsConfig();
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
