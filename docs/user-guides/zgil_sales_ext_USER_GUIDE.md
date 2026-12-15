# ZGIL Sales & POS Credit Controls (`zgil_sales_ext`) — End-User Guide

## 1. Overview
`zgil_sales_ext` enforces unified customer credit-limit checks across **Sales Orders** and **POS Customer Account (`pay_later`)** payments, adds a formal **Credit Override Request** approval workflow, and enforces a default **10% Sales Order discount** tier approval rule.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Key Capabilities |
|---|---|
| **Salesperson** (`sales_team.group_sale_salesman`) | Create Sales Orders and submit **Credit Override Requests**. |
| **Sales Manager** (`sales_team.group_sale_manager`) | Full CRUD on Credit Override Requests; click **Override Credit Limit** on Sales Orders; reviewer for Sales Orders with line discount `> 10%`. |
| **Approval / Accounting Manager** (`zgil_approval.group_approval_manager`, `account.group_account_manager`) | Click **Override Credit Limit** on Sales Orders and approve Credit Override Requests. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Users (`Settings → Users & Companies → Users`):** Assign sales staff to `Sales → User` or `Sales → Administrator` (`group_sale_manager`).
2. **Customers (`Sales → Orders → Customers`):** Set a positive **Credit Limit** (`credit_limit > 0`) on the commercial customer record. Customers with `credit_limit <= 0` are not credit-checked.
3. **Products & POS Payment Methods:** Create products and (if using POS customer credit) configure a `Customer Account` (`pay_later`) payment method in POS.

### 3.2 Discount Approval Rule
- A default `tier.definition` (`zgil_sales_tier_data.xml`) triggers **Sales Manager** approval whenever any Sales Order line has a discount `> 10%` (`zgil_max_discount > 10.0`).

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Sales → Orders → Credit Override Requests` | Submit, review, approve, or reject customer credit-limit override requests for Sales Orders. |

---

## 5. Step-by-Step Workflows

### 5.1 Credit-Limit Enforcement (`*Role: Salesperson / POS Cashier*`)
1. *(Salesperson)* Confirm a Sales Order for a customer with `credit_limit > 0`.
   - **Expect:** `(credit + credit_to_invoice) + order.amount_total` is checked against `credit_limit`. If exceeded, confirmation raises a `ValidationError`.
2. *(POS Cashier)* Pay a POS order using a `pay_later` payment method.
   - **Expect:** `(credit + credit_to_invoice) + pay_later_amount` is checked against `credit_limit` and blocked if exceeded.

### 5.2 Requesting & Approving a Credit Override (`*Role: Salesperson → Manager*`)
1. *(Salesperson)* Open `Sales → Orders → Credit Override Requests → New`, select the **Sales Order**, enter **Override Reason**, and click **Request Validation** (if tier rules apply).
2. *(Sales / Approval / Accounting Manager)* Open the request and click **Approve Override** (or **Reject**).
   - **Expect:** Status changes to `Approved`, and on the Sales Order `Credit Limit Override` is set to `True` with `Credit Override By` recorded. *(Alternatively, a manager can click **Override Credit Limit** directly on the Sales Order.)*
3. *(Salesperson)* Click **Confirm** on the Sales Order.
   - **Expect:** Confirmation succeeds.

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Protected Override Flag:** Non-managers cannot set `zgil_credit_override` directly via UI or import (`AccessError`).
- **Approved Overrides Cannot Be Rejected:** Once a Credit Override Request is `Approved`, clicking **Reject** is blocked.

### Troubleshooting
- **"Credit limit exceeded":** Collect overdue customer balances, raise `Credit Limit` on the customer, or submit/approve a **Credit Override Request**.
- **Sales Order blocked by discount > 10%:** Click **Request Validation** on the Sales Order and have a **Sales Manager** approve it.
