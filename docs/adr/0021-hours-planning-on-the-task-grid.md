# ADR-0021: Hours are planned on the Task grid, and monthly allocations are edited in place

- **Status:** Accepted
- **Date:** 2026-12-09
- **Affects:** Project, Task, Task Allocation, Task Time Allocation, Consultant Task, Timesheet, allocation reports
- **Supersedes:** in [ADR-0005](0005-task-allocation.md), submittable allocations and top-up records; in [ADR-0006](0006-task-hours-budget.md), Committed and Overrun stored and recalculated on submit; in [ADR-0011](0011-timesheet-project-allocation.md), "submitted" as the eligibility test; in [ADR-0018](0018-hours-budgets.md), the separate Move hours action

## Context

Hours are entered in two places. The project manager sets each person's budget on the Task's Time Budget grid, then creates one submittable Task Allocation per person, task and month. Nobody approves allocations: the PM plans them, and submitting is only a second click. Changing a month means cancelling and amending a submitted record, so people add a draft or a top-up record instead, and drafts are left behind for months that already have a submitted allocation.

The names do not say what the records are. Task Time Allocation is the person's task budget; Task Allocation is the monthly plan; its `committed` field means allocated. Project Time Allocation has no records, and Task Time Distribution is frozen legacy data that ADR-0005 planned to remove.

Allocated hours are typed as multiples of a working day, although the Project already has a Budget Unit.

Consultant Task is a work order for consultants paid days × rate on completion. They do not log timesheets for it, and its days are a money cost, not part of the hours budget.

## Decision

| Level | Record | Rule |
|---|---|---|
| Project budget | **Project Time Budget**: per-person rows on the Project, from the contract | As ADR-0018 phase 2 |
| Task budget | **Task Time Budget** (renamed from Task Time Allocation) | A person's task budgets fit within their project budget |
| Monthly allocation | **Monthly Time Allocation** (renamed from Task Allocation) | A person's months on a task fit within their task budget |
| Timesheet | Timesheet rows | Fit within the month's allocation (unchanged) |
| Consultant work | **Consultant Task Order** (renamed from Consultant Task) | A money cost with its own workflow; optional link to a Task |

- The Task's people × months grid is the only place hours are planned. Typing in a cell creates or updates that month's allocation; Deliverables are edited from the cell. Values are typed and shown in the Project's Budget Unit and stored in hours. Names say "Time", not "Hours", because every budget and allocation can be viewed in hours or days.
- Monthly Time Allocation is not submittable. There is one record per task, person and month, edited in place; version history records each change. Moving hours between months is editing two cells, so ADR-0018's Move hours action is not built.
- Every save is checked on the server: months within the task budget, task budgets within the project budget, and no month below the hours already submitted on timesheets. The budget checks refuse only an increase, as in ADR-0018; the timesheet floor is the one check that refuses a decrease.
- A month is locked once the timesheet submission cutoff for it has passed. The Time Allocation Manager role can still change a locked month, and it is the only role that can submit a timesheet after the cutoff, since the cutoff is the accountant's deadline. That role is the accountant's; it may later be renamed or widened into a role for the accountant's other duties, held by whoever takes on that job.
- When an increase is refused, the message lists past months whose allocation exceeds the hours submitted on timesheets, with Free to lower each to those hours. Freeing ignores the month lock, because it only gives back hours nobody logged and never goes below the timesheet floor.
- Budget Revision remains the approved way to raise a budget (ADR-0018). Monthly planning needs no approval.
- A timesheet project is eligible when the person has a positive Monthly Time Allocation on it in any month.
- The Director has a capacity view: people × months across all projects, showing available, allocated and logged hours. Each Project shows plan against actual, people × months.
- Task Time Budget's Allocated and Overrun are calculated when shown, not stored.
- Project Time Allocation, Task Time Distribution and their child tables are removed.

## Consequences

- The migration merges records for the same task, person and month into one, joining their Deliverables; drops cancelled records and drafts whose month already has a submitted allocation; and converts submitted records to the new record. Other drafts are not converted: each becomes a ToDo for the project's PM, carrying its person, month, hours and Deliverables, and the draft is removed; the PM enters the hours they still want in the grid. A merged record keeps a comment naming the records folded into it.
- Saved query reports that read these tables are updated in the same change. The Zoho Books sync reads only timesheets, projects, tasks and employees, so the renames do not affect it.
- Capacity is only as good as the Holiday Lists: months without a covering list show capacity as unknown.
- Phases ship separately: (1) renames, removals, and the Consultant Task Order Task link; (2) Monthly Time Allocation edited in place from the grid; (3) Project Time Budget and Budget Revision (ADR-0018 phases 2 and 3); (4) the capacity and plan-against-actual views.
