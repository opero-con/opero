# Changelog

## 0.3.28 — 2026-12-29

### Added

- Timesheets name the project manager under the Project field, such as "PM: Jane Doe", or say "No PM set" when the project has none

## 0.3.27 — 2026-12-29

### Changed

- New Consultant Task Orders have shorter numbers, such as CT-270101 for the first order of January 2027. The counter restarts each month and is shared by all companies; the Company field shows whose order it is. Existing orders keep their numbers

## 0.3.26 — 2026-12-12

### Changed

- A month's allocations no longer lock after its timesheet cutoff (the 3rd of the next month). Project managers can change or delete any month's allocation, so a timesheet submitted on time but over its month's allocation can be covered and approved. The cutoff still applies to submitting timesheets, which after it only the Time Allocation Manager can do

## 0.3.25 — 2026-12-12

### Added

- Stakeholders have an optional Short Name for the acronym or name an organization is known by, such as EXWASCO. Link fields and the Stakeholder list search by it and show it beside the full name
- Saving a stakeholder shortens a closing Limited to Ltd in its name (LIMITED to LTD in capitals) and says so; Limited elsewhere in a name is kept. Existing names change only when saved

### Changed

- A stakeholder now has one Type, for what it is (such as Utility, Regulator or Association), and Roles, for what it is to Opero (such as Enterprise or Partner), kept in the new Stakeholder Role list. The website's Enterprises and Partners sections, the enterprise Status and the desk Enterprises and Partners links follow roles. On update, Enterprise and Partner, and any type with a Stakeholder Role of the same name, move to Roles, and a stakeholder's one remaining type becomes its Type; a stakeholder with two remaining types stops the update until it is resolved
- The Stakeholder list's first filters are Type and Role

### Removed

- The WASH Personnel consultant roster, with its Expert Profile table and the WASH Expertise Area and WASH Competency Category lists, none of which held records. Contacts lose only their links to the roster

### Fixed

- Mailing list members link to their Contact however they were added (from the Contact, by adding an address to the list, or by import), and existing members are linked on update. Deleting a Contact keeps its subscriptions and moves the link to another Contact with the same email

## 0.3.24 — 2026-12-11

### Changed

- Enterprise becomes Stakeholder, which records every organization and individual Opero works with. Each stakeholder is an Organization or an Individual and has one or more types, such as Enterprise, Utility or Funder, kept in the new Stakeholder Type list. Existing enterprises keep their IDs, contacts, addresses and logos and get the type Enterprise; new stakeholders get IDs starting with S
- The lifecycle Status shows only for stakeholders of type Enterprise
- Partner becomes a stakeholder type, and partners become stakeholders. Each partner keeps its ID, URL (as the stakeholder's Website), logo and website status; a partner whose name gives the same website slug as an existing stakeholder is merged into it, and partners listed twice under the same name become one stakeholder, which keeps its own website and logo and gains the Partner type. The Partner list is removed, and the Site Content Partners links open the Stakeholder list filtered to partners, as Enterprises does for enterprises
- A stakeholder's Website tab lists one row per website section its types give: Enterprises for Enterprise, Partners for Partner. Each row has its own Publish, website status and order, appears in Deploy Center on its own, and deploys with the stakeholder's Deploy button. A type whose row is on the website stays until that row has been unpublished and deployed. The website's enterprises and partners pages are unchanged

## 0.3.23 — 2026-12-11

### Changed

- A Task's Expected Time is shown as Total Budget, read-only, where Total Allocated was, and always holds the Time Budget total, so the project overview's Hours Logged card compares approved hours with the budget ("46% of 150 h expected"). Like Total Allocated before it, it reads in days when the project's budget unit is days. Migrating fills it for existing tasks, replacing any Expected Time typed in by hand
- The Task's Logged Hours is labelled Used (Approved), since it counts approved timesheets only, and follows the hours/days switch alongside Total Budget

### Removed

- The Task's Total Allocated field and its database column, with the unused columns its earlier names and the removed Total Allocated Days left behind. The Time Budget table's Total row still shows the hours allocated, and the project's Allocated Hours is unchanged

## 0.3.22 — 2026-12-11

### Fixed

- A timesheet's day total ("5 of 7 h worked · Thu 3 Dec") counts sheets saved since the form was last open. It is fetched again each time the form is opened or reloaded; before, a form opened earlier in the session kept the hours it first saw

## 0.3.21 — 2026-12-11

### Changed

- A task line in a timesheet's Time Logs no longer shows an overrun: Left stops at 0 h, Allocated is the task's full allocation for the month and Used is all hours on it, so a task with 4 h allocated and 6 h used reads "Left 0 h · Allocated 4 h · Used 6 h". Overruns are the Task's to report
- The button on a Project Rate Factor (Activity Type) reads Personnel Rates instead of Activity Cost per Employee
- The Time Budget table on a Task gives its fixed columns only the width their headers need (Personnel 160 px, Budget 72, Allocated 88, Overrun 78, about 400 px in all instead of up to 510), which still stay in place while the months scroll, and leaves the rest of the width to the months
- Opero no longer sets how Tasks are named; reyal_core names them by year, such as Task-261

### Fixed

- Timesheet hours are checked against the month's task allocation only when the timesheet moves to Submitted. Saving a draft, rejecting and approving are no longer blocked, so a sheet whose task allocation was lowered after it was submitted can still be rejected or approved

## 0.3.20 — 2026-12-11

### Changed

- The Monthly Time Allocation summary is headed Monthly allocation and has a row for the task's whole budget, labelled with the task name, and a row for the person's month across all tasks, by first name ("All Mara's tasks in Dec 2026"), with Budget, Allocated (including this allocation) and Left columns and a unit on each figure ("16 h"); an overrun reads "2 h over" in red
- The Monthly Time Allocation form opens with Personnel and Task side by side, Project fetched under Task, Month, Year and Hours on one line and a shorter Deliverables box with the hint "What these hours deliver"; Company is hidden. The page title reads "Personnel · Task · Dec 2026"
- On a Monthly Time Allocation, picking Personnel first limits Task to the tasks that budget hours for that person
- The Monthly Time Allocation list shows Personnel, Task, Month (as "Dec 2026") and Hours, without the ID column
- The timesheet day total says the hours are worked: "1 of 3 h worked · Mon 7 Dec" (this sheet's hours of all hours worked that day) instead of "Total 1 of 3 h · Mon 7 Dec"
- The timesheet's Monthly allocation table is replaced by a second line under each task in Time Logs: "Left 5 h · Allocated 15 h · Used 10 h" for that task's month, with an overrun as "2 h over" in red. Left comes first so it stays visible when the line is cut short. Used is the hours on other sheets plus this sheet's, so this sheet's hours are no longer shown twice
- Timesheets awaiting approval (workflow state Submitted) now count against the monthly allocation, as approved ones do, both in Used and when a timesheet is saved. A slow approval no longer makes Left look larger than it is, and a second timesheet can no longer be saved into hours a submitted one already claims. Drafts still do not count

### Fixed

- Timesheet entries start at 08:30 again. HR Settings' Timesheet starts at was empty, and Frappe read the empty setting as midnight, so entries were placed from 00:00; the upgrade patch meant to fill in 08:30 missed it for the same reason. An empty setting now means 08:30, and a patch stores 08:30 where it is empty. Unapproved timesheets move to the new start the next time they are saved or approved; approved ones keep their times

## 0.3.19 — 2026-12-10

### Changed

- The timesheet total sits beside Add row under the Time Logs table, as "Total 4 of 9 h · Wed 18 Nov", instead of on a row of its own; on submitted timesheets it shows under the table. The table's label is shortened to "Hours as decimals: 1.5 = 1 h 30 min"
- The timesheet's Monthly allocation table (was Allocations) shows Task and Month in separate columns, renames Submitted to Approved (it counts only approved timesheets) and Remaining to Left, and gives each figure its unit ("15 h"); an overrun reads "2 h over" in red
- The timesheet Time Logs table gives Task the spare width. On narrow screens From Time and Hours (now headed Hours instead of Hrs) shrink to their content first, then Task shrinks and long task names end in …, instead of the table scrolling sideways. Saved column widths are reset once so everyone gets the new layout
- The cutoff message is titled Submissions cutoff and reads, for example, "Timesheet entries for Nov 2026 were due by Dec 3, 2026. Ask accountants to submit it." The request comment uses the same dates: "Please submit this timesheet for Nov 2026, after its cutoff on Dec 3, 2026."

### Fixed

- The Timesheet Title field is hidden again on the form and removed from the list columns. ERPNext stopped filling it, so it showed as an empty box and a blank column; the employee's name (Personnel) remains the timesheet's title

## 0.3.18 — 2026-12-10

### Added

- When a timesheet is refused as past its cutoff, the message offers Ask the accountant. It posts a comment on the timesheet asking everyone with the Time Allocation Manager role to submit it, with the timesheet's project manager in CC, notifies them through the @mentions, and scrolls to the comment. Asking again for the same months points to the earlier comment

### Fixed

- The timesheet cutoff (the 3rd of the next month) is checked when a timesheet is submitted. Before, it was checked only on approval, which only project managers do, and they were exempt, so late timesheets were never stopped. After the cutoff only the accountant (the Time Allocation Manager role) can submit a timesheet for that month, and the message says to ask the accountant. A timesheet submitted on time can still be approved after the cutoff; changing its entries for a month past the cutoff while it waits for approval also needs the accountant

## 0.3.17 — 2026-12-09

### Changed

- Monthly Time Allocations are no longer submitted. There is one per person, task and month, edited in place: clicking a month on the Task's Time Budget grid edits its hours (in the project's unit) and Deliverables, and clearing both removes the month. Distribute remaining adds to months that already have hours. Every save still keeps months within the task budget and refuses lowering a month below the hours already submitted on timesheets
- A month's allocations lock after its timesheet cutoff, the 3rd of the next month. The new Time Allocation Manager role, for the accountant, can still change them
- When a month would go over the task budget, the message lists past months whose allocation is more than the hours submitted on timesheets, each with a Free link that lowers that month to the hours used. Freeing works in locked months too, since it never goes below what was logged; the grid's month dialog stays open so the user can save again
- On upgrade, cancelled allocations and drafts of a month that already has a submitted allocation are removed, and several allocations for the same month are merged into one with their Deliverables joined. Any other draft becomes a ToDo for the project manager with its hours and Deliverables, then is removed. Saved reports read every allocation instead of only submitted ones

## 0.3.16 — 2026-12-09

### Fixed

- The month figures in Timesheet Report V10 open TTD Summary for that person and month, like the Resource Planner reports, instead of Task Time Distribution Report, which no longer exists. The unused drill-down script for the missing Resource Planner V3 report is removed

## 0.3.15 — 2026-12-09

### Added

- A Consultant Task Order can name the Task it delivers, picked from the order's project, and the Task lists its orders under Connections

### Changed

- Consultant Task is renamed Consultant Task Order, the work order for consultants paid days × rate. Existing orders keep their names, workflow and approval queue
- Task Allocation is renamed Monthly Time Allocation: one person's hours on a task for one month. Existing records, links, permissions and saved reports move to the new name, and the Desk sidebar shows it under Time
- The Task's Time Budget rows are stored as Task Time Budget, renamed from Task Time Allocation, since they hold each person's budget on the task rather than an allocation
- Project Time Allocation and Task Time Distribution are removed, with their tables and the property setters, client and server scripts, Project connection and chart setting that pointed at them. Neither was in use: monthly hours have been entered as Task Allocations since ADR-0005

## 0.3.14 — 2026-12-08

### Changed

- Deploy Center is calmer and more precise. One status line at the top says whether the website is up to date, building, or failed; a failed build shows the reason from its log, what the website still shows, and Rebuild. Changes to deploy are one table of title, type and change (Publish, Update, Unpublish, Remove) with a Select all box; each row opens its diff and Load from website under Changes, and search appears only for long lists. The button reads Deploy and the number ticked, and the confirmation names each change, or counts them when there are more than ten. History shows the last three deploys with Show more; Check GitHub again and Load all from website move to the menu
- Failed-deploy alerts include the reason from the build log

## 0.3.13 — 2026-12-07

### Changed

- Deploy Center is easier to work through: the top shows what the website shows now, or that the last build failed; pending files show their record's website status, can be filtered by status and searched, and can be selected all at once or a group at a time; Show changes opens the diff under the file; a bar at the bottom counts what is selected, and the confirmation summarises the deploy instead of listing every file again. Recent deploys refresh on their own while a build runs

### Added

- Rebuild on a failed website deploy runs its build again on GitHub. The content token needs Actions read and write access

## 0.3.12 — 2026-12-06

### Fixed

- Website deploys move from Building to Live or Failed again. The build status is read from the content repository's deploy workflow run, which a fine-grained token can read with Actions read access; the check run it read before needs a permission those tokens cannot have, so every check was refused and logged as an error

## 0.3.11 — 2026-12-06

### Fixed

- Timesheets on projects that do not track costs submit again: every time log takes its project's rate factor, created when first needed, so ERPNext no longer refuses them with "Activity Type is mandatory". Track costs now only decides whether hours with no personnel rate warn

## 0.3.10 — 2026-12-06

### Changed

- Projects have a Track costs setting, on for projects that already had a rate factor. Saving a project that tracks costs creates its rate factor, each timesheet row takes the rate factor from its project, and the rate factor picker is gone
- Every pull request's Quality check reports the code lines and patches unreleased since the last tag, and whether a release is due
- When a merge to main changes the version, the Tag Release workflow tags it; the GitHub Release is still published from the owner's account

### Fixed

- Timesheets on projects without a rate factor can be submitted. Hours on a costed project with no personnel rate submit with a warning that they are costed at 0

## 0.3.9 — 2026-12-05

### Added

- Hours budgets are enforced (phase 1 of ADR-0018): an allocation that would take a person past their task budget is refused, with how much is left. Amendments that lower hours still submit, and a zero-hour budget row no longer accepts allocations
- Each project has a Budget Unit (Hours or Days), set with a toggle on the Project. Days use the HR Settings standard working hours

### Changed

- The Task shows one Time Budget table: people by month, with Personnel, Budget, Allocated and Overrun frozen (Overrun only when someone is over). A "+" beside each person opens Allocate a month, Distribute remaining, Revise budget and Remove from budget; a "+" in the Total cell adds a person. The table opens in the project's unit, with a switch to the other
- Distribute remaining counts submitted allocations only, fills only months with nothing submitted, starts at this month unless past months are included, warns about drafts, and can submit the allocations or save them as drafts
- "Committed" reads Allocated. Total Allocated shows its unit and sits with Logged Hours, First Log Date and Last Log Date in the Task's Actual section; Total Allocated Days is removed and the log labels drop "(via Timesheet)"
- Task Expected Start and End are edited and stored as whole days

### Fixed

- The Project page no longer crashes on new installs: the Travel Request fields it reads are created
- The Project form no longer resets the hidden Total Project Allocated Hours to 0 on every refresh
- On sites where the Time Budget table landed in the Total Allocated column, it moves back above the Actual section
- Timesheets without a customer are logged in their company's currency, so those on the project of an entity in another currency no longer need an exchange rate from the site currency to submit. Existing drafts are moved to their company's currency

## 0.3.8 — 2026-12-05

### Fixed

- On Frappe v16, System Managers and Inbox Users can open emails, Email Groups, Email Group Members and Newsletters again. Opero's permission checks returned "no objection" in a way v16 reads as a refusal, so only Administrator could open them

### Changed

- Secrets and real bank data are blocked from the repository: a gitleaks pre-commit hook and CI job, with an IBAN rule that allows only example IBANs. The pre-commit config now also checks `.github`
- Pull requests are reviewed automatically, and workflows get a read-only repository token by default

## 0.3.7 — 2026-12-03

### Changed

- The timesheet form follows the order people fill it in: Notes and Zoho sync status sit below Time Logs and the total; User, Sales Invoice and Salary Slip are hidden; Project Rate Factor shows only when the project allows more than one
- The timesheet total is labelled Total and reads "5 of 7 hours on Thu 3 Dec", counting the person's other timesheets that day

### Fixed

- Personnel restricted to their own Employee can open their timesheets, projects and tasks when the Project Manager or a task budget row names someone else

## 0.3.6 — 2026-12-02

### Changed

- OCS employees are numbered `OCS_E.##` (OCS_E01) by company; other companies still follow Personnel Type, and a series chosen by hand is kept
- The self-PR assignment comments once the other checks finish

### Fixed

- Selecting a timesheet task adds its heading to Notes only when Notes is empty, so it no longer lands below notes already written

## 0.3.5 — 2026-11-22

### Added

- Frappe v16 support, with Opero desk navigation for v16
- Guidance for admins uploading publication files
- Asset Capitalizations named by posting month and Tax Rules named by type and validity month
- Irish PPS Number on Employee, checked against Revenue's check character

### Changed

- One person can be an Employee in several companies: only employees shown on the website get a website slug, and an ID series chosen for another company is kept, with `OCS_EMP_.###` added
- Timesheets can run beyond standard working hours
- The cross-entity headline compares a document's entity with the session company and names both
- v16 is the main development line; CI runs ruff lint and format checks on every pull request, and the self-PR assignment waits for the other checks

### Fixed

- Publication deploy ribbons are clearer, and body link validation says how to fix a broken link
- Saved timesheet grid columns are reset
- Links repaired after a partial finance book rename
- Fresh installs create the company display name field and the Employee website and PPS Number fields
- `newsletter` is declared as a bench dependency, so installers that check dependencies accept the app

## 0.3.4 — 2026-10-22

### Added

- Publication-only website access through the standard Blogger role
- Product publication type and in-place PDF renaming
- Draft task allocation capacity preview
- Configurable Timesheet start time in HR Settings
- Yearly sequential ToDo identifiers

### Changed

- Publications preserve rich text formatting and links on the public site, with a simpler editor and optional cover descriptions
- Standard ToDo views replace Flow Hub
- Timesheets require allocation-backed projects

### Fixed

- Publication deploys detect ordered body text, formatting, links, and list changes, and remove fields cleared in the editor
- Portrait publication covers retain their content
- Task allocation previews explain unavailable capacity and use simpler columns
- Newly added ToDo assignees receive Desk notifications
- Leave applications appear in approval queues and their shortcut stays synced on app updates
- Timesheet hours stay within the work date; lists show useful columns and allocation alerts show task subjects
- Publication tests use sequential record IDs

## 0.3.3 — 2026-10-03

### Added

- Deploy Center lists each pending change with a checkbox, unchecked by default; Deploy selected deploys only the checked changes after a review, and unselected changes stay queued

### Changed

- Publications get `PUB-#####` IDs independent of their titles, so titles may repeat; the slug stays the unique website URL, numbered -2, -3 for duplicate titles, and is fixed while the publication is live

### Fixed

- Timesheet report view's Task Name column is filled for rows saved before it was fetched, including submitted timesheets

## 0.3.2 — 2026-10-02

### Added

- Each queued website record has a Deploy button that deploys only that record after a review; other pending changes stay queued
- Deploy Center shows whether each deploy reached the website (Building, Live, or Failed) and alerts the deployer when a build fails
- Deploy Center can load a single file from the website without replacing other pending content changes
- Editors can manage publication types, with existing types seeded during migration
- Approvals and Site Content are grouped under the Opero workspace, with approval queues arranged three per row
- Material Request entry shows item rates, an aligned two-row header, and a right-aligned total below the items grid
- Weekly Hours report compares personnel hours against expected hours
- Task Allocation is the monthly allocation record, with per-person task budgets entered in days and distributed across months as draft allocations
- Selecting a Timesheet task adds its heading to Notes without duplicating it

### Changed

- Project Manager details on dependent documents now come from the Project
- Frappe's Website workspace is hidden outside development while Opero retains the website tools it needs
- Allocation reports use Task Allocation, and Timesheet entry is reduced to the essential fields and Task, From Time, and Hrs grid columns
- Project Task terminology is simplified to Task
- Saving a publication with an empty body moves a multi-paragraph summary into the body, keeping the first paragraph as the summary

### Fixed

- Deploy Center detects and deploys publication cover-framing changes, imports framing from the website, preserves existing repository crops, and reads repository images over 1 MB
- Task allocation enforces per-person hour budgets and safely skips Timesheets without an employee
- Timesheet allocation previews support row-level projects and submitted documents, with clear empty and error states and protection from stale responses
- System Managers can cancel approved Timesheets as well as Project Managers
- Deploys that reference media missing from the content repository are refused before they break the website build, and long media paths stay on one frontmatter line
- Timesheet report view offers Task Name, so exports can carry the task's name instead of its ID

## 0.3.1 — 2026-09-25

### Added

- Publication covers are framed automatically: a hidden focal point crops each cover to its busiest region, and a cover too wide to crop without losing content, such as a slide, is shown whole over a blurred backdrop; a patch backfills existing publications
- Publish checkbox with five statuses (Draft, To publish, To update, Published, To unpublish) for site records
- Partners managed as standalone website records
- Website view counts on publications, in their own list column
- Mailing lists in the Opero Website workspace; contacts filtered by mailing list with standard filters
- Deploy status on homepage sections and relative times in deploy history
- Compact Timesheet IDs and workflow state in timesheet reports

### Changed

- Homepage Impact doctypes renamed
- Timesheet allocation display simplified and unused connections hidden
- Legacy portrait import reads from the renamed `opero-frontend` repository

### Fixed

- Deploy Center diff no longer crashes when nothing is pending
- Renaming the Impact Single no longer orphans its child rows
- Past months stay intact when a staff allocation grows; the monthly timesheet submission cutoff is enforced; corrupt zero-day dates no longer break the week-of-month patch
- Partner names show in partner links; the publication summary box fits its text; the Newsletter List shortcut opens its members
- Todo customizations stabilized

## 0.3.0 — 2026-09-14

### Added

- Deploy Center (formerly Opero Site Publisher) batches public-site commits, shows pending items with a diff preview, deploy ribbons, and publish history as commit plus short SHA
- Home Page split into focused, independently editable sections; Privacy renamed to Privacy policy with auto-set last reviewed date
- Rich text editor and PDF attachments for publication bodies; Table MultiSelect for publication topics
- Website checkbox-based publish flow (To publish / To unpublish / Published) replaces the old site status field; website enquiries captured as Communication
- Enterprise party records, published to the website, using the Enterprise logo as the native form image
- Contact mailing lists with subscription confirmation, readable member identifiers, and duplicate/format validation
- Employee profile images with optional website alternatives; personnel naming series derived from personnel type
- Legacy Team portraits and profiles migrated to Employee as local attachments and website alternatives
- Timesheet rows show task names and Monday-Sunday calendar weeks; balances are enforced with reliable accounting sync

### Changed

- Publisher doctype renamed to Deploy Center; its actions renamed from publish to deploy
- GitHub reads during deploy are cached and parallelized
- Site Settings Offices renamed to Address; Timesheet `employee_name` exports as Personnel

### Fixed

- Orphaned enterprise, team, and publication media pruned on deploy; unchanged website content and logo imports are skipped
- Enterprise names that collide on website slug are rejected; Enterprise category renamed and E##### IDs assigned
- Cubenet migrate no longer dies on legacy Home Page hero fields; duplicated Privacy policy body sections collapsed

### Removed

- Legacy My ToDo doctype and its orphaned dashboard number-card endpoints
- Mailing member confirmation status in favor of unsubscribe

## 0.2.52 — 2026-08-25

### Added

- Opero Site DocTypes for the public marketing site (Settings, Home, Team Member, Publication, Privacy), kept out of Frappe Website
- Load from website content: upsert Markdown from `opero-con/opero-content` into those DocTypes
- Publish to website: commit that Markdown to `opero-content` `main` (cubenet is the approval)
- Opero Website desk workspace for System Managers

### Changed

- `__version__` tracks the last git tag; feature PRs no longer bump it
- File and portrait URLs may be site paths such as `/downloads/file.pdf`
- Pull request titles and bodies are sanitized of tool-name footers

---

## 0.2.47 — 2026-08-13

### Removed

- `Item-custom_company` leftover Company link from the Frappe Cloud site-config import

### Fixed

- Company User Permissions no longer block Item create for users who have Item Manager

---

## 0.2.46 — 2026-08-12

### Added

- Project Hours section shows used vs allocated hours as a compact progress summary (values remain on the document for reports)

### Changed

- App title shortened to **Opero**
- Desk JS/CSS asset URLs are version-busted so form script updates load without a stale cache
- Costing and Billing / Margin on Project are visible to all users (email allowlist hide removed)

### Fixed

- Project entity lock no longer shows an orange “Entity locked …” form banner; Company stays read-only when related documents pin the entity

---

## 0.2.45 — 2026-08-12

### Changed

- Material Request Item **Budget Line** can be edited after submit, including inline in the items table
- Submitted Material Requests still cannot add or remove item rows

---

## 0.2.44 — 2026-08-11

### Removed

- Entity Access page and API that created/managed Company **User Permission** rows
- Report / ToDo dashboard SQL that re-applied those User Permissions on raw queries

### Changed

- Entity scoping still stamps `company` from `Project.company` (and employee-scoped docs); access control is left to standard Frappe roles / site configuration

---

## 0.2.43 — 2026-08-09

### Fixed

- Travel Request (and Timesheet) email notifications now set a short `notification_message` for the desk bell, so Frappe no longer copies the full email HTML into Notification Log descriptions
- Existing Travel Request notification logs with email-HTML descriptions are cleared on migrate

---

## 0.2.42 — 2026-08-09

### Fixed

- Declared `[tool.bench.frappe-dependencies]` with a bounded Frappe 15 range so Frappe Cloud **Run Validations → Pre-build** can resolve a compatible version and deploy succeeds

---

## 0.2.41 — 2026-08-06

### Added

- Multi-entity support: a Project's company is now the single source of truth for which legal entity owns a piece of work, and every document linked to that project inherits it, shows it read-only, and has it re-derived on every save
- `company` field on Budget Line, Cash Advance-Reimbursable Form, Consultant Task, Project Budget, Project Time Allocation, Task Time Distribution, Actual Spend, Work Hours Summary and Contract Documents; `custom_company` on Activity Type and Activity Cost
- Optional Company filter on every Opero report; Company column on Dynamic Timesheet, Used Hrs Summary, ToDo Explorer and ToDo In Progress Aging
- Per-entity naming: documents carry their entity's abbreviation and each entity keeps its own counter, so the same budget code can exist in both
- Display Name on Company, shown in place of the registered legal name wherever a link renders, falling back to the registered name when blank
- Toast when a document's entity changes, and a headline when a document belongs to an entity other than the user's own
- Entity lock surfaced on the Project form: company is read-only while documents depend on it, under a headline giving the count
- `opero/tests/test_entity.py` covering the scoping invariants that fail silently

### Changed

- A document may no longer span entities: a child row pointing at another entity's project is rejected on save
- A project's company is locked once documents exist under it; a submitted document can no longer be moved between entities
- Company field unhidden on Timesheet and Travel Request, where cross-entity work shows up

### Fixed

- Format-string naming counters that shared one global sequence keyed on an empty prefix

---

## 0.2.40 — 2026-08-05

### Added

- Ported remaining enabled FC Script Reports into Opero as standard module reports: `Dynamic Timesheet` and `Used Hrs Summary`
- Patch adopts any pre-existing custom site copies of those reports to Opero module ownership

---

## 0.2.39 — 2026-08-05

### Added

- Frappe Cloud site-config import (via migrate patch, skip-if-DocType-missing): active Workflows, Workflow States/Actions, Print Formats, Notifications, custom Reports, remaining Custom Fields, and Opero-related Property Setters
- Script Reports `Dynamic Timesheet` and `Used Hrs Summary` deferred (need Python modules)
---

## 0.2.38 — 2026-08-05

### Added

- Ported remaining enabled Form Client Scripts for Leave Application, Item, and Activity Cost into `public/js/custom/`
- Resource Planner query-report JS (info box + drill-down) via `app_include_js`
- Activity Cost custom fields (day rate / currency / exchange rate) via migrate patch
- Patch to disable the six superseded site Client Scripts

### Fixed

- Leave Application Name Autohide now reads `employee_name` (FC script looked up `personnel_name`)

---

## 0.2.37 — 2026-08-05

### Changed

- Rewrote all 20 Frappe Cloud Server Scripts into Opero Python (`doc_events`, DocType controllers, and whitelisted APIs)
- Client JS for Project Budget and Cash Advance now calls `opero.api.*` methods instead of Server Script API names
- Fixed Task→TTD date sync to filter on `project_task` (FC scripts used `parent`)
- Project Time Allocation now computes available hours and shares with personnel (FC scripts targeted wrong/missing DocTypes)
- Work Hours Summary holiday fill runs on `validate` without recursive `doc.save`
- Patch disables the superseded site Server Scripts after migrate; Server Script fixtures removed from the app

---

## 0.2.36 — 2026-08-05

### Changed

- Renamed WaSH DocTypes and labels to all-caps WASH (Water And Sanitation Hygiene): Category, Competency Category, Expert Profile, Expertise Area, and Personnel

---

## 0.2.35 — 2026-08-05

### Added

- Ported enabled Form Client Scripts for Timesheet, Task, Project, Travel Request, and Material Request into `public/js/custom/`
- Server Script fixtures for Timesheet/Task/Travel/ToDo/Comment/HR Settings behaviour used with those forms
- Migrate patch for Project/Task/Timesheet/Timesheet Detail/ToDo custom fields required by the ported scripts
- Patch to disable superseded site Client Scripts after deploy

---

## 0.2.34 — 2026-08-05

### Added

- Consolidated 24 Frappe Cloud custom DocTypes into Opero as standard module DocTypes (budget/spend, time allocation, WASH/personnel, and related child tables)
- Ported enabled Form Client Scripts for those DocTypes into `public/js/custom/`
- Server Script fixtures for Auto Share Records, Chart in Project Budget, Full Name, Get Project Master Managers, and Holidays Fetch
- Travel Request custom fields (accommodation, mileage, per diem, project) via migrate patch when HRMS is installed
- Patch to mark former site DocTypes as app-owned (`custom=0`) and disable superseded Client Scripts

---

## 0.2.33 — 2026-07-09

### Changed

- Replaced machine-specific AI rule references with portable bench-relative paths.
- Documented Opero-specific rule precedence against bench-wide guidance.

---

## 0.2.32 — 2026-05-11

### Added

- Focus chip as the default landing tab with a priority-scored algorithm (overdue+active → overdue → today+active → today → active → stale)
- Closed tab showing todos closed in the last 30 days with lazy fetch, reopen action, and a 100-item cap with overflow footer
- Search box in the page header (press `/`) with cross-tab routing — results show which tab the todo lives in and open its detail panel there
- Keyboard navigation in the queue list (ArrowUp/Down to move, Enter to open)
- Undo toast (4-second window) for mark-done, remove assignee, and clear project actions
- Sparkline hover tooltips showing date and count for each day
- Stale items included in the Focus tab at the lowest priority tier
- Priority dropdown now shows colour-coded rows with a left-border accent and a "No priority" clear option
- Project field displays `project_name` instead of the project ID; search works by both name and ID; resolved names are cached client-side

### Changed

- Health chip shows a directional arrow (↑/↓/→) to the right of the label instead of a numeric value
- Items departing a filtered list now linger briefly with a fade-then-collapse exit animation instead of disappearing instantly
- Save refresh is silent — no loading skeleton flash while the server round-trip completes
- Detail panel context is preserved across silent refreshes so the panel does not jump or reload
- Selected list item hides the due pill and avatars (already shown in the detail panel)
- Risk rows in the Health tab now navigate to the matching tab within Flow Hub instead of leaving to the List view
- Section labels in the detail panel use a more muted tinted colour to recede behind content
- Input fields show a grey background on focus with no border highlight, consistent with Frappe form styling
- Tab switches animate with a 120ms fade
- Sparkline colours use CSS variables (`--fh-positive`, `--fh-negative`, `--fh-neutral`) for theme compatibility
- Activity section shows a shimmer skeleton while loading instead of plain text

### Fixed

- Contextual empty state messages per tab (e.g. "Nothing overdue." instead of generic "All clear.")
- Due date picker opens at the existing due date's month rather than always defaulting to the current month

---

## 0.2.30 — 2026-05-07

### Changed

- Extended the outlined legend-border field design to description, attachments, and extra fields in the Flow Hub detail panel.
- Description field now toggles between rendered view and inline edit mode within the same outline.
- Attachments redesigned as an outlined field with file chips matching the Assignee(s) pattern; remove button hidden until chip is hovered.
- Extra fields (Reference Type/Name, Role, Assignment Rule, Color, Sender) exposed inline in the panel; link fields use combobox, data fields use inline text input; empty fields hidden behind a toggle by default.

### Fixed

- Fixed Beneficiary field to use `assigned_by` instead of the non-existent `custom_owner`.

---

## 0.2.29 — 2026-05-07

### Changed

- Redesigned Flow Hub detail panel with a Members section (Creator, Beneficiary, Assignees) and combobox-based link fields.
- Project field uses outlined legend-border design with inline combobox search.
- Members section shows Creator (read-only), Beneficiary (combobox), and Assignee chips with main-assignee diamond marker and promote/remove interactions.
- Status bar tab style updated to underline pattern matching Frappe form-tabs; removed chip icons and fixed last-updated wrapping at narrow widths.
- Backend now exposes `creator_name` and `beneficiary_name` from `get_todo_detail_context`; uses `custom_short_name` (reyal_core) for all user display names where available.

### Fixed

- Fixed description field rendering raw HTML (Quill content) instead of rendered output.

---

## 0.2.28 — 2026-05-06

### Changed

- Consolidated AI working rules into `AGENTS.md` as single source of truth; `CLAUDE.md` now redirects there.

---

## 0.2.27 — 2026-05-06

### Changed

- Expanded Flow Hub detail interactions with in-panel editing for description, project reference, attachments, comments, and additional metadata fields.
- Replaced the detail `Tags` section with a dedicated `Project` selector that auto-sets `reference_type = Project` when a project is chosen.
- Refined detail actions and density by removing redundant top-bar assignment controls and detail-panel avatars.
- Limited slide-over detail behavior to mobile widths only, while keeping tablet/desktop in split layout mode.
- Restyled the due-date popover/calendar using Frappe CSS tokens and simplified Today/Tomorrow shortcut labels.

### Fixed

- Fixed activity timestamp rendering so relative times display as plain text instead of escaped HTML fragments.

---

## 0.2.26 — 2026-05-06

### Changed

- Revamped the Flow Hub detail card into a structured header/body/footer layout with in-panel actions.
- Added direct detail actions for `Mark done`, `Assign`, `Set/Change due`, and `Priority`.
- Refined queue/detail split behavior so the detail panel slides in while the queue shifts for better screen use.
- Standardized Flow Hub typography to Frappe font and text tokens (`--font-stack`, `--text-*`, `--weight-*`).
- Shortened due-date copy to compact day notation (`Xd`) in Flow Hub and ToDo due-date descriptors.

### Fixed

- Prevented the detail panel right border from clipping against page/container scroll edges.

---

## 0.2.25 — 2026-05-05

### Fixed

- Restored reliable relative-time progression in the Flow Hub status bar after the tooltip redesign by reusing Frappe's native `comment_when` timestamp rendering (`now` -> `1 min` -> `2 mins` ...).
- Fixed a regression where "Last updated" could remain stuck at `now` instead of aging automatically.
- Normalized server datetime parsing (`YYYY-MM-DD HH:mm:ss[.ffffff]`) before rendering relative labels to avoid browser parsing inconsistencies.
- Ensured the "Last updated" tooltip uses the user's profile timezone (via Frappe user timezone conversion) rather than raw site/system interpretation.
- Kept the rich two-line tooltip layout ("Last updated" + full timestamp) while restoring native timestamp semantics.

### Changed

- Aligned status-bar recency behavior with core Frappe timestamp mechanics so future Flow Hub changes can depend on consistent relative-time refresh behavior.

---

## 0.2.24 — 2026-05-04

### Fixed

- Kept Flow Hub synchronized with the live ToDo document state by removing the cached snapshot path.
- Added stale-write protection for Flow Hub edits using each ToDo row's `modified` timestamp.
- Routed Flow Hub priority, due date, and assignee changes through server-side ToDo saves so form views and database state stay aligned.
- Subscribed Flow Hub to Frappe realtime ToDo list updates so form-side changes refresh the hub promptly.

### Changed

- Shortened the Flow Hub status-bar timestamp to compact labels such as `1 min ago`.
- Restored the two-line "Last updated" tooltip while using normal text weight for the tooltip label.

---

## 0.2.23 — 2026-05-01

### Fixed

- Polished Flow Hub split detail and queue behaviour.
- Improved Flow Hub UI consistency around status chips, detail state, and queue refreshes.

---

## 0.2.22 — 2026-05-01

### Changed

- Shortened due-date labels in the Flow Hub queue.
- Added rich due-date tooltips so compact labels still expose the full due context.
- Refined the ToDo form Flow Hub navigation button.

---

## 0.2.21 — 2026-04-30

### Changed

- Redesigned the Flow Hub status bar.
- Extended Flow Hub velocity/throughput metrics to a 30-day window.
- Updated the velocity sparkline to match the longer reporting window.

---

## 0.2.20 — 2026-04-30

### Fixed

- Refined Flow Hub tooltip behaviour.
- Improved Flow Hub status chip styling and interaction polish.

---

## 0.2.19 — 2026-04-30

### Fixed

- Replaced child-ToDo fan-out with permission-based multi-assignee visibility.
- Added migration cleanup for older generated child ToDos.
- Prevented duplicate ToDos from appearing as a side effect of multi-assignee workflows.

---

## 0.2.17 — 2026-04-29

### Fixed

- Improved Zoho sync error handling and diagnostics.
- Added clearer sync notifications for success and failure paths.
- Hardened token refresh handling when Zoho returns an error response.

---

## 0.2.16 — 2026-04-29

### Changed

- Overhauled the Zoho mapping user experience.
- Fixed the Zoho tasks API key path used by the mapping workflow.

---

## 0.2.15 — 2026-04-29

### Changed

- Replaced separate Zoho personnel/project mapping tables with a shared Integration Mapping registry.
- Added migration support to preserve existing Zoho mapping data.
- Added inline Map/Unmap controls for personnel and project mapping.
- Documented release tagging in the workflow docs.

---

## 0.2.14 — 2026-04-29

### Added

- Added Zoho Books timesheet sync integration.
- Added Zoho Books settings, personnel mapping, and project mapping support.
- Added fixtures for Zoho custom fields on Project and Timesheet Detail.
- Added per-project task mapping UI.
- Added ERPNext/Cubenet task auto-match and Zoho task auto-create support.
- Added Zoho setup documentation and contributor workflow docs.

### Fixed

- Fixed OAuth token storage and refresh-token checks for Zoho Books settings.
- Surfaced per-entry sync errors and success confirmations.
- Added visible warnings when personnel mapping is missing.
- Fixed custom field fixture import by including required `name` values.
- Refined Flow Hub card padding, selected-card indicators, and split-view clipping.

---

## 0.2.0 — 2026-04-19

### Breaking changes

- Renamed child doctype `ToDo Allocatee` to `ToDo Assignee`.
- Renamed custom field `custom_allocatees` to `custom_assignees` on the ToDo doctype. The database column and all child table rows are migrated automatically by the included patches.
- Any external code, reports, or scripts that reference `custom_allocatees` or `tabToDo Allocatee` must be updated to use `custom_assignees` and `tabToDo Assignee`.

### Features

- **Assignees sidebar**: The ToDo form now shows an Assignees section in the sidebar using Frappe's avatar group component. Users can add and remove assignees directly from the sidebar without opening the field on the form. The native Assigned To section is hidden to avoid duplication.
- **Assignment notifications**: Creating a ToDo or changing its assignees now creates a Frappe Notification Log for each affected user, enabling downstream notification apps (such as reyal_telegram) to route alerts.

### Internal

- Terminology aligned throughout: field names, Python functions, SQL queries, and UI labels all use "assignee/assignees" consistently.
- Two migration patches added (`restore_todo_assignee_custom_field` pre-model-sync, `rename_todo_allocatee_to_assignee` post-model-sync) to handle the rename on existing sites.

---

## 0.1.0 — 2026-04-14

Initial release.

- ToDo enhancements: `custom_title`, `custom_assignees` (multi-assignee via Table MultiSelect), `custom_created_by`, `custom_closed_on`, `custom_cancelled_on`, group assignment with parent/child ToDo sync.
- Flow Hub custom page.
- Reports: ToDo Action Queue, ToDo Explorer, ToDo Created vs Closed, ToDo In Progress Aging, ToDo Assignee Load and Risk.
- ToDo Hub workspace with number cards and shortcuts.
