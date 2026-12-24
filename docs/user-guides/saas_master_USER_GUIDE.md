# Easorar SaaS Master Platform — Complete User Guide

Welcome! This guide walks you through everything you can do inside the **Easorar SaaS** dashboard — from your very first setup and creating subscription plans to testing new customer signups, managing billing, and adding apps to live workspaces.

Every step uses the exact menus, buttons, and labels you see on screen.

---

## 1. What You Can Do With Easorar SaaS
- **Offer ready-to-use workspaces:** Customers sign up online, pick a plan, choose their web address, and get their own isolated workspace automatically in seconds.
- **Create and customize Subscription Plans:** Set pricing, billing cycle, free trial length, user limits, server size (RAM/CPU), starting template, and bundled apps.
- **Manage all customer workspaces from one place:** Log in with one click, add apps, check user counts, back up, restart, suspend, resume, or delete workspaces.
- **Automate billing and renewals:** Track trials, create invoices, let customers pay online in their portal, extend subscription dates, and automatically pause or resume workspaces.
- **Provide safe Support access:** Log into a customer's workspace as **Easorar Support** to install apps or help troubleshoot, with every visit recorded in an audit log.
- **Monitor your servers and background tasks:** Check server health, capacity, and any queued or failed tasks.

---

## 2. How `easorar.com` and `<tenant>.easorar.com` Work Together

Think of the platform as **one headquarters** and **many separate customer offices**:

| Address | What It Is | Who Uses It |
|---|---|---|
| **`easorar.com`** *(Master)* | Your central control panel. This is where you manage plans, customers, contracts, billing, servers, signups, and support. | **You** (Platform Admin & Easorar Support). Customers only see the public signup page and their portal (`/my/instances` and `/my/invoices`). |
| **`<tenant>.easorar.com`** *(Dynamic Customer Workspaces)* | A separate, private workspace created automatically whenever a customer signs up and picks a web address (for example, choosing `sunrise` creates `sunrise.easorar.com`). Each workspace has its own users, data, and apps. | **Each individual customer** and their team (plus Easorar Support when helping them). |

### How You Manage Any `<tenant>.easorar.com` From `easorar.com`
You do not need to remember customer passwords or log into each server manually. Everything happens from **`easorar.com` → Easorar SaaS → Tenants → *(pick the customer)***:

| Scenario | What You Do on `easorar.com` |
|---|---|
| Check what the customer sees or help them with daily work | Click **One-Click SSO Login** — opens `<tenant>.easorar.com` directly as the customer's main user. |
| Install, upgrade, or troubleshoot apps inside the workspace | Click **Support Login (Apps)** — opens `<tenant>.easorar.com` as **Easorar Support** with access to the **Apps** menu *(logged in Support Audit Log)*. |
| Give a customer the new apps from a plan upgrade | Change their **Subscription Plan** (or update the plan itself) and click **Sync Plan Modules**. |
| Check how many seats/users the customer is using | Click **Audit Users**. |
| Save a safety copy before a big change | Click **Backup Now** (monitor under **Audit Jobs**). |
| Refresh a workspace after a server or setting update | Click **Restart**. |
| Pause a workspace (e.g., overdue invoice or customer request) | Click **Suspend** — users can no longer log into `<tenant>.easorar.com`. |
| Bring a paused workspace back online | Click **Resume** (or wait — paying an invoice in `/my/invoices` resumes it automatically). |
| Remove a test or cancelled workspace | Click **Delete Instance** (takes a safety backup first, then removes the workspace). |

---

## 3. Who Can Do What (Including the Customer's First User)

### 3.1 On `easorar.com` (Master Dashboard)
| Role | Who It Is For | What They Can Do |
|---|---|---|
| **Administrator** | Platform Owners & Operations | Access Tenants, Contracts, Plans, Host Servers, Audit Jobs, Database Templates, and Module Catalog. |
| **Easorar Support** | Support Team | Everything an Administrator can do, **plus** the **Support Login (Apps)** button, **Sync Plan Modules** button, and the **Support Audit Log**. |
| **Customer** | Subscribed Businesses | Visit the customer portal (`/my/instances`) to see their workspace, launch it with one click, and view/pay invoices (`/my/invoices`). |

### 3.2 Inside `<tenant>.easorar.com`: What the First User Created During Onboarding Can & Cannot Do
When a customer signs up (e.g. `agbara@gmail.com` on `agbara.easorar.com`), the platform automatically creates their **first user** as the workspace's **Workspace Admin**. That user is designed to run the business safely without accidentally breaking the workspace or bypassing their plan.

| Action Inside `<tenant>.easorar.com` | Can the First Tenant User Do It? | If Not, Who Handles It? |
|---|---|---|
| Use all apps included in their plan (Sales, Accounting, Purchase, Inventory, POS, etc.) | **Yes** | — |
| Open **Settings** and change configuration for their installed apps | **Yes** *(for apps where they hold Administrator access)* | — |
| Update company name, logo, address, currency, and outgoing email | **Yes** | — |
| Add, edit, or archive team members up to their plan's user limit | **Yes** | — |
| Assign app roles (User / Administrator) to their team members | **Yes** | — |
| Add more users **beyond** their plan's user limit | **No** | **Master Admin** (upgrade the plan / contract user limit on `easorar.com`) |
| See or open the **Apps** menu | **No** | **Easorar Support** (via **Support Login (Apps)** on `easorar.com`) |
| Install, upgrade, or uninstall apps (or toggle options in Settings that install new apps) | **No** | **Easorar Support** (via **Sync Plan Modules** or **Support Login (Apps)** on `easorar.com`) |
| Switch any user's **Role** to full **Administrator** (platform-level system access) | **No** | **Easorar Support** only |
| Edit or remove the hidden **Easorar Support** account | **No** | Protected automatically by the platform |
| Change their subscription status, expiry date, or plan directly | **No** | **Customer** pays invoices in `/my/invoices` or **Master Admin** updates the contract/plan on `easorar.com` |
| Back up, restart, suspend, resume, or delete their workspace | **No** | **Master Admin** (from **Easorar SaaS → Tenants** on `easorar.com`) |

---

## 4. First-Time Setup Checklist
Complete these steps once before inviting customers (or running your first test signup):

1. **Check Company & Invoicing**
   - Open **Settings → Companies** and confirm your company name and currency.
   - Open **Accounting → Configuration → Journals** and confirm you have a **Sales** journal for customer invoices.
2. **Turn On Support Access for Your Account**
   - Open **Settings → Users & Companies → Users**.
   - Select your user account (or **Administrator**).
   - Enable **Easorar Support (Tenant Apps Access)** and click **Save**.
   - Refresh the browser — this unlocks **Support Login (Apps)**, **Sync Plan Modules**, and **Support Audit Log**.
3. **Check Your Host Server Is Online**
   - Open **Easorar SaaS → Configuration → Host Servers**.
   - Open your server record and verify **Server Name**, **Agent API URL**, **Agent Secret Key**, and **Max Tenants Capacity**.
   - Click **Test Connection (Ping)**. The **Agent Health** status should show **Online**.
4. **Review Starting Plans & Templates**
   - Open **Easorar SaaS → Configuration → Database Templates** to see the starting workspace templates available on your server.
   - Open **Easorar SaaS → Configuration → Module Catalog** to see the apps you can bundle into plans.
   - Open **Easorar SaaS → Plans** to review the plans already available for signup.

---

## 5. Map of the Easorar SaaS Menu
| Menu Path | What You Use It For |
|---|---|
| **Easorar SaaS → Tenants** | See every customer workspace, create a test workspace manually, log in, add apps, back up, restart, suspend, resume, or delete. |
| **Easorar SaaS → Contracts** | Manage subscriptions, trial dates, renewal dates, user limits, and customer invoices. |
| **Easorar SaaS → Plans** | Create new subscription plans, edit pricing/limits/apps on existing plans, validate modules, or hide old plans. |
| **Easorar SaaS → Configuration → Host Servers** | Register servers, set capacity limits, check **Agent Health**, and see hosted tenants. |
| **Easorar SaaS → Configuration → Audit Jobs** | Track background tasks (setup, backups, suspensions, app installs) and retry failed ones. |
| **Easorar SaaS → Configuration → Database Templates** | Manage the starting workspace templates used when creating new tenants. |
| **Easorar SaaS → Configuration → Module Catalog** | Manage the list of apps available to pick when building a plan. |
| **Easorar SaaS → Configuration → Support Audit Log** | Review a history of every time Support logged into a customer workspace *(Support team only)*. |

---

## 6. Onboarding a New Tenant (Two Ways to Test)

### 6.1 Option A: Test the Public Customer Signup (Self-Service)
This is the exact experience your customers go through:
1. Open the signup page in a browser (for example, in an **Incognito / Private** window so you are logged out).
2. Choose one of your **Active** subscription plans.
3. Fill in:
   - **Company Name** (e.g., `Sunrise Bakery Test`)
   - **Contact Name & Email** (e.g., `test@example.com`)
   - **Password** (at least 8 characters)
   - **Subdomain** (3–23 characters, lowercase letters, numbers, and hyphens only — e.g., `sunrise-test`). The page checks right away whether it is available.
4. Submit the form.
   - A customer record, portal account, subscription contract, and tenant workspace are created automatically.
   - You are taken to a live progress page showing the status move from **Queued → Provisioning → Running** (usually 10–15 seconds).
5. Once it shows **Running**, click **Launch** to jump straight into the new workspace without typing a password again.
6. Back in the Master dashboard, open **Easorar SaaS → Tenants** and **Easorar SaaS → Contracts** to see the new records.

### 6.2 Option B: Create a Tenant Manually From the Dashboard
Great for internal tests, demos, or onboarding a customer yourself:
1. Open **Easorar SaaS → Tenants** and click **New**.
2. Fill in the main details:
   - **Tenant Organization:** Customer or test company name.
   - **Customer:** Pick an existing customer or create one.
   - **Subscription Plan:** Choose the plan (sets the apps, limits, and template).
   - **Host Server:** Pick an **Online** server with free capacity.
   - **Subdomain:** Pick a unique lowercase web address (e.g., `demo-retail`).
   - **Admin Login:** Email address for the workspace's first user.
3. Click **Save**.
4. Click **Provision Instance** in the top bar.
5. Watch the status bar move from **Draft → Queued → Provisioning → Running** (refresh the page or check **Audit Jobs** if you want to monitor progress).
6. Once **Running**, click **One-Click SSO Login** to open the new workspace.

> **Tip for cleaning up tests:** When you're done testing a workspace, open it and click **Delete Instance**. A safety backup is taken automatically before removing the workspace, and its linked contract is cancelled.

---

## 7. Creating & Updating Subscription Plans

Open **Easorar SaaS → Plans** to see all plans.

### 7.1 Create a New Plan
1. Click **New**.
2. Enter a clear **Plan Name** (e.g., `Retail Starter` or `Poultry Farm Pro`).
3. Fill in **Pricing & Terms**:
   - **Plan Code:** A short unique code (e.g., `PLAN-RETAIL-TEST`).
   - **Monthly Price:** Subscription price charged per billing cycle.
   - **Billing Recurrence:** Choose the billing cycle (for example, Monthly or Yearly).
   - **Trial Days:** Free trial length for new signups (set `0` for no trial).
   - **Active:** Keep checked so the plan appears on the signup page.
4. Fill in **Limits & Provisioning**:
   - **Included Internal Users:** Starting user limit given to new customers on this plan.
   - **Maximum Allowed Users:** Upper seat cap allowed on this plan.
   - **Container RAM Limit** & **Container CPU Limit (vCPU):** Workspace size/resources.
   - **Database Template** (or **Template DB Name**): The starting workspace template used for new signups.
   - **Default Modules:** Pick the apps to include from the dropdown tags. Choosing tags automatically fills in **Bundled Modules**.
5. Click **Save**.
6. Click **Validate Modules** in the top bar to confirm the selected apps are valid and ready for provisioning.

### 7.2 Update an Existing Plan
1. Open **Easorar SaaS → Plans** and click the plan you want to change.
2. Adjust what you need — for example:
   - Update **Monthly Price**, **Trial Days**, or **Billing Recurrence**.
   - Increase **Included Internal Users** / **Maximum Allowed Users**.
   - Adjust **Container RAM Limit** or **Container CPU Limit (vCPU)**.
   - Add or remove apps under **Default Modules**.
3. Click **Save** and click **Validate Modules** if you changed apps.

**What happens after you update a plan:**
- **New signups** automatically get the updated plan settings and apps right away.
- **Existing customers** on that plan keep what they already have until you update them:
  - To push newly added apps to an existing customer, open their workspace under **Easorar SaaS → Tenants** and click **Sync Plan Modules**.
  - If you **removed** an app from the plan, clicking **Sync Plan Modules** will **not** delete it from existing customers — it flags **Module Mismatch** so you can review it manually with the customer and protect their data.

### 7.3 Hide / Retire a Plan
Instead of deleting a plan that existing customers still use:
1. Open the plan under **Easorar SaaS → Plans**.
2. Uncheck **Active** and click **Save**.
3. Existing customers stay untouched, and the plan will no longer show up for new signups.

### 7.4 Add New Apps to the Module Catalog
If an app isn't listed when you edit **Default Modules** on a plan:
1. Open **Easorar SaaS → Configuration → Module Catalog**.
2. Click **New**, enter the app's details, and click **Save**.
3. Go back to **Easorar SaaS → Plans** and select it under **Default Modules**.

---

## 8. Day-to-Day Workspace Management (Tenants)

Open **Easorar SaaS → Tenants** and select any workspace. The buttons across the top depend on the workspace's current status:

| Button | When It Shows | What It Does |
|---|---|---|
| **Provision Instance** | Draft / Failed | Starts building the workspace on the selected host server. |
| **One-Click SSO Login** | Running | Signs you straight into the workspace as the customer's main admin (no password needed). |
| **Support Login (Apps)** | Running *(Support only)* | Signs you in as **Easorar Support** with access to the **Apps** menu. Automatically logged in **Support Audit Log**. |
| **Sync Plan Modules** | Running *(Support only)* | Installs any apps included in the customer's plan that aren't active yet, then restarts the workspace briefly. |
| **Audit Users** | Running | Checks the active user count on the customer's workspace. |
| **Backup Now** | Running | Creates a backup copy in the background (check progress in **Audit Jobs**). |
| **Restart** | Running | Restarts the customer's workspace (useful after configuration updates). |
| **Suspend** | Running | Temporarily pauses the workspace so users cannot log in. |
| **Resume** | Suspended | Brings a paused workspace back online. |
| **Delete Instance** | Any status except Draft / Deleted | Takes a safety backup, then permanently removes the workspace and cancels its contract. |

**Key details on the workspace screen:**
- **Subscription Details:** Customer, **Subscription Plan**, **Host Server**, and linked **Contract**.
- **Instance Identity & Routing:** **Subdomain**, **Tenant ID**, and clickable **Instance URL**.
- **Infrastructure State:** Database/container info, **Admin Login**, **Installed Plan Modules**, and **Module Mismatch** (shows up if the customer has extra apps after a plan downgrade).

---

## 9. Adding Apps to an Existing Workspace

Customers cannot install apps themselves — the **Apps** menu is reserved for Easorar Support. You have **two ways** to add apps after onboarding:

### Before You Start
1. Confirm your Master user has **Easorar Support (Tenant Apps Access)** turned on under **Settings → Users & Companies → Users**. Refresh the tenant page after saving.
2. Confirm the workspace status is **Running**. (Click **Resume** first if it is **Suspended**.)
3. For major apps (like Accounting, Inventory, or Point of Sale) on a live customer, click **Backup Now** first.

### Option A: Sync Plan Modules (Recommended for Plan Apps)
Use this when the app is part of the customer's subscription plan (or when upgrading their plan):
1. **Update the plan:**
   - **Add to the current plan:** Open **Easorar SaaS → Plans**, open their plan, add the app under **Default Modules**, click **Save**, and click **Validate Modules**.
   - **Or upgrade this customer to a bigger plan:** Open **Easorar SaaS → Tenants**, open the customer, change **Subscription Plan**, and click **Save**. Update their **Contract** price and user limit if needed.
2. On the customer's tenant form, click **Sync Plan Modules**.
3. Wait for installation to finish — the workspace restarts briefly when complete.
4. Refresh the page and confirm:
   - The new app appears under **Installed Plan Modules**.
   - A confirmation note appears in the message history on the right.
   - Click **One-Click SSO Login** to verify the app appears in the customer's Home Menu.

> **On downgrades:** Existing apps are **never** uninstalled automatically. **Module Mismatch** is ticked and the extra apps are listed for manual review so no customer data is lost.

### Option B: Support Login (Apps) (For One-Off Installs)
Use this for a quick single-customer install or upgrade without changing their plan:
1. Open **Easorar SaaS → Tenants** and click the **Running** workspace.
2. Click **Support Login (Apps)**. (This records the session in **Support Audit Log**.)
3. Inside the customer's workspace, open **Apps**.
4. Search for the app. If you don't see it, clear the default **Apps** filter in the search bar.
5. Click **Activate** to install, or open the card menu (**⋮**) and click **Upgrade**.
6. Wait for the page to reload — the app is ready immediately.
7. Back on the Master tenant record, leave a short note in the message history so your team knows this extra app was added manually (one-off installs aren't automatically listed under **Installed Plan Modules**).

> **Note:** Core platform apps (the Easorar theme and client bridge) are protected and cannot be uninstalled.

---

## 10. Contracts, Trials, Invoices & Renewals

Open **Easorar SaaS → Contracts** to manage subscriptions:
- **Statuses:** **Draft → Trial → Open → Suspended / Expired / Cancelled**.
- **Dates & Terms:** Track **Start Date**, **Next Invoice Date**, **End Date**, and **User Limit**.
- **Create an Invoice:** Open a contract and click **Create Invoice**. Click the **Invoices** smart button at the top right to view all linked invoices.
- **Automatic Renewals:** Renewal invoices are also generated automatically 3 days before expiry.
- **When a Customer Pays:** Once the customer pays via their portal (`/my/invoices`), the subscription **End Date** extends automatically and any paused/expired workspace resumes right away.

---

## 11. Monitoring Servers, Jobs & Support History
- **Host Servers (`Easorar SaaS → Configuration → Host Servers`):**
  - Check **Agent Health** (**Online** / **Degraded** / **Offline**).
  - Watch **Current Tenants** vs. **Max Tenants Capacity** so new signups always have room.
  - Open the **Hosted Tenants** tab to see every customer living on that server.
  - Click **Test Connection (Ping)** anytime you want to refresh server health.
- **Audit Jobs (`Easorar SaaS → Configuration → Audit Jobs`):**
  - Shows queued, running, completed, and failed background tasks (workspace creation, backups, suspensions, app installs).
  - If a task fails, open it to read the error note, fix the cause (for example, bringing the server back online), and click **Retry Job**.
- **Support Audit Log (`Easorar SaaS → Configuration → Support Audit Log`):**
  - Shows who used **Support Login (Apps)**, which customer workspace they entered, and when.

---

## 12. 5-Minute End-to-End Test Walkthrough
Try this sequence to verify everything works smoothly on your setup:
1. Confirm your **Host Server** shows **Online** and your user has **Easorar Support (Tenant Apps Access)** enabled.
2. Under **Easorar SaaS → Plans**, duplicate or create a test plan (e.g., `Test Starter`), set a 14-day trial and 5 users, pick a template and 2–3 apps, save, and click **Validate Modules**.
3. Open the public signup page in an Incognito window and sign up with that test plan using a unique subdomain (e.g., `my-test-01`).
4. Watch the workspace go from **Queued → Provisioning → Running**, then click **Launch** to enter it.
5. In Master, open **Easorar SaaS → Tenants → my-test-01**:
   - Try **Backup Now** and check **Audit Jobs** until it finishes.
   - Add another app to `Test Starter`, return to the tenant, and click **Sync Plan Modules** — verify the new app shows up inside the workspace.
   - Try **Support Login (Apps)** and confirm your visit appears in **Support Audit Log**.
   - Try **Suspend** and then **Resume**.
6. In **Easorar SaaS → Contracts**, open the test contract and click **Create Invoice** to verify billing works.
7. When finished, click **Delete Instance** on the test tenant to clean it up.

---

## 13. Common Questions & Fixes
| Problem | What To Do |
|---|---|
| I don't see **Sync Plan Modules**, **Support Login (Apps)**, or **Support Audit Log** | Open **Settings → Users & Companies → Users**, turn on **Easorar Support (Tenant Apps Access)** on your account, save, and refresh. |
| New plan doesn't show up on the signup page | Make sure **Active** is checked on the plan under **Easorar SaaS → Plans**. |
| My plan change didn't update an existing customer | Plan edits apply immediately to new signups. For existing customers, open their tenant and click **Sync Plan Modules**. |
| **Module Mismatch** is ticked after changing a plan | The customer still has apps from a bigger plan. Review them with the customer and only remove them manually after a backup if needed. |
| Signup says no server capacity | Open **Easorar SaaS → Configuration → Host Servers**, ping your server, and confirm **Agent Health** is **Online** and **Current Tenants** is below **Max Tenants Capacity**. |
| A background task failed | Open **Easorar SaaS → Configuration → Audit Jobs**, read the error message, fix the underlying issue, and click **Retry Job**. |
| Customer can't see a new app's **Settings** page | Inside the customer's workspace, open **Settings → Users & Companies → Users**, select the customer's admin user, and make sure **Administrator** is picked for that app. |
| Customer's workspace says suspended or expired | Check **Easorar SaaS → Contracts** for an unpaid invoice; once paid (or manually resumed), access returns right away. |
