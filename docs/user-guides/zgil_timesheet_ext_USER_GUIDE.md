# ZGIL Timesheet & Billing Controls (`zgil_timesheet_ext`) — End-User Guide

## 1. Overview
`zgil_timesheet_ext` enforces mandatory task selection on project timesheets, configurable daily/weekly hour caps, a timesheet lock date, automatic weekend/public-holiday flagging, line-level approval (`Draft → Submitted → Approved / Rejected`), and approved-only Sales Order billing.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Key Capabilities |
|---|---|
| **Timesheet User** | Log timesheets (with mandatory Task), click **Submit** on `Draft` lines. Cannot edit `Approved` lines. |
| **Timesheet Manager / Approval Manager** (`hr_timesheet.group_timesheet_manager`, `zgil_approval.group_approval_manager`) | Click **Approve** on `Submitted` lines (and reject/reopen via model actions). |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Employees & Working Schedules (`Employees`):** Link users to employees and assign a `Working Hours` calendar (`resource.calendar`) plus public holidays (`resource.calendar.leaves`).
2. **Projects & Tasks (`Project`):** Create active projects and tasks (mandatory for logging project hours).

### 3.2 Module Configuration (`Timesheets → Configuration → Settings`)
Under **ZGIL Timesheet Limits & Lock (TSR-05 / TSR-07)**:
1. **Daily Max Hours:** Default `12.0` (`0` = unlimited).
2. **Weekly Max Hours:** Default `60.0` (`0` = unlimited, ISO Monday–Sunday week).
3. **Timesheet Lock Date:** Blocks creating or editing project timesheets on or before this date.

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Timesheets → My Timesheets / All Timesheets` | Log hours, view **Weekend / Holiday** and **Timesheet Approval** badges, and use inline **Submit** / **Approve** buttons. |
| `Timesheets → Configuration → Settings` | Configure daily/weekly hour limits and lock date. |

---

## 5. Step-by-Step Workflows

### 5.1 Logging & Submitting Hours (`*Role: Timesheet User*`)
1. Open `Timesheets → My Timesheets → New`, select **Project**, **Task**, **Date**, and **Hours Spent**.
   - **Expect:** Saving without a Task raises a `ValidationError`. Exceeding Daily/Weekly Max Hours or logging on/before Lock Date raises a `ValidationError`. Non-working days/holidays automatically flag **Weekend / Holiday**.
2. Click **Submit** on the `Draft` line.
   - **Expect:** **Timesheet Approval** badge changes to `Submitted`.

### 5.2 Approving & Billing (`*Role: Timesheet Manager*`)
1. Open `Timesheets → All Timesheets`, review `Submitted` lines, and click **Approve**.
   - **Expect:** Status changes to `Approved`, `unit_amount`/`date`/`task_id`/`project_id` are locked against edits, and linked Sales Order lines (`qty_delivered`) recompute to include the approved hours.

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Reject / Reopen UI:** Only **Submit** and **Approve** buttons appear in the timesheet tree view (`action_reject_timesheet` and `action_reopen_timesheet` are model methods).

### Troubleshooting
- **"Task is required":** Select a Task whenever a Project is chosen.
- **"Timesheet lock date" / "Max hours exceeded":** Adjust the entry or ask a Timesheet Manager to review settings under `Timesheets → Configuration → Settings`.
- **Approved timesheet not appearing on SO Delivered Qty:** Confirm the line's **Timesheet Approval** badge is `Approved` (not `Draft` or `Submitted`).
