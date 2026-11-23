/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { SettingsFormCompiler } from "@web/webclient/settings_form_view/settings_form_compiler";
import { getTileUrlForModule } from "./icons";

patch(SettingsFormCompiler.prototype, {
    compileApp(el, params) {
        const modName = el.getAttribute("name");
        if (modName) {
            const tileUrl = getTileUrlForModule(modName);
            if (tileUrl) {
                el.setAttribute("logo", tileUrl);
            }
        }
        return super.compileApp(el, params);
    },
});
