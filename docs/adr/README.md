# Architecture decision records

One file per decision, numbered in the order they were taken:
`NNNN-short-slug.md`. Never renumber or rewrite a record once it is merged — a
decision that no longer holds gets a new record that supersedes it, and the old
one is marked `Superseded by ADR-NNNN`.

Write a record when a decision **constrains future work** or **replaces an
earlier decision**. Do not write a record for ordinary implementation choices
that the commit message already explains.

| ADR | Decision | Status |
|-----|----------|--------|
| [0001](0001-always-on-site-singles.md) | Home Page, Privacy policy, and Site Settings are always on-site | Accepted; status names superseded by ADR-0004 |
| [0002](0002-employee-website-profiles.md) | Publish website team profiles from Employee | Accepted |
| [0003](0003-standalone-website-partners.md) | Publish website partners as standalone records | Superseded by ADR-0023 |
| [0004](0004-publish-checkbox-and-statuses.md) | Publish checkbox and five website statuses | Accepted; batch-only Deploy superseded by ADR-0007 |
| [0005](0005-task-allocation.md) | Task Allocation is the monthly allocation record | Accepted; Time Allocation removal superseded by ADR-0006; submittable allocations superseded by ADR-0021 |
| [0006](0006-task-hours-budget.md) | The Task's Hours Budget caps each person's allocations | Accepted; warn-only overruns and freely edited budgets superseded by ADR-0018; stored Committed and Overrun superseded by ADR-0021 |
| [0007](0007-per-record-deploy.md) | Deploy one record at a time | Accepted |
| [0008](0008-deploy-center-selection.md) | Deploy Center deploys only the selected changes | Accepted |
| [0009](0009-publication-ids.md) | Publication IDs are independent of slugs | Accepted |
| [0010](0010-timesheet-daily-times.md) | Retrospective timesheet dates and daily hours | Accepted; daily cap superseded by ADR-0013 |
| [0011](0011-timesheet-project-allocation.md) | Timesheet project allocation | Accepted; eligibility test superseded by ADR-0021 |
| [0012](0012-timesheet-schedule.md) | Generated timesheet start in HR Settings | Accepted; daily cap superseded by ADR-0013 |
| [0013](0013-timesheet-hours-reference.md) | Standard Working Hours is a reference, not a Timesheet daily cap | Accepted |
| [0014](0014-asset-capitalization-naming.md) | Asset Capitalization identifiers use the initial posting month | Accepted |
| [0016](0016-frappe-v16.md) | Frappe v16 and standalone Newsletter | Requirements retained; branch policy superseded by ADR-0017 |
| [0017](0017-v16-main.md) | Make v16 the main development line | Accepted; applied on consolidation merge |
| [0018](0018-hours-budgets.md) | Hours budgets are baselined, revised by approval, and enforced at every level | Accepted; phase 1 applied; Move hours superseded by ADR-0021 |
| [0019](0019-project-rate-factors.md) | The project owns its rate factor, and costing is a project setting | Accepted; rows without a rate factor superseded by ADR-0020 |
| [0020](0020-rate-factor-on-every-time-log.md) | Every time log has its project's rate factor; Track costs only decides the warning | Accepted |
| [0021](0021-hours-planning-on-the-task-grid.md) | Hours are planned on the Task grid, and monthly allocations are edited in place | Accepted; month lock after the timesheet cutoff superseded by ADR-0025 |
| [0022](0022-stakeholders.md) | Stakeholder records every organization and individual Opero works with | Accepted; Enterprise-only publishing and one Publish per stakeholder superseded by ADR-0023; several types per stakeholder superseded by ADR-0024 |
| [0023](0023-stakeholder-website-sections.md) | Partner is a stakeholder type, and each website section is published on its own | Accepted; sections keyed on types superseded by ADR-0024 |
| [0024](0024-stakeholder-type-and-roles.md) | A stakeholder has one type, for what it is, and roles, for what it is to Opero | Accepted |
| [0025](0025-allocations-ignore-timesheet-cutoff.md) | Monthly allocations stay open after the timesheet cutoff | Accepted |
