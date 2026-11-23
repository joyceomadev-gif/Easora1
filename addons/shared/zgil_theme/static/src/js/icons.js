/** @odoo-module **/

// Single source of truth for ZGIL app icons loaded dynamically from icons.json
let iconsData = null;
let iconsLoadPromise = null;

const moduleToGlyph = {};
const xmlidToGlyph = {};
const keyToGlyph = {};
const defaultGlyph = "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5";

export async function loadIconsConfig() {
    if (iconsData) {
        return iconsData;
    }
    if (!iconsLoadPromise) {
        iconsLoadPromise = fetch("/zgil_theme/static/icons/icons.json")
            .then((r) => r.json())
            .then((data) => {
                iconsData = data;
                if (data.menu_xmlids) {
                    for (const [key, xmlids] of Object.entries(data.menu_xmlids)) {
                        for (const xmlid of xmlids) {
                            xmlidToGlyph[xmlid] = key;
                        }
                    }
                }
                if (data.icons) {
                    for (const item of data.icons) {
                        keyToGlyph[item.key] = item.glyph_path;
                        for (const mod of item.modules || []) {
                            moduleToGlyph[mod] = item.glyph_path;
                        }
                    }
                }
                return iconsData;
            })
            .catch((err) => {
                console.warn("Failed to load ZGIL icons.json:", err);
                return null;
            });
    }
    return iconsLoadPromise;
}

// Immediate fetch on module evaluation
loadIconsConfig();

/**
 * Returns the SVG glyph path for a given app menu object.
 *
 * @param {Object} app - Odoo menu item
 * @returns {string} - SVG path string
 */
export function getGlyphForApp(app) {
    if (!app) {
        return keyToGlyph["default"] || defaultGlyph;
    }

    // 1. Direct xmlid lookup
    if (app.xmlid && xmlidToGlyph[app.xmlid]) {
        const key = xmlidToGlyph[app.xmlid];
        if (keyToGlyph[key]) {
            return keyToGlyph[key];
        }
    }

    // 2. Module from xmlid (e.g., chicken_farm_module.menu_taghini_root -> chicken_farm_module)
    if (app.xmlid && app.xmlid.includes(".")) {
        const mod = app.xmlid.split(".")[0];
        if (moduleToGlyph[mod]) {
            return moduleToGlyph[mod];
        }
    }

    // 3. Module from webIcon (e.g. "chicken_farm_module,static/...")
    if (app.webIcon && app.webIcon.includes(",")) {
        const mod = app.webIcon.split(",")[0].trim();
        if (moduleToGlyph[mod]) {
            return moduleToGlyph[mod];
        }
    }

    // 4. Default glyph fallback
    return keyToGlyph["default"] || defaultGlyph;
}

/**
 * Returns the tile image URL for an app.
 *
 * @param {Object} app - Odoo menu item
 * @returns {string} - Image URL
 */
export function getTileUrlForApp(app) {
    if (!app) {
        return "/zgil_theme/static/icons/png/tile-128/default.png";
    }
    if (app.webIconData) {
        return app.webIconData;
    }
    return "/zgil_theme/static/icons/png/tile-128/default.png";
}

const staticModuleToKey = {
    stock: "inventory",
    account: "invoicing",
    accountant: "accounting",
    point_of_sale: "pos",
    pos_restaurant: "restaurant",
    sale: "sales",
    sale_management: "sales",
    purchase: "purchase",
    crm: "crm",
    project: "project",
    mrp: "manufacturing",
    website: "website",
    website_sale: "ecommerce",
    mail: "discuss",
    calendar: "calendar",
    contacts: "contacts",
    hr: "employees",
    hr_expense: "expenses",
    hr_holidays: "time_off",
    hr_recruitment: "recruitment",
    hr_timesheet: "timesheets",
    timesheet_grid: "timesheets",
    mass_mailing: "email_marketing",
    chicken_farm_module: "farm",
    spreadsheet_dashboard: "dashboards",
    general_settings: "settings",
    base_setup: "settings",
    base: "settings",
};

/**
 * Returns the tile image URL for a module name (e.g. "stock", "account", "general_settings").
 *
 * @param {string} mod - Module technical name
 * @returns {string} - Image URL
 */
export function getTileUrlForModule(mod) {
    if (!mod) {
        return "/zgil_theme/static/icons/png/tile-128/default.png";
    }
    const m = mod.toLowerCase().trim();
    if (m === "general_settings" || m === "base_setup" || m === "base" || m === "settings") {
        return "/zgil_theme/static/icons/png/tile-128/settings.png";
    }
    if (iconsData && iconsData.icons) {
        for (const item of iconsData.icons) {
            if (item.key === m || (item.modules && item.modules.includes(m))) {
                return `/zgil_theme/static/icons/png/tile-128/${item.key}.png`;
            }
        }
    }
    const key = staticModuleToKey[m] || (keyToGlyph[m] ? m : "default");
    return `/zgil_theme/static/icons/png/tile-128/${key}.png`;
}

