/** @odoo-module **/

import { Component, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class ZgilBarcodeScanner extends Component {
    static template = "zgil_stock_ext.BarcodeScanner";

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.action = useService("action");
        this.scanInputRef = useRef("scanInput");

        this.state = useState({
            mode: "lookup", // lookup | picking | transfer
            barcode: "",
            qty: 1,
            lotName: "",
            busy: false,
            lastError: "",
            lastSuccess: "",
            locationData: null,
            productData: null,
            pickingData: null,
            // Internal transfer builder state
            srcLocation: null,
            destLocation: null,
            transferLines: [],
        });
    }

    setMode(mode) {
        this.state.mode = mode;
        this.state.lastError = "";
        this.state.lastSuccess = "";
        this.state.barcode = "";
        this.focusInput();
    }

    focusInput() {
        setTimeout(() => {
            if (this.scanInputRef.el) {
                this.scanInputRef.el.focus();
            }
        }, 50);
    }

    async onScanSubmit() {
        const code = (this.state.barcode || "").trim();
        if (!code || this.state.busy) {
            return;
        }
        this.state.busy = true;
        this.state.lastError = "";
        this.state.lastSuccess = "";

        try {
            if (this.state.mode === "picking" && this.state.pickingData) {
                const updated = await this.orm.call(
                    "stock.picking",
                    "zgil_barcode_scan_product",
                    [[this.state.pickingData.id], code, Number(this.state.qty) || 1, this.state.lotName || false]
                );
                this.state.pickingData = updated;
                this.state.lastSuccess = `Scanned ${code} (+${Number(this.state.qty) || 1})`;
                this.state.lotName = "";
            } else if (this.state.mode === "transfer") {
                const res = await this.orm.call("stock.picking", "zgil_barcode_lookup", [code]);
                this._handleTransferScan(res);
            } else {
                const res = await this.orm.call("stock.picking", "zgil_barcode_lookup", [code]);
                this._handleLookupScan(res);
            }
        } catch (err) {
            const msg = err?.data?.message || err?.message || "Scan failed.";
            this.state.lastError = msg;
            this.notification.add(msg, { type: "danger" });
        } finally {
            this.state.barcode = "";
            this.state.busy = false;
            this.focusInput();
        }
    }

    _handleLookupScan(res) {
        this.state.locationData = null;
        this.state.productData = null;
        this.state.pickingData = null;
        if (res.type === "location") {
            this.state.locationData = res.data;
            this.state.lastSuccess = `Location found: ${res.data.complete_name}`;
        } else if (res.type === "product") {
            this.state.productData = res.data;
            this.state.lastSuccess = `Product found: ${res.data.name}`;
        } else if (res.type === "picking") {
            this.state.mode = "picking";
            this.state.pickingData = res.data;
            this.state.lastSuccess = `Loaded transfer: ${res.data.name}`;
        } else {
            this.state.lastError = `No location, product, or transfer found for '${res.code}'.`;
        }
    }

    _handleTransferScan(res) {
        if (res.type === "location") {
            if (!this.state.srcLocation) {
                this.state.srcLocation = res.data;
                this.state.lastSuccess = `Source location set: ${res.data.complete_name}`;
            } else {
                this.state.destLocation = res.data;
                this.state.lastSuccess = `Destination location set: ${res.data.complete_name}`;
            }
        } else if (res.type === "product") {
            const existing = this.state.transferLines.find((l) => l.product_id === res.data.id);
            const addQty = Number(this.state.qty) || 1;
            if (existing) {
                existing.qty += addQty;
            } else {
                this.state.transferLines.push({
                    product_id: res.data.id,
                    name: res.data.name,
                    uom: res.data.uom,
                    qty: addQty,
                });
            }
            this.state.lastSuccess = `Added ${addQty} × ${res.data.name}`;
        } else {
            this.state.lastError = "Scan a source location, product(s), then a destination location.";
        }
    }

    async onValidatePicking() {
        if (!this.state.pickingData || this.state.busy) {
            return;
        }
        this.state.busy = true;
        this.state.lastError = "";
        try {
            const res = await this.orm.call("stock.picking", "zgil_barcode_validate", [[this.state.pickingData.id]]);
            this.state.pickingData = res.data;
            if (res.action && typeof res.action === "object") {
                await this.action.doAction(res.action);
            } else {
                this.state.lastSuccess = `Transfer ${res.data.name} validated (${res.data.state}).`;
                this.notification.add(this.state.lastSuccess, { type: "success" });
            }
        } catch (err) {
            const msg = err?.data?.message || err?.message || "Validation failed.";
            this.state.lastError = msg;
            this.notification.add(msg, { type: "danger" });
        } finally {
            this.state.busy = false;
            this.focusInput();
        }
    }

    async onCreateTransfer() {
        if (!this.state.srcLocation || !this.state.destLocation || !this.state.transferLines.length) {
            this.state.lastError = "Select source location, destination location, and scan at least one product.";
            return;
        }
        this.state.busy = true;
        this.state.lastError = "";
        try {
            const picking = await this.orm.call("stock.picking", "zgil_barcode_create_internal_transfer", [
                this.state.srcLocation.id,
                this.state.destLocation.id,
                this.state.transferLines.map((l) => ({ product_id: l.product_id, qty: l.qty })),
            ]);
            this.state.mode = "picking";
            this.state.pickingData = picking;
            this.state.transferLines = [];
            this.state.lastSuccess = `Created internal transfer ${picking.name}. Click Validate to complete.`;
            this.notification.add(this.state.lastSuccess, { type: "success" });
        } catch (err) {
            const msg = err?.data?.message || err?.message || "Could not create transfer.";
            this.state.lastError = msg;
            this.notification.add(msg, { type: "danger" });
        } finally {
            this.state.busy = false;
            this.focusInput();
        }
    }

    clearCurrent() {
        this.state.locationData = null;
        this.state.productData = null;
        this.state.pickingData = null;
        this.state.srcLocation = null;
        this.state.destLocation = null;
        this.state.transferLines = [];
        this.state.lastError = "";
        this.state.lastSuccess = "";
        this.focusInput();
    }

    startTransferFromLocation(loc) {
        this.state.mode = "transfer";
        this.state.srcLocation = loc;
        this.state.destLocation = null;
        this.state.transferLines = [];
        this.state.locationData = null;
        this.focusInput();
    }

    startTransferToLocation(loc) {
        this.state.mode = "transfer";
        this.state.srcLocation = null;
        this.state.destLocation = loc;
        this.state.transferLines = [];
        this.state.locationData = null;
        this.focusInput();
    }

    async openPickingForm() {
        if (!this.state.pickingData) {
            return;
        }
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "stock.picking",
            res_id: this.state.pickingData.id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("zgil_stock_ext.barcode_scanner", ZgilBarcodeScanner);
