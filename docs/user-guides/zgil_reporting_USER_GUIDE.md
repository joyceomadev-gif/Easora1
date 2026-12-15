# ZGIL Management & Stock Ageing Reporting (`zgil_reporting`) — End-User Guide

## 1. Overview
`zgil_reporting` provides four real-time, read-only SQL analytics views: **Stock Ageing Analysis**, **Consolidated Cash Position**, **Management KPI Dashboard**, and **Financial Ratios**.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Accessible Reports |
|---|---|
| **Warehouse User** (`stock.group_stock_user`) | **Stock Ageing Analysis** |
| **Accountant** (`account.group_account_user`) | **Stock Ageing Analysis**, **Consolidated Cash Position**, **Management KPI Dashboard**, and **Financial Ratios** |

*(All four views are multi-company isolated and read-only: create, edit, and delete are disabled.)*

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Users (`Settings → Users & Companies → Users`):** Assign `Inventory → User` for Stock Ageing or `Accounting → Accountant` for all four reports.
2. **Products (`Inventory → Products → Products`):** Ensure storable products have **Cost** (`standard_price`) populated so `Stock Value` calculates accurately.
3. **Cash & Bank Journals (`Accounting → Configuration → Journals`):** Ensure active `Cash` and `Bank` journals have a **Default Account** (`default_account_id`) set.
4. **Chart of Accounts (`Accounting → Configuration → Chart of Accounts`):** Ensure GL accounts use standard account types (`asset_cash`, `asset_receivable`, `liability_payable`, `asset_current`, `liability_current`, `income`, `income_other`, `expense`, `expense_direct_cost`, `expense_depreciation`).

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Inventory → Reporting → Stock Ageing Analysis` | Ages internal on-hand stock into `0–30`, `31–60`, `61–90`, and `90+ Days` buckets (List & Pivot). |
| `Accounting → Reporting → Consolidated Cash Position` | Shows **Total Inflows (Debit)**, **Total Outflows (Credit)**, and **Current Balance** per active Cash/Bank journal (List & Pivot). |
| `Accounting → Reporting → Management Reporting → Management KPI Dashboard` | Company-level Kanban/List showing **Cash Balance**, **AR Balance**, **AP Balance**, **Revenue MTD**, **Expense MTD**, and **POS Sales Today**. |
| `Accounting → Reporting → Management Reporting → Financial Ratios` | Company-level **Current Ratio**, **Gross Margin (%)**, **Net Margin (%)**, **Inventory Value**, and **Inventory Turnover**. |

---

## 5. Step-by-Step Workflows

### 5.1 Reviewing Slow-Moving Inventory (`*Role: Warehouse User / Accountant*`)
1. Open `Inventory → Reporting → Stock Ageing Analysis`.
   - **Expect:** Only internal locations with `quantity > 0` appear, grouped into `0–30`, `31–60`, `61–90`, and `90+ Days` columns with `Stock Value`.
2. Apply the **90+ Days (Slow Moving)** filter and switch to **Pivot** view (group by **Warehouse** or **Product Category**).
   - **Expect:** Displays aged stock quantities and values ready for clearance, discounting, or inter-warehouse transfer.

### 5.2 Reviewing Cash Position & Management KPIs (`*Role: Accountant*`)
1. Open `Accounting → Reporting → Consolidated Cash Position`.
   - **Expect:** Each active Cash and Bank journal lists its posted `Total Inflows (Debit)`, `Total Outflows (Credit)`, and `Current Balance`.
2. Open `Accounting → Reporting → Management Reporting → Management KPI Dashboard` and `Financial Ratios`.
   - **Expect:** One summary card/row per allowed company showing live posted GL totals and today's `Paid / Done / Invoiced` POS sales.

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **SQL-Backed Views Only:** Reports are live PostgreSQL views (`_auto = False`); there are no custom QWeb PDF templates (use the Pivot **Export XLSX** button for spreadsheet exports).
- **Posted Entries Only:** Unposted draft journal entries and open draft POS orders are excluded from Cash Position, KPIs, and Financial Ratios.

### Troubleshooting
- **Cash journal missing from Consolidated Cash Position:** Open `Accounting → Configuration → Journals`, verify the journal is `Active`, type is `Cash` or `Bank`, and **Default Account** is set.
- **Stock Value shows `0.00`:** Set **Cost** (`standard_price`) on the product form (`Inventory → Products → Products`).
- **Ratios show `0.00`:** Verify GL accounts have standard account types assigned and entries are `Posted`.
