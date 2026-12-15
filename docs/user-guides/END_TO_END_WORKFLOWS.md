# Easorar / ZGIL — End-to-End Business Workflows

In daily operations, a single business process spans multiple ZGIL modules. This guide walks through 5 complete end-to-end flows with exact roles, steps, and expected results.

---

## 1. Procure-to-Pay (Requisition → Budget → Approval → Receipt → 3-Way Match → Payment Order)
**Modules involved:** `zgil_purchase_ext`, `zgil_budget`, `zgil_approval`, `zgil_stock_ext`, `zgil_finance_ext`, `zgil_payment_order_approval`

1. **Create & Submit Requisition** (*Role: Purchase User*)
   - Open `Purchase Requests → New`, select a storable product and warehouse.
   - **Expect:** **Other Warehouse Stock** / **Stock Warning** shows if another warehouse already holds stock.
   - Click **Request Approval** (`To Approve`). If tier validation is active, click **Request Validation**.
   - **Expect:** **Requisition Approver** approves the tier banner, then clicks **Approve**; `zgil_budget` reserves **Precommitted Amount** on the matching budget line.
2. **Convert to PO & Confirm** (*Role: Purchase User → Accounting/Approval Manager*)
   - Create/link the Purchase Order (`purchase.order`) and click **Confirm Order**.
   - **Expect:** `zgil_budget` checks incremental commitment (deducting precommitted PR amounts). If over budget under `Require Approval to Exceed`, a manager clicks **Approve Budget Overrun** first. Confirmed PO lines are now locked; any edits require **Create Revision**.
3. **Receive Goods** (*Role: Warehouse User*)
   - Open the receipt (`stock.picking`) for your **Allowed Warehouse** and click **Validate**. If quantities differ, record **Discrepancy Reason** (`Short`/`Over`/`Damaged`) under **Transfer Discrepancy (INV-20)**.
   - **Expect:** `qty_received` updates on the PO line and stock valuation posts with the warehouse's **Branch Analytic Account**.
4. **Vendor Bill 3-Way Match & WHT** (*Role: Accountant → Accounting Manager*)
   - Create the Vendor Bill from the PO (with WHT tax if applicable) and click **Confirm**.
   - **Expect:** If billed qty/price matches receipt & PO within tolerances, `Match Status = Matched` and `WHT Certificate No.` auto-assigns (`WHT/YYYY/XXXX`). If mismatched under `Payment Hold` mode, `Payment Hold = True` blocks payment until an **Accounting Manager** clicks **Release Payment Hold**.
5. **Batch Payment Order & Approval** (*Role: Accountant → Payment Approver*)
   - Add the bill to `Accounting → Vendors → Payment Orders`, click **Request Validation**, have **Payment Approver** approve the tier banner, then click **Confirm** and **Generate Payment File**.
   - **Expect:** Payment order generates cleanly and is recorded in `Approvals → Authorization History`.

---

## 2. Order-to-Cash & POS Operations (Credit Control → Register Controls → Offline Sync → Reporting)
**Modules involved:** `zgil_sales_ext`, `zgil_pos_ext`, `zgil_stock_ext`, `zgil_reporting`

1. **Sales Order Credit & Discount Gate** (*Role: Salesperson → Sales Manager*)
   - Create a Sales Order for a customer with `Credit Limit > 0`. If line discount `> 10%`, click **Request Validation** for **Sales Manager** approval.
   - If `(credit + credit_to_invoice) + amount_total > credit_limit`, submit a **Credit Override Request** (`Sales → Orders → Credit Override Requests → New`).
   - **Expect:** Once approved (**Approve Override**), `Credit Limit Override` is enabled on the Sales Order and **Confirm** succeeds.
2. **POS Register Controls** (*Role: POS Cashier → POS Manager*)
   - In POS, if a cashier applies a discount `> Max Cashier Discount (%)`, changes a unit price, or reprints a receipt, enter a **Manager PIN**.
   - **Expect:** Action succeeds and logs an immutable row in `Point of Sale → Reporting → Exception Audit Log`.
   - Click **Pay** while online.
   - **Expect:** `zgil_pos_ext` verifies stock and lot expiry; expired lots or insufficient stock block payment. (If paying with `pay_later`, `zgil_sales_ext` also checks customer `credit_limit`.)
3. **Close Session & Resolve Offline Exceptions** (*Role: POS Manager → Inventory Manager*)
   - At session close, enter **Cash Variance Reason** if difference exceeds tolerance; if above **Supervisor Cash Variance Limit**, a **POS Manager** clicks **Approve Cash Variance**.
   - If any offline POS order synced with a stock shortage, an **Inventory Manager** opens `Inventory → Reporting → Offline POS Negative Stock Exceptions`, adjusts stock, and clicks **Resolve**.
4. **Daily Sales & KPIs** (*Role: Accountant / Manager*)
   - Open `Point of Sale → Reporting → Daily Sales Summary` and `Accounting → Reporting → Management Reporting → Management KPI Dashboard`.
   - **Expect:** Posted POS sales and cash balances reflect immediately.

---

## 3. Project Delivery & Timesheet Billing (Code & EAC → Timesheet Approval → Change Request → Closure)
**Modules involved:** `zgil_project_ext`, `zgil_timesheet_ext`, `zgil_approval`

1. **Project Setup** (*Role: Project Manager*)
   - Create a project; `Project Code` (`PRJ/YYYY/XXXX`) auto-assigns. Set **Avg Hourly Rate** under **EAC & Closure**.
2. **Log & Approve Timesheets** (*Role: Employee → Timesheet Manager*)
   - Log hours under `Timesheets → My Timesheets` with both **Project** and **Task** selected (respecting Daily/Weekly Max Hours and Lock Date), then click **Submit**.
   - **Timesheet Manager** clicks **Approve**.
   - **Expect:** Approved hours are locked against edits and immediately update `qty_delivered` on linked Sales Order lines for billing.
3. **Scope Change & Project Closure** (*Role: Project User → Project Manager*)
   - Submit any scope/budget change via `Project → Change Requests → New` (`PCR/YYYY/XXXX`) and have **Project Manager** approve.
   - When all tasks are `Done`/`Cancelled`, all timesheets are `Approved`, and all billable timesheets are invoiced, move the project to `Done`/`Closed`.
   - **Expect:** Closure gate passes (or use **Closure Checklist Override** if authorized).

---

## 4. Month-End Asset & Inventory Verification
**Modules involved:** `zgil_asset_ext`, `zgil_stock_ext`, `zgil_finance_ext`, `zgil_reporting`

1. **Physical Asset Count** (*Role: Accountant*)
   - Open `Accounting → Accounting → Asset Verification (FA-13) → New`, click **Populate Open Assets**, mark **Physically Verified** and **Condition** for each asset, and click **Complete Verification**.
2. **Stock & GL Reconciliation** (*Role: Accountant / Warehouse User*)
   - Check `Inventory → Reporting → Goods in Transit` and `Transfer Discrepancy Report` for unresolved transit items.
   - Open `Inventory → Reporting → Stock Ageing Analysis` (`90+ Days (Slow Moving)` filter) to review aged stock.
   - Open `Accounting → Reporting → Inventory Valuation vs. GL` and click **Refresh**.
   - **Expect:** **Total Absolute Variance** is `0.00` (or variances are identified by valuation account).

---

## 5. SaaS Tenant Onboarding, Support & Renewal
**Modules involved:** `saas_master`, `saas_client`, `zgil_theme`

1. **Self-Service Signup** (*Role: Portal Customer*)
   - Customer signs up at `/saas/signup`, picks a plan and subdomain, and watches `/saas/provisioning/<token>` until status is `Running`, then launches via SSO into `/easorar/home`.
2. **Seat Cap & Support SSO** (*Role: Tenant Admin / Easorar Support*)
   - Tenant Admin adds internal users up to `max_internal_users`.
   - For module updates or troubleshooting, **Easorar Support** uses **Support Login (Apps)** or **Sync Plan Modules** from `Easorar SaaS → Tenants` (logged to **Support Audit Log**).
3. **Renewal & Auto-Resume** (*Role: Portal Customer*)
   - Paying the renewal invoice under `/my/instances` / `/my/invoices` automatically extends `end_date`, syncs expiry to the tenant, and resumes any `Suspended` / `Expired` instance.
