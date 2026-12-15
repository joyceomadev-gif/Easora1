# ZGIL Budget Controls (`zgil_budget`) — End-User Guide

## 1. Overview
`zgil_budget` enforces CAPEX/OPEX budget controls across Purchase Requests (precommitments), Purchase Orders (commitments), and Budget Transfers, with configurable overrun policies and multi-tier approval.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Key Capabilities |
|---|---|
| **Accountant** (`account.group_account_user`) | Create and view **Budget Transfers**. |
| **Budget Approver** (`zgil_budget.group_budget_approver`) | Create/edit **Budget Transfers** and participate in budget/transfer tier approvals. |
| **Accounting Manager / Approval Manager** (`account.group_account_manager`, `zgil_approval.group_approval_manager`) | Full CRUD on Budget Transfers; can click **Approve Budget Overrun** on Purchase Requests and Purchase Orders. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Users (`Settings → Users & Companies → Users`):** Assign budget staff to `Budget Approver`, `Accounting → Accountant`, or `Accounting Manager`.
2. **Analytic Accounts (`Accounting → Configuration → Analytic Accounting → Analytic Accounts`):** Create project/department analytic accounts if tracking budgets per analytic account.
3. **Budgetary Positions (`Accounting → Configuration → Management → Budgetary Positions`):** Map each budgetary position to its GL expense accounts.

### 3.2 Budget Setup (`Accounting → Accounting → Budgets`)
1. Create a budget, set **Budget Type** (`OPEX` or `CAPEX`), **Project / Analytic Account**, and **Overrun Policy** (`No Check`, `Warn Only` *[default]*, `Require Approval to Exceed`, or `Hard Block`).
2. Add budget lines with `Budgetary Position`, `Start/End Date`, and `Planned Amount`, then **Confirm** and **Validate** (completing tier validation first if configured).

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Accounting → Accounting → Budgets` | Manage OPEX/CAPEX budgets, view Precommitted, Committed, Practical, and Available amounts, or create new budget versions. |
| `Accounting → Accounting → Budget Transfers` | Transfer available budget between budget lines in the same company and overlapping fiscal period. |

---

## 5. Step-by-Step Workflows

### 5.1 Precommitments, Commitments & Overruns (`*Role: Procurement → Accounting/Approval Manager*`)
1. *(Procurement)* Approve a Purchase Request (`button_approved`) or confirm a Purchase Order (`button_confirm`).
   - **Expect:** `Available Amount` = `|Planned| - Precommitted (Approved PRs) - Committed (Confirmed POs - Posted Bills) - |Practical|`. When confirming a PO linked to an approved PR, already-precommitted amounts are deducted so the budget is not double-counted.
2. If `new_amount > available_amount`:
   - `Warn Only`: Logs a chatter warning and proceeds.
   - `Require Approval to Exceed`: Raises `ValidationError` until an **Accounting Manager** or **Approval Manager** clicks **Approve Budget Overrun** on the PR/PO.
   - `Hard Block`: Strictly blocks approval/confirmation.

### 5.2 Budget Transfers (`*Role: Accountant / Budget Approver*`)
1. Open `Accounting → Accounting → Budget Transfers → New`.
2. Select **Source Budget Line**, **Destination Budget Line**, **Transfer Amount**, and **Reason**.
   - **Expect:** Source and destination must differ, share the same company, have overlapping fiscal dates, and `Transfer Amount <= Source Available Amount`.
3. Complete tier validation (if configured) and click **Execute Transfer**.
   - **Expect:** Status changes from `Draft` to `Transferred`, and `Planned Amount` updates on both budget lines. Completed transfers cannot be cancelled.

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Irreversible Completed Transfers:** Once a Budget Transfer is `Transferred` (`done`), it cannot be cancelled (create a reverse transfer if needed).
- **Protected Overrun Flag:** Non-managers cannot set `zgil_budget_overrun_approved` via UI or import (`AccessError`).

### Troubleshooting
- **"Budget overrun blocked":** Reduce the PR/PO amount, execute a **Budget Transfer** from a line with available funds, or have an **Accounting/Approval Manager** click **Approve Budget Overrun**.
- **Budget line not matching PR/PO:** Verify the budget is `Confirmed`/`Validated`, dates cover the PR/PO date, and the product's expense account is mapped in the line's **Budgetary Position**.
