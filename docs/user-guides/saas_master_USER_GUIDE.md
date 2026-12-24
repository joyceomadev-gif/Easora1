# Easorar SaaS Master Platform — End-User Guide

## 1. Overview
This guide explains how to manage customer accounts, subscription plans, billing, and apps on the Easorar SaaS platform. Everything is done from the **Easorar SaaS** app on the Master dashboard.

---

## 2. Who Can Do What
| Role | Who It Is For | What They Can Do |
|---|---|---|
| **Administrator** | Platform Owners & Operations | Manage customers, tenants, contracts, plans, servers, and background jobs. |
| **Easorar Support** | Support Team | Everything an Administrator can do, plus **Support Login (Apps)**, **Sync Plan Modules**, and viewing the **Support Audit Log**. |
| **Customer** | Subscribed Businesses | Log in to their portal (`/my/instances`) to view their workspaces, launch them with one click, and pay invoices. |

---

## 3. Initial Setup (One-Time)
1. **Company & Invoicing:** Open **Settings → Companies** to confirm your company name and currency, and check **Accounting → Configuration → Journals** to make sure a **Sales** journal is set up.
2. **Give Support Access to Your Team:** Open **Settings → Users & Companies → Users**, select the team member who needs to manage apps on customer workspaces, turn on **Easorar Support (Tenant Apps Access)**, and click **Save**.
3. **Check Your Host Server:** Open **Easorar SaaS → Configuration → Host Servers**, confirm the server details are filled in, and click **Test Connection (Ping)**. The status should change to **Online**.
4. **Review Your Plans:** Open **Easorar SaaS → Plans** to check each plan's name, pricing, user limit, and included apps.

---

## 4. Where to Find Everything
| Menu | What It Is For |
|---|---|
| **Easorar SaaS → Tenants** | View and manage all customer workspaces (log in, add apps, back up, restart, suspend, resume, or delete). |
| **Easorar SaaS → Contracts** | Manage subscriptions, renewal dates, user limits, and invoices. |
| **Easorar SaaS → Plans** | Set up subscription plans, pricing, user limits, and which apps are included. |
| **Easorar SaaS → Configuration → Host Servers** | Check the health and connection of your servers. |
| **Easorar SaaS → Configuration → Audit Jobs** | Check the status of provisioning, backups, and other background tasks. |
| **Easorar SaaS → Configuration → Support Audit Log** | Review a history of every time Support logged into a customer workspace. |
| **Customer Portal (`/my/instances`)** | Where customers view their workspace, launch it, and pay invoices (`/my/invoices`). |

---

## 5. Step-by-Step Guides

### 5.1 How a New Customer Signs Up
1. The customer visits the signup page, chooses a plan, enters their company name, email, password, and picks a workspace web address (subdomain).
2. The page checks right away whether the web address is available.
3. After submitting, a progress page shows the workspace being set up (usually takes 10–15 seconds).
4. When the status reaches **Running**, the customer clicks **Launch** to go straight into their new workspace.

### 5.2 Daily Workspace Management
1. Open **Easorar SaaS → Tenants** and click a **Running** workspace.
2. Use the buttons across the top:
   - **One-Click SSO Login:** Opens the workspace as the customer's main user without needing a password.
   - **Support Login (Apps):** Opens the workspace as Easorar Support so you can install or manage apps *(Support team only)*.
   - **Sync Plan Modules:** Installs any apps that are part of the customer's plan but not yet active *(Support team only)*.
   - **Backup Now:** Saves a backup copy of the customer's workspace.
   - **Restart:** Restarts the customer's workspace.
   - **Suspend / Resume:** Temporarily pauses or re-enables access.
   - **Delete Instance:** Permanently removes the workspace (a safety backup is taken first).

### 5.3 Billing and Renewals
1. Open **Easorar SaaS → Contracts**, select a contract, and click **Create Invoice** (renewal invoices are also generated automatically 3 days before expiry).
2. The customer opens their portal (`/my/invoices`) and pays the invoice.
3. Once paid, the subscription end date extends automatically and any paused workspace is reactivated right away.

### 5.4 Adding Apps to an Existing Customer Workspace

Customers cannot install apps themselves. You have **two ways** to add apps to a workspace that is already live.

#### Before You Start
1. Make sure your Master account has **Easorar Support (Tenant Apps Access)** turned on under **Settings → Users & Companies → Users**. Refresh the tenant page after saving if you don't see **Sync Plan Modules** or **Support Login (Apps)**.
2. Open **Easorar SaaS → Tenants** and confirm the workspace status is **Running**. (If it is **Suspended**, click **Resume** first.)
3. For big changes on a live customer (like adding Accounting, Inventory, or Point of Sale), click **Backup Now** first as a safety precaution.

#### Which Option Should I Pick?
| Situation | Best Option |
|---|---|
| You want the app tied to the customer's **Subscription Plan** (or you are upgrading their plan) | **Option A: Sync Plan Modules** |
| You need a **quick, one-off app** for a single customer without changing their plan | **Option B: Support Login (Apps)** |

---

#### Option A: Sync Plan Modules (Recommended for Plan Apps)
1. **Update the plan:**
   - **To add an app to the customer's current plan:** Open **Easorar SaaS → Plans**, open their plan, add the app to the plan's **Module Catalog**, and click **Save**.
   - **To move one customer to a bigger plan:** Open **Easorar SaaS → Tenants**, open the customer, change their **Subscription Plan**, and click **Save**. (Remember to update their **Contract** price and user limit if needed.)
2. Open the customer's workspace under **Easorar SaaS → Tenants**.
3. Click **Sync Plan Modules**.
4. Wait a few moments for the new apps to finish installing. The workspace will restart briefly when it's done.
5. **Check that it worked:** Refresh the page — the new apps now appear under **Installed Plan Modules**, and a confirmation note appears in the message history on the right. You can click **One-Click SSO Login** to confirm the new app icons show up for the customer.

> **Good to know about downgrades:** If you move a customer to a smaller plan and click **Sync Plan Modules**, existing apps are **never** removed automatically (so no customer data is lost). Instead, **Module Mismatch** is ticked to remind you to review them manually with the customer first.

---

#### Option B: Support Login (Apps) (For One-Off Installs)
1. Open **Easorar SaaS → Tenants** and click the customer's **Running** workspace.
2. Click **Support Login (Apps)**. This signs you into the customer's workspace as **Easorar Support** and automatically records the visit in **Support Audit Log**.
3. From the workspace Home Menu, open **Apps**.
4. Search for the app you want to add. If you don't see it, clear the default **Apps** filter in the search bar.
5. Click **Activate** (to install a new app) or open the card's menu (**⋮**) and click **Upgrade**.
6. Wait for the page to finish reloading. The new app is ready to use immediately.
7. *(Recommended)* Back on the Master tenant record, leave a quick note in the chatter explaining which extra app was added and why, since one-off installs are not automatically listed under **Installed Plan Modules**.

> **Good to know:** Core platform apps (the Easorar theme and client bridge) are protected and cannot be uninstalled.

---

## 6. Common Questions & Fixes
| Problem | What To Do |
|---|---|
| I don't see **Sync Plan Modules** or **Support Login (Apps)** | Open **Settings → Users & Companies → Users**, turn on **Easorar Support (Tenant Apps Access)** on your account, save, and refresh the tenant page. |
| "Workspace must be running" message | Click **Resume** first if the workspace is **Suspended**, or wait until setup finishes. |
| App failed to install during **Sync Plan Modules** | Double-check that the app is actually added to the customer's plan, save the plan, and try again. |
| A setup or backup task failed | Open **Easorar SaaS → Configuration → Audit Jobs**, check the error note, and click **Retry Job**. |
| The customer can't see a new app's **Settings** page | Make sure the customer's user has **Administrator** access selected for that specific app under **Settings → Users & Companies → Users**. |
| Host server shows **Offline** | Open **Easorar SaaS → Configuration → Host Servers**, check the connection details, and click **Test Connection (Ping)**. |
