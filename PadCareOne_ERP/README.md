# PadCareOne ERP

An Odoo-20-inspired ERP for PadCareOne: masters, customer & sales-order onboarding, post-onboarding order
operations (renewals, voids, short close), role-based access, and a CEO exception desk — with an Odoo-style web
client on top of a Python (FastAPI + SQLite) backend that mirrors
Odoo's architecture: ORM models & fields, XML-style view arches, `ir.model.access` ACLs, `ir.rule` record rules,
`res.groups` with implied groups, `ir.sequence`, `ir.attachment`, `mail.thread` chatter, window/client actions and
the external JSON-2 API.

```
Start PadCareOne ERP.bat   ->  http://127.0.0.1:8069/
```

- **Stack:** Python 3.11+ (3.12 tested), FastAPI, Uvicorn, SQLite (WAL). No Node/Java/other services required.
- **Frontend:** vanilla JS single-page Odoo-style web client (no build step) served by the same FastAPI app.
  The brand layer follows the PadCare Labs website (warm cream canvas, teal primary, red/leaf accents, Raleway type,
  pill buttons, rounded cards, ripple + pointer-parallax motion, reduced-motion support). The login page is a single
  calm card with the PadCare logo, username/password (show-hide toggle) and one-click demo role chips.

---

## 1. Quick start

### Windows one-click

Double-click **`Start PadCareOne ERP.bat`** in this folder. It finds a local Python 3 interpreter, installs the two
dependencies from `requirements.txt` on first run, starts the server on `http://127.0.0.1:8069/` and opens your browser.

### Manual

```powershell
cd C:\Users\Lenovo\Downloads\PadCareOne_ERP
python -m pip install -r requirements.txt
python -m server.main
```

If `python` is not on your PATH use the full path, e.g.
`& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m server.main`.
Always start the server as the module `server.main` (not `python server/main.py`) from the project root.

| Environment variable | Default | Purpose |
|---|---|---|
| `PADCARE_PORT` | `8069` | HTTP port (bound to `127.0.0.1`) |
| `PADCARE_DB` | `server/data/padcareone.db` | SQLite database file (created and seeded automatically) |
| `PADCARE_NO_DEMO` | unset | Set to `1` to skip demo business data on first bootstrap (users/groups/ACLs are always created) |
| `PADCARE_PYTHON` | auto-detected | Full path to `python.exe` used by the `.bat` launcher |

On first start the database is created, the security data (groups, users, ACLs, record rules, sequences) is installed
and the demo data set is seeded. To restore the demo data later: **Settings → Demo Data → Reset demo data** (admin) or
call `padcare.demo.reset_demo()`.

---

## 2. Demo logins

All demo users share the password **`padcare@123`**.

| Login | Name | Role (group) | Typical use |
|---|---|---|---|
| `admin` | PadCareOne Administrator | Administrator (`padcareone.group_admin`) | Everything incl. Settings, masters, security screens, demo reset |
| `onboarding` | Meera Joshi | Onboarding Team (`padcareone.group_onboarding`) | Create customers & Sales Orders, drive all onboarding stages and post-onboarding operations (renewals, voids, short close), request CEO exceptions |
| `legal` | Arjun Mehta | Legal Team (`padcareone.group_legal`) | Legal stage: agreement path, contract dates, documents, TAT, Legal exception requests |
| `cs` | Sneha Kapoor | CS Team (`padcareone.group_cs`) | CS stage: verification checklists, KYC docs, proof of onboarding, CS exception requests |
| `finance` | Neha Kulkarni | Finance Team (`padcareone.group_finance`) | Finance stage: GSTIN/PAN, invoice docs, readiness, Finance exception requests |
| `ceo` | Rohan Deshmukh | CEO (`padcareone.group_ceo`) | CEO Exception Requests inbox (approve / reject with remark) and **Short Close approvals / rejections** |

Each user can change their name, email, job title, phone and password, and generate/revoke personal API keys from
the avatar menu → **Profile**.

---

## 3. Roles & access

Security is enforced on the **server** (ORM ACL + record rules) and reflected in the UI (menus, actions, fields,
buttons). Functional roles imply `base.group_user` (Internal User); Administrator is a separate super-role.

| Capability | Onboarding | Legal | CS | Finance | CEO | Admin |
|---|:--:|:--:|:--:|:--:|:--:|:--:|
| Apps in the top bar | Onboarding, Customer, Sales Orders, Masters | Onboarding, Customer, Sales Orders, Masters | same | same | same (+ CEO Exception Requests menu) | + Settings |
| **Customer** menu (Logo, IFM, Customer, Sales Orders, Renewal Orders, Void Orders, Short Close) | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| New Customer / New Sales Order wizards | ✔ | – | – | – | – | ✔ |
| Masters CRUD (Logo, IFM, Product, Agreement, Address) | read, create, write (no delete) | read | read | read | read | full (incl. delete) |
| Customer / Sales Order edit | ✔ (no delete) | read | read | read | read | full |
| Renewal / Void / Short Close records | create + edit drafts, run workflows | read | read | read | read | full |
| Short Close approve / reject | – | – | – | – | **✔** | ✔ (super-role)* |
| Onboarding records visible | all | all | only after **Legal approved** | only after **CS approved** | all | all |
| Edit / approve stage | Legal, CS, Finance | Legal | CS | Finance | – | bypasses field guards* |
| Request / withdraw stage exception | any active stage | Legal (if active) | CS (if active) | Finance (if active) | – | any active stage* |
| CEO Exception Requests inbox | – | – | – | – | ✔ | ✔ |
| Decide (approve/reject) exceptions | – | – | – | – | **✔ only** | **✘ (strictly CEO)** |
| Settings: Users & Roles, Access Groups, ACL, Record Rules, Sequences, Demo Data | – | – | – | – | – | ✔ |
| Exceptions visible | all | Legal requests only | CS requests only | Finance requests only | all | all |

\* The Administrator bypasses ACL/record rules for ordinary business operations, but **not** the CEO-only exception
rule: `padcare.exception.action_decide` checks for the CEO group explicitly and rejects everyone else with
`AccessError: Only the CEO can decide exception requests.` Short Close decisions use the standard Odoo
`user_has_group(..., allow_admin=True)` check, so the CEO **and** the Administrator super-role may approve or reject;
Onboarding, Legal, CS and Finance are always rejected with `AccessError`. The admin menu screens (Users, Groups,
ACLs, Rules, Sequences, Demo Data) are additionally gated at action level.

Other security details:

- Passwords are stored as salted **PBKDF2-SHA256** hashes. Sessions use a random token in an **HttpOnly** cookie
  (`session_id`, 7 days) stored in `web_sessions`; logout deletes it.
- Model-level rights live in `ir.model.access` (one row per model × group — browse them in **Settings → Access Rights**).
- Record-level rules live in `ir.rule` with JSON domains, e.g. *CS Team sees only legally approved records*
  `[["legal_approved","=",true]]`, *Finance Team sees only CS-approved records* `[["cs_approved","=",true]]`, and
  per-stage visibility of exception requests.
- System-managed fields (`stage`, `legal_approved`, `cs_approved`, `fin_approved`, approval audit fields, sync flags)
  cannot be written directly through the API — approvals only happen through the stage approval methods, which check
  role, active stage, exception state and the full checklist.
- Users are deactivated (`Active` = off) rather than deleted; Administrator has create/write on `res.users` but no
  unlink.
- API keys (`pc_…`) are stored hashed (`key_hash`, prefix only in clear), are scoped `rpc`, expire after **1–90 days**
  and can be revoked at any time.

---

## 4. What the app does

### Apps & menus

| App | Menu items |
|---|---|
| **Onboarding** | Dashboard (KPIs + stage pipeline + quick actions), Onboardings, CEO Exception Requests (visible to CEO; admin can also open it), Activity feed |
| **Customer** (all roles) | Group **Customer**: **Logo**, **IFM**, **Customer**, New Customer wizard (Onboarding Team), **Sales Orders**, New Sales Order wizard (Onboarding Team), **Renewal Orders**, **Void Orders**, **Short Close** |
| **Sales Orders** | Sales Order Master, New Sales Order wizard (Onboarding Team) |
| **Masters** | Logo Master, Client IFM Master, Product Master, Agreement Master, Address Registry |
| **Settings** (admin) | Users & Roles, Access Groups, Access Rights (ACL), Record Rules, Sequences, Demo Data |

Every app the signed-in user can access is rendered as its own dropdown button in the top bar (Odoo 18/20 style
app menus) instead of hiding apps behind a launcher. Clicking **Customer** opens the **Customer** submenu group with
Logo, IFM, Customer, Sales Orders, Renewal Orders, Void Orders and Short Close (plus the two creation wizards for
Onboarding/Admin); the menu works for every role, while the two wizards stay role-gated. The **▦** launcher, active
app highlight (`activeXmlid`), breadcrumbs, global search, avatar menu (Profile, Activity, admin shortcuts, Logout)
and the URL hash router (`#/action/<xml-id>[/<id|new>]`) are still there, so views remain bookmarkable.

The session payload (`/web/session/authenticate`) exposes both a flat `menus` list per app and, for grouped apps, a
filtered `menu_groups` tree (`[{id, name, children}]`). Server-side, `/web/action/load` and `session.actions` include
the three new actions for every role.

### Master data

- **Logo / IFM / Product / Agreement / Address Registry** — CRUD lists and forms with search, paging, chatter and
  auto-generated sequence codes (`LOGO-0001`, `IFM-0001`, `PRD-0001`, `ADR-1001`, agreements `AGR-…`, amendments
  `AMD-…`).
- **Customer Master** (`CUST-00001…`) — company, contact, acquisition type, address (new or from the registry),
  GST/billing, POC, site details, documents, status (`New → In Progress → Onboarded`), rich chatter with followers.
- **Sales Order Master** (`SO-0001…`) — customer, PO details, products/lines with billing type, qty, rate, tax,
  contract period, sub-site allocation (enable and split quantities per site), totals, state
  (`Submitted → Onboarding → Onboarded`, or `Short Closed` / `Cancelled`), renewal markers
  (`Renewal Order` flag + `Renewal of` link) and workflow buttons: **Start Onboarding** / **Void Order** (submitted),
  **Open Onboarding** / **Create Renewal** / **Short Close** (onboarded). Smart stats show linked onboarding,
  renewals, void requests and short close requests.
- **New Customer** and **New Sales Order** guided wizards (multi-step, validation per step, documents, product lines,
  preview) — available to the Onboarding Team.
- **Onboarding form** — stage banner, stage tabs (Legal / CS Team / Finance / Completions), site checklist, document
  boxes (`ir.attachment`), per-stage checklists with live approve buttons, CEO exception box, and chatter.

### Onboarding workflow

```
Sales Order (submitted) ── Start Onboarding ──► Legal ──approve──► CS Team ──approve──► Finance ──approve──► Completed
                                                   │                  │                   │
                                                   └── CEO exception request (justification) ──► CEO inbox: approve / reject
```

1. **Legal** — choose agreement path (*include in existing agreement scope* / *amendment* / *new agreement*), contract
   period, legal POC, execution date, applicable sites, at least one legal document, TAT. Approval creates or links the
   agreement (`AGR-YYYYMM_<LOGO>_<NNNNN>` / `AMD-NNNN`) and moves the onboarding to **CS**.
2. **CS Team** — verify Customer Master, onboarding POC, Finance POC; add KAM POC, invoice preferences (submission &
   billing type, invoice email), site POC, onboarding date, service requirements, TAT, confirm the Sales Order review;
   upload **Proof of Onboarding**. Approval moves the onboarding to **Finance**.
3. **Finance Team** — verify initial POCs and billing details, enter Finance POC, upload **Invoice submission
   document**, **GST certificate** and **PAN**, enter valid **GSTIN** and **PAN**, invoice readiness, TAT. Approval
   completes the onboarding: customer and Sales Order become **Onboarded**, completion date is set and the
   Completion tab is unlocked.
4. **CEO exceptions** — at any active stage a permitted role can send an exception request with a reason to the CEO
   (who is notified in the CEO inbox). The request can be withdrawn before a decision. The CEO approves or rejects it
   with a remark. A pending request blocks stage approval; an approved exception **waives the stage checklist except
   the hard gates** (Legal still needs an agreement path; CS still needs a valid Finance POC; Finance still needs
   Finance POC, GSTIN, PAN and invoice readiness). Every action is logged in chatter and the Activity feed.
5. **Chatter** — every record has followers, auto logs, field tracking, internal notes and stakeholder messages
   (internal team or external recipient), filters (All / Logs / Notes / Messages / External) and the global Activity page.

### Post-onboarding operations (Customer menu)

Three chatter-enabled models handle what happens after a Sales Order is submitted or onboarded. They are reachable
from the **Customer** app menu and from buttons on the Sales Order form; all records are read-only for Legal, CS,
Finance and CEO, editable/workflow-driven by the Onboarding Team, and full CRUD for the Administrator.

| Model | Sequence | Fields | States |
|---|---|---|---|
| `padcare.renewal.order` | `REN-0001…` | base SO, customer, renewal period (months), new contract start/end, PO details, payment terms, renewal value, quote-sent date, renewed SO, notes | `draft → quoted → renewed`, or `cancelled` |
| `padcare.void.order` | `VOID-0001…` | SO, customer, void reason (`created_mistake`, `duplicate`, `customer_cancelled`, `other`), remarks, void date, voided on/by | `draft → voided`, or `cancelled` |
| `padcare.short.close` | `SC-0001…` | SO, customer, contract start/end, effective closure date, closure reason, remarks, computed **Unserved Days**, submitted on, CEO decision remark, decided on/by | `draft → submitted → approved`, or `rejected` / `cancelled` |

**Renewal Orders.** From an **Onboarded** Sales Order click **Create Renewal** (Onboarding/Admin). A draft
`REN-####` is pre-filled from the base order: renewal months = base contract months, new start = day after the
base contract end, new end = start + months − 1 day, renewal value = base total, same customer and payment terms.
Only one open (draft or quoted) renewal is allowed per Sales Order. While draft, the Onboarding Team can edit the
term (changing months or start date recomputes the end date), value, PO details, payment terms and notes.
**Send Quote** moves it to *Quote Sent* (records `quote_sent_on`); **Confirm Renewal** then creates a **new
`SO-####`** in `Submitted` state flagged `is_renewal = true` and linked via `renewal_of_id` to the base order, with
all product lines copied (qty, rate, billing type), contract term set to the renewal term and totals recomputed.
The renewal becomes *Renewed* with `renewed_order_id`, while the base Sales Order stays *Onboarded* and records
the renewal in its chatter. Confirmed renewals cannot be cancelled; **Cancel** is available while draft or quoted.

**Void Orders.** Only a **Submitted** Sales Order with **no onboarding record** can be voided. Click **Void Order**
on the Sales Order (or create from the Void Orders list) → draft `VOID-####`; pick the void reason and add remarks.
**Confirm Void** cancels the Sales Order (`state = cancelled`), sets the void date/voided on/by and moves the void
request to *Voided*; a second confirmed void or an open draft is rejected by validation. **Cancel** is available
only while draft. Once processed the record is locked.

**Short Close.** From an **Onboarded** Sales Order click **Short Close** → draft `SC-####` copying the contract
start/end from the order; one open (draft/submitted) request per Sales Order. Enter the **Effective Closure
Date** (must fall between contract start and end) and reason; **Unserved Days** is computed as
`contract_end − effective_date`. **Submit for Approval** requires an effective date and moves the request to
*Pending Approval* (`submitted_on` set, record locked, no Onboarding actions). The **CEO** (or Administrator via
the super-role) approves or rejects from the buttons on the form: **Approve** (API: optional `remark`) marks the
Sales Order **`short_closed`**; **Reject** opens a prompt for a mandatory reason (non-empty `remark` required by
the server, including over the API) and leaves the Sales Order *Onboarded*, so a fresh short close can be raised
later. `decision_remark`, `decided_on` and `decided_by_id` are
stored for both outcomes; **Cancel** is only possible while draft.

All three models have chatter (followers, auto logs, tracked fields, internal notes) and log mirror entries onto
the related Sales Order. System fields (`name`, state, computed/audit fields) are rejected with `AccessError` when
written directly by a non-superuser; non-draft records reject edits with `UserError`. No new `ir.rule` records are
needed — access is governed by `ir.model.access` (same read-only-across-roles + Onboarding RWC + Admin CRUD pattern
as the master data).

### Demo data (seeded)

7 logos, 7 client IFMs, 8 addresses, 5 products, 5 agreements, 6 customers (`CUST-00001…00006`), 6 Sales Orders
(`SO-0001…0006`), 5 onboardings, 1 pending exception and post-onboarding samples:

| Onboarding | Customer | Stage | Notes |
|---|---|---|---|
| `ONB-0001` | NovaTech Systems Pvt Ltd | Completed | full trail |
| `ONB-0002` | Shree Balaji Hospitals | CS Team | ready for CS verification |
| `ONB-0003` | GreenLeaf Foods | Finance Team | ready for Finance |
| `ONB-0004` | Orbit Corp Services | Completed | full trail |
| `ONB-0005` | Deccan Retail Ventures | Legal | has a **pending Legal exception** from `SO-0006` |

| Order-ops record | Sales Order | State | Notes |
|---|---|---|---|
| `REN-0001` | `SO-0001` — NovaTech | Quote Sent | renewal 2028-01-01 → 2028-12-31, ready for **Confirm Renewal** (Onboarding) |
| `VOID-0001` | Kaveri (submitted) | Draft | ready for reason/remarks + **Confirm Void** (Onboarding) |
| `SC-0001` | Orbit (onboarded) | Pending Approval | effective 2027-06-30, 184 unserved days; ready for CEO **Approve / Reject** |

**Settings → Demo Data → Reset demo data** wipes business records, chatter and attachments and restores this seed;
users, groups, security data, sequences, sessions and API keys are kept.

---

## 5. Odoo 20 architecture mapping

The goal was to build the backend and UI the way Odoo does, not just imitate the look.

| Odoo concept | PadCareOne ERP implementation |
|---|---|
| Addon modules / models / fields | `server/addons/*.py`: `BaseModel` subclasses with `_name`, `_order`, typed fields (`Char`, `Text`, `Integer`, `Float`, `Monetary`, `Boolean`, `Date`, `Datetime`, `Selection`, `Many2one`, `One2many`, `Many2many`, `JsonList`, `VirtualField`), automatic `create_uid/create_date/write_uid/write_date`, `active` archiving, recordset methods and model-level `@api_model` methods (`server/orm.py`) |
| ORM operations | `search`, `search_count`, `search_read`, `web_search_read` (offset/limit/order → `{length, records}`), `web_read`, `read`, `web_new`, `fields_get`, `default_get`, `name_search`, `create`, `write`, `unlink`, `exists`, `browse`; domain operators `= != > >= < <= like ilike in not in` incl. dotted Many2one paths |
| Model hooks | `_prepare_create_vals`, `_after_create`, `_check_write`, `_prepare_vals`, `_after_write`, `_check_unlink` (used for guards, validations, logs) |
| `ir.model.access` | Table seeded per model × group (read/write/create/unlink booleans), enforced by `check_access` on every ORM operation; browsable/editable in Settings |
| `ir.rule` (record rules) | Table with `domain_force` JSON domains + group M2M; rules of different groups are OR-ed, global rules AND-ed (`apply_record_rules`); editable in Settings |
| `res.groups` + implied groups | `res_groups`, `res_groups_implied_rel`, `res_groups_users_rel`; functional groups imply `base.group_user`; `user_has_group(env, code, allow_admin=True)` |
| `res.users` | Extended with job title, phone, PBKDF2 password, groups, profile/password/API-key methods; `role_summary` computed field |
| `ir.sequence` | `ir_sequence` rows with prefix/suffix/padding/next_number `next_by_code()`; browsable in Settings |
| `ir.attachment` | Attachment metadata + base64 storage, generic `res_model/res_id/res_field` linking, download via `/web/content/<id>` with session + ACL checks |
| `mail.thread` / `mail.message` / tracking | `MailThreadMixin` adds followers, `_log_event`, `message_post`, tracked field diffs (`mail.tracking.value`), `get_activity`; chatter UI in `chatter.js` |
| Views & actions (XML → arches) | View arches are XML strings in `server/addons/ui_*.py` (list + form, notebook pages with `groups=`, header buttons with `groups=`/`invisible=` and an optional `prompt` attribute for `window.prompt` arguments, smart stats, `pc-*` widgets) parsed by `web/static/js/form.js`, `list.js` and widget modules. `ui_order_ops.py` holds the Renewal / Void / Short Close views and the `padcareone.action_renewal_orders`, `action_void_orders`, `action_short_closes` window actions |
| Menus / window & client actions | `padcare_data.py` defines apps, menus (with group gating), grouped submenus (`menu_groups`, e.g. **Customer → Logo, IFM, Customer, Sales Orders, Renewal Orders, Void Orders, Short Close**), window actions (`ir.actions.act_window` with embedded views) and client actions (`ir.actions.client`: dashboard, wizards, CEO inbox, activity, demo); `/web/action/load` enforces read access **and** action group gating |
| Session / web client | `/web/login`, `/web/session/authenticate`, `/web/session/logout`, JSON-RPC `/web/dataset/call_kw`, Odoo-style shell (`webclient.js`): always-visible app dropdown buttons (one per allowed app, showing its menus / submenu groups), launcher, breadcrumbs, hash router, list/form views, modals, toasts, chatter, profile dialog with security & API keys |
| External JSON-2 API | `POST /json/2/<model>/<method>` with bearer API key, named parameters, optional `ids`, direct JSON result, error payload `{name, message, arguments, context, debug}` |

### Backend layout

```
server/
  main.py            FastAPI app: pages, session auth, call_kw, JSON-2, action/load, attachments, static files
  db.py              SQLite connection helper (WAL, default DB path / PADCARE_DB)
  orm.py             ORM: field types, BaseModel/RecordSet, Env, ACL, record rules, schema management
  rpc.py             RPC dispatch for call_kw and the external JSON-2 API
  errors.py          Odoo-style exception hierarchy (UserError, ValidationError, AccessError, MissingError, NotFoundError, Unauthorized, SessionExpired)
  seed.py            Bootstrap: schema, security install, demo seed
  addons/
    base.py            res.users, res.groups, ir.model.access, ir.rule, ir.sequence, ir.attachment, res.api.key
    mail.py            mail.message, mail.tracking.value, mail.followers, MailThreadMixin (chatter)
    padcare_common.py  shared constants, validators, sequence helper
    padcare_models.py  imports the business addons
    padcare_masters.py padcare.logo, padcare.ifm, padcare.address, padcare.product, padcare.agreement
    padcare_customers.py padcare.customer (+ creation wizard validation)
    padcare_sales.py   padcare.sale.order, padcare.sale.order.line, padcare.so.allocation (+ SO wizard)
    padcare_onboarding.py padcare.onboarding, padcare.exception (stages, checklists, approvals, exceptions, documents)
    padcare_order_ops.py padcare.renewal.order, padcare.void.order, padcare.short.close (workflows, validation, locks)
    padcare_data.py    menus, apps/submenus, actions, view registry
    security_data.py   groups, users, ACL matrix, record rules, sequences
    demo.py / demo_seed.py  demo reset + seed data
    ui_*.py            view arches (masters, customers, onboarding, order ops, admin screens)
web/
  index.html, login.html
  static/css/        odoo.css (design tokens & Odoo-style chrome, app dropdown navbar), components.css (views, chatter, widgets),
                     padcare-theme.css (PadCare brand layer: palette, Raleway type, login artwork, pill controls, motion)
  static/js/         orm.js, services.js, fields.js, chatter.js, widgets*.js, form.js, list.js, wizards*.js,
                     profile.js, actions.js, webclient.js, login.js, ui.js (ripple + pointer parallax), app.js
  static/img/        padcare-logo.png (PadCare wordmark used on login and navbar)
  static/fonts/      raleway-latin.woff2, raleway-latin-ext.woff2 (self-hosted Raleway)
tests/               run.py + harness.py + test_01_json2.py + test_02_security.py + test_03_workflow.py + test_04_order_ops.py
```

### RPC surface (web client & integrations)

- `POST /web/session/authenticate` `{login, password}` → session payload (`uid`, `login`, `name`, `email`, `job_title`,
  `groups`, `is_admin`, `role_label`, `apps`, `actions`, `access`, `server_version`, `db`). Each entry in `apps` has
  `id`, `name`, `icon`, `color`, a flat `menus` list and — for the **Customer** app — a filtered `menu_groups` tree.
  `actions` includes the renewal / void / short close window actions for every role.
- `POST /web/dataset/call_kw` `{model, method, args, kwargs}` (JSON-RPC 2.0 envelope) — sends
  `Content-Type: application/json`, like Odoo. Unauthenticated calls return HTTP 401 with
  `odoo.http.SessionExpiredException`.
- `POST /web/action/load` `{action_id: "<xml-id>"}` → action dict with embedded list/form view arches.
- `GET /web/content/<attachment_id>` — file download (session + record access checks).
- `GET /web/version` → `{"version_info":[20,0,0,"final",0,1,0,"PadCareOne ERP"],"version":"20.0-padcareone"}`.
- `GET /` redirects to `/web/login` or `/odoo`; `GET /web/login`, `GET /odoo` serve the SPA pages.

---

## 6. External JSON-2 API

Generate an API key: avatar menu → **Profile → API Keys** → name it, choose duration (1–90 days) and copy the key.
(Same as calling `res.users.action_generate_api_key` on your own user.) Keys are shown only once, expire, and can be
revoked from the same screen.

```bash
# Search
curl -X POST http://127.0.0.1:8069/json/2/padcare.logo/search_read \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" \
  -d '{"domain": [["industry", "=", "Healthcare"]], "fields": ["name", "code"], "limit": 10, "order": "id"}'
# -> [{"id": 3, "name": "...", "code": "LOGO-0003"}]

# Count
curl -X POST http://127.0.0.1:8069/json/2/padcare.logo/search_count \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"domain": []}'

# Create / write / unlink (ids + vals)
curl -X POST http://127.0.0.1:8069/json/2/padcare.logo/create \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" \
  -d '{"vals_list": [{"name": "Zoho Sync Logo", "industry": "Healthcare"}]}'
curl -X POST http://127.0.0.1:8069/json/2/padcare.logo/write \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" \
  -d '{"ids": [8], "vals": {"industry": "Diagnostics"}}'
curl -X POST http://127.0.0.1:8069/json/2/padcare.logo/unlink \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"ids": [8]}'

# Model methods: ids + named parameters, e.g. read the live checklist of an onboarding
curl -X POST http://127.0.0.1:8069/json/2/padcare.onboarding/get_checklists \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"ids": [2]}'

# Post-onboarding operations (the API key's owner needs the matching role)
# Create a renewal draft from an onboarded Sales Order -> {"type":"ir.actions.act_window","res_model":"padcare.renewal.order","res_id":2,...}
curl -X POST http://127.0.0.1:8069/json/2/padcare.sale.order/action_create_renewal \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"ids": [1]}'
curl -X POST http://127.0.0.1:8069/json/2/padcare.renewal.order/action_send_quote \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"ids": [2]}'
curl -X POST http://127.0.0.1:8069/json/2/padcare.renewal.order/action_confirm_renewal \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"ids": [2]}'

# Void a submitted Sales Order (draft -> confirm cancels the Sales Order)
curl -X POST http://127.0.0.1:8069/json/2/padcare.sale.order/action_create_void \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"ids": [5]}'
curl -X POST http://127.0.0.1:8069/json/2/padcare.void.order/action_confirm_void \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"ids": [2]}'

# Short close: raise -> submit (Onboarding) -> CEO approve / reject (remark mandatory for reject)
curl -X POST http://127.0.0.1:8069/json/2/padcare.sale.order/action_create_short_close \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"ids": [4]}'
curl -X POST http://127.0.0.1:8069/json/2/padcare.short.close/action_approve \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"ids": [2], "remark": "Approved by CEO."}'
curl -X POST http://127.0.0.1:8069/json/2/padcare.short.close/action_reject \
  -H "Authorization: bearer pc_your_api_key" -H "Content-Type: application/json" -d '{"ids": [2], "remark": "Continue service."}'
```

Which role can call which workflow method is enforced server-side (not just in the UI): renewal / void / short-close
draft actions require `padcareone.group_onboarding`; short-close approve/reject require `padcareone.group_ceo`
(Administrator passes through the super-role check). Drafts can be created directly with `create`
(`padcare.renewal.order` `{base_order_id}`, `padcare.void.order` `{sale_order_id, reason, remarks}`,
`padcare.short.close` `{sale_order_id, effective_date, reason, remarks}`); every other model field is validated and
the sequence reference is generated automatically.

- **Auth:** `Authorization: bearer <api_key>`. The key acts as its owner user, so ACLs and record rules apply.
  Missing key → `401 werkzeug.exceptions.Unauthorized` (`Missing API key…`); bad/expired/revoked key → `401`
  (`Invalid or expired API key.`).
- **Errors:** `{ "name": "odoo.exceptions.AccessError", "message": "...", "arguments": [...], "context": {...}, "debug": "..." }`
  with HTTP `401` unauthorized, `403` access/record-rule denied, `404` unknown model/method/record, `422`
  validation/user error, `500` unexpected.
- Supported generic methods: `search`, `search_count`, `search_read`, `web_search_read`, `web_read`, `read`,
  `fields_get`, `default_get`, `name_search`, `create` (`vals_list`), `write` (`ids`, `vals`), `unlink` (`ids`).
  Private methods (`_…`), `sudo`, `with_user` etc. are never callable remotely.

---

## 7. Tests

```powershell
cd C:\Users\Lenovo\Downloads\PadCareOne_ERP
python tests/run.py                  # throw-away server + temp DB, fresh seed (about 10 s)
python tests/run.py -v               # verbose
python tests/run.py test_03          # only test_03_*.py
python tests/run.py --url http://127.0.0.1:8069   # against an existing server (MODIFIES its data)
```

`tests/run.py` needs only the Python standard library (`urllib`); it launches `python -m server.main` on a free port
with a temporary SQLite database, waits for `/web/version`, runs the unittest suite and cleans up.

| Module | Coverage |
|---|---|
| `test_01_json2.py` (5 tests) | JSON-2 auth errors, `search_read`/`search_count`, create/read/write/unlink round-trip, ACL 403, validation 422, unknown method 404, admin-only models, key scope/expiry bounds/list/revoke, model methods via JSON-2 |
| `test_02_security.py` (8 tests) | Role sessions & menus, action gating (admin screens, CEO inbox, wizards), bad credentials & logout, ACL matrix, onboarding & exception record rules, **CEO-only exception decision** (admin/onboarding/legal rejected), admin security screens readable |
| `test_03_workflow.py` (4 tests) | Master CRUD + sequences, Legal stage blocked by pending exception → CEO approval → waived checklist → Legal approval creates agreement + chatter, CS approval with proof upload, Finance approval → Completed + customer/SO onboarded, exception request validation / withdraw / reject / audit logs |
| `test_04_order_ops.py` (5 tests) | Customer app/menu (`menu_groups` hierarchy) and new actions open for **every** role; seed records, ACLs, system-field locks; Renewal flow (create → edit term → send quote → confirm creates renewal Sales Order → chatter/duplicate guards); Void flow (create → edit → confirm cancels Sales Order → guards); Short Close flow (effective-date bounds, unserved days, submit, CEO-only approve/reject with mandatory rejection remark → Sales Order `short_closed`) |

Last run of this suite: **22 tests, 22 passed**.

---

## 8. Notes & limitations

- Single-node SQLite database; no background job runner, email delivery or real Zoho/CRM sync — `zoho_*` flags and
  "synced to Zoho" log lines are recorded on the records as in the workflow design.
- Chatter messages are recorded inside the app (internal team / external recipient labels with audience badges);
  nothing is actually emailed.
- Renewal, Void and Short Close are internal workflow records: no PDF quote/credit-note generation, e-signature or
  automatic invoice/contract amendment is produced. Confirming a renewal creates the new Sales Order; approving a
  short close only changes the Sales Order state to `short_closed` (billing/period adjustments remain manual).
  Short close uses a virtual `unserved_days` field derived from `contract_end − effective_date`.
- The top-bar app menus are a custom PadCareOne web-client feature (`menu_groups` in the session payload); they
  are not Odoo's `ir.ui.menu` database table, so menu visibility is gated by the same group rules but is not
  editable from Settings.
- Demo data and demo passwords are for evaluation. Change the passwords (Profile → Security) or create real users
  before any shared deployment; the server binds to `127.0.0.1` only.
- The seeded system user (`__system__`, uid 1) is inactive and cannot log in; it exists for internal ownership.
