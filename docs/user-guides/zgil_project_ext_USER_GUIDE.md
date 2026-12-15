# ZGIL Project & CRM Controls (`zgil_project_ext`) — End-User Guide

## 1. Overview
`zgil_project_ext` adds automatic project numbering (`PRJ/YYYY/XXXX`), **Estimate at Completion (EAC)** cost forecasting, a **Project Change Request** (`PCR/YYYY/XXXX`) workflow, a **Project Closure Checklist** gate, and **CRM BANT Qualification** + **User Sales Targets**.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Key Capabilities |
|---|---|
| **Project User** (`project.group_project_user`) | View projects/EAC, create and **Submit** Project Change Requests. |
| **Project Manager** (`project.group_project_manager`) | Full CRUD on Change Requests (**Approve** / **Reject**), and toggle **Closure Checklist Override** on projects. |
| **CRM Users** | Fill **BANT Qualification** fields on leads/opportunities and view **Individual Sales Target** on user profiles. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Users (`Settings → Users & Companies → Users`):** Assign project staff to `Project → User` or `Administrator`, and set **Individual Sales Target** under **Sales Target (CRM-41)** if tracking quotas.
2. **Project Stages (`Project → Configuration → Project Stages`):** Ensure closed stages (`Done`, `Closed`, `Cancelled`) are folded or named accordingly.
3. **Analytic Accounts:** Ensure projects have an analytic account (`account_id`) for cost tracking.

### 3.2 Module Configuration
- **EAC Rate:** Set **Avg Hourly Rate** (`zgil_avg_hourly_rate`) on each project under **EAC & Closure (PRJ-25 / PRJ-39)**.
- **Change Request Approvals (Optional):** Configure `tier.definition` rules on `zgil.project.change.request` under `Approvals → Tier Definitions`.

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Project → Change Requests` | Create, submit, approve, or reject Project Change Requests (`PCR/YYYY/XXXX`). |
| `Project → Projects` | View auto-generated `Project Code` (`PRJ/YYYY/XXXX`), **EAC & Closure** tab, and stage closure gate. |
| `CRM → Pipeline` | Access the **BANT Qualification** tab on lead/opportunity forms. |

---

## 5. Step-by-Step Workflows

### 5.1 Project EAC Forecasting & Closure Gate (`*Role: Project User → Project Manager*`)
1. *(Project User)* Open a project's **EAC & Closure (PRJ-25 / PRJ-39)** tab.
   - **Expect:** `Actual Cost` (from analytic costs), `Remaining Hours` (from open tasks), and `EAC Cost = Actual Cost + (Remaining Hours × Avg Hourly Rate)` compute automatically.
2. *(Project Manager)* Move the project to a closed/folded stage (`Done`, `Closed`, `Cancelled`).
   - **Expect:** Succeeds only if all tasks are `Done`/`Cancelled`, all timesheets are `Approved` (when `zgil_timesheet_ext` is installed), and all billable timesheets are invoiced—unless **Closure Checklist Override** is ticked.

### 5.2 Project Change Requests (`*Role: Project User → Project Manager*`)
1. *(Project User)* Open `Project → Change Requests → New`, select **Project**, enter **Budget Impact**, **Schedule Impact (Days)**, and **Scope Impact**, then click **Submit**.
   - **Expect:** Reference `PCR/YYYY/XXXX` is assigned and state changes to `Submitted`.
2. *(Project Manager)* Complete tier validation (if configured) and click **Approve** or **Reject**.
   - **Expect:** State updates to `Approved` or `Rejected`.

### 5.3 CRM BANT Qualification (`*Role: CRM User*`)
1. Open a Lead/Opportunity under `CRM → Pipeline`, go to **BANT Qualification**, and fill **Budget Confirmed**, **Decision Authority**, **Business Need**, and **Target Timeline**.
   - **Expect:** **BANT Score** updates from `0` to `4` (+1 per populated field).

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Closure Gate Scope:** The closure gate checks task states, timesheet approvals, and billable timesheet invoicing; it does not block archiving a project directly.

### Troubleshooting
- **Cannot move project to Done/Closed:** Finish or cancel open tasks, approve pending timesheets, and invoice billable timesheets—or have a **Project Manager** enable **Closure Checklist Override**.
