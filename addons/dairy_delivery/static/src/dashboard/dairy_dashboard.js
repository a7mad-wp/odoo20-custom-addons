/** @odoo-module **/

import { Component, proxy, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class DairyDashboard extends Component {
    static template = "dairy_delivery.DairyDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.state = proxy({
            milkType: "all",
            inQty: 0,
            outQty: 0,
            netQty: 0,
            purchaseAmount: 0,
            saleAmount: 0,
            profit: 0,
            loading: true,
        });

        onWillStart(async () => {
            await this.loadStats();
        });
    }

    async loadStats() {
        this.state.loading = true;
        const domain = this.state.milkType === "all"
            ? []
            : [["milk_type", "=", this.state.milkType]];

        const rows = await this.orm.searchRead(
            "dairy.milk.analysis",
            domain,
            ["in_qty", "out_qty", "net_qty", "purchase_amount", "sale_amount", "profit"]
        );

        let inQty = 0, outQty = 0, netQty = 0, purchaseAmount = 0, saleAmount = 0, profit = 0;
        for (const r of rows) {
            inQty += r.in_qty || 0;
            outQty += r.out_qty || 0;
            netQty += r.net_qty || 0;
            purchaseAmount += r.purchase_amount || 0;
            saleAmount += r.sale_amount || 0;
            profit += r.profit || 0;
        }

        Object.assign(this.state, {
            inQty: inQty.toFixed(2),
            outQty: outQty.toFixed(2),
            netQty: netQty.toFixed(2),
            purchaseAmount: purchaseAmount.toFixed(2),
            saleAmount: saleAmount.toFixed(2),
            profit: profit.toFixed(2),
            loading: false,
        });
    }

    async setFilter(type) {
        this.state.milkType = type;
        await this.loadStats();
    }

    async onRefresh() {
        await this.loadStats();
        this.notification.add("Dashboard data refreshed!", { type: "success" });
    }

    openReceipts() {
        this.action.doAction("dairy_collection.action_dairy_milk_receipt");
    }

    openDeliveries() {
        this.action.doAction("dairy_delivery.action_dairy_milk_delivery");
    }
}

registry.category("actions").add("dairy_delivery.dashboard", DairyDashboard);
