/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";

patch(ListRenderer.prototype, {
    getAggregateColumns(group) {
        if (group) {
            return super.getAggregateColumns(...arguments);
        }
        const firstIndex = this.getFirstAggregateIndex();
        // In the table footer (tfoot), return all columns from the first aggregate column
        // through to the end of the table so trailing non-aggregate columns have matching
        // footer cells and the summary row spans 100% of the table width seamlessly.
        return firstIndex > -1 ? this.columns.slice(firstIndex) : [];
    },
});
