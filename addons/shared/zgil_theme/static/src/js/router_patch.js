/** @odoo-module **/

import { router, routerBus } from "@web/core/browser/router";
import { browser } from "@web/core/browser/browser";

// 1. Convert output URLs from /odoo to /easorar
const origStateToUrl = router.stateToUrl;
router.stateToUrl = function (state) {
    const url = origStateToUrl.apply(this, arguments);
    return url.replace(/^\/odoo(\b|\/|\?|$)/, "/easorar$1");
};

// 2. Parse incoming /easorar URLs using Odoo's urlToState
const origUrlToState = router.urlToState;
router.urlToState = function (urlObj) {
    if (urlObj && urlObj.pathname) {
        if (urlObj.pathname.includes("action-point_of_sale.action_client_pos_menu")) {
            urlObj.pathname = urlObj.pathname.replace("action-point_of_sale.action_client_pos_menu", "point-of-sale");
        }
        if (urlObj.pathname.startsWith("/easorar")) {
            const mappedUrl = new URL(urlObj.href);
            mappedUrl.pathname = mappedUrl.pathname.replace(/^\/easorar/, "/odoo");
            return origUrlToState.call(this, mappedUrl);
        }
    }
    return origUrlToState.apply(this, arguments);
};

// 3. Re-sync router.current if page initially loaded under /easorar
if (browser.location.pathname.startsWith("/easorar")) {
    try {
        const freshState = router.urlToState(new URL(browser.location.href));
        if (freshState && Object.keys(freshState).length) {
            Object.assign(router.current, freshState);
        }
    } catch (e) {
        console.warn("Could not sync router state for /easorar:", e);
    }
}

// 4. Intercept clicks on internal /easorar navigation links for client-side routing
// (Skip elements that have Owl t-on-click or button handlers)
browser.addEventListener("click", (ev) => {
    const a = ev.target.closest("a");
    if (!a) return;
    // Let Owl component handlers handle buttons and custom click targets
    if (a.hasAttribute("t-on-click") || a.classList.contains("zg-nav-home-btn") || a.classList.contains("btn")) {
        return;
    }
    const href = a.getAttribute("href");
    if (href && !href.startsWith("#") && !href.startsWith("javascript:")) {
        let url;
        try {
            url = new URL(a.href);
        } catch {
            return;
        }
        if (
            browser.location.host === url.host &&
            browser.location.pathname.startsWith("/easorar") &&
            (["/web", "/odoo", "/easorar"].includes(url.pathname) || url.pathname.startsWith("/easorar/") || url.pathname.startsWith("/odoo/")) &&
            a.target !== "_blank"
        ) {
            ev.preventDefault();
            const targetUrl = new URL(url.href.replace(/\/odoo(\b|\/|\?|$)/, "/easorar$1"));
            const newState = router.urlToState(targetUrl);
            Object.assign(router.current, newState);
            browser.history.pushState({}, "", targetUrl.href);
            new Promise((res) => setTimeout(res, 0)).then(() => routerBus.trigger("ROUTE_CHANGE"));
        }
    }
});
