# ADR-0018: Hours budgets are baselined, revised by approval, and enforced at every level

- **Status:** Accepted; phase 1 applied; the Move hours action superseded by [ADR-0021](0021-hours-planning-on-the-task-grid.md)
- **Date:** 2026-12-05
- **Affects:** Project, Task, Task Allocation, Timesheet
- **Supersedes:** in [ADR-0006](0006-task-hours-budget.md), allocations that cause or grow an overrun submitting with a warning, and budgets edited freely on the Task

## Context

Only one limit was enforced: timesheets against the monthly allocation. Submitting allocations past a person's task budget only warned, so overruns built up across many live tasks. Anyone who could edit a Task could raise its budget without a record of the original figure, and the project had no hours budget at all: its summary compared hours used with hours allocated, a figure that grows with every allocation. Management asked that people stop adding hours beyond the budget, move hours between months instead, and see how much of the original budget they had used.

## Decision

Hours are budgeted like money: a baseline per person, changes only by approved revision, and every level must fit inside the one above it.

| Level | Record | Rule |
|---|---|---|
| Project budget | Per-person rows on the Project, from the contract | Locked once set |
| Task budget | Task Hours Budget row (person, task) | A person's task budgets in a project fit within their project budget |
| Monthly allocation | Task Allocation (person, task, month) | A person's submitted allocations on a task fit within their task budget |
| Timesheet | Timesheet rows | Fit within the monthly allocation (ADR-0005) |

- Checks run on the server when a record is submitted or saved. A check refuses only an increase: reducing hours is always allowed, so existing overruns can shrink but never grow.
- A **Budget Revision** (submittable: project, person, from, to, hours, reason) is the only way to raise a project budget or move budget between tasks. It is approved by the project's PM or a user with the Director role, never by its author. When the Director is unavailable and authorizes it, the system administrator may approve as an emergency; the revision records that authorization. Integration accounts do not approve budgets otherwise.
- Moving allocation hours between months for the same person and task is one **Move hours** action, refused when the source month would fall below its submitted timesheet hours.
- Each person's balance (Original, Current, Allocated, Logged, Free) is calculated from these records when shown, on the Project, the Task, and the allocation and timesheet forms. Current is the original plus approved revisions.
- Project baselines come from the contracts.
- Budgets are stored and enforced in hours. Each project's Budget Unit (Hours or Days) comes from its contract; Time Budgets open in that unit, and a switch next to the title shows the other unit for that person. Days are hours divided by the HR Settings standard working hours.

## Consequences

- Phases ship separately: (1) allocations cannot exceed the task budget; (2) per-person project budgets, the task-budget check, and baselines for open projects; (3) Budget Revision and locked budgets; (4) Move hours, and calculated balances replace the stored Allocated (`committed`) and Overrun fields.
- Until phase 3, the PM still edits Task budgets directly; a budget lowered below submitted allocations shows as an overrun, as in ADR-0006.
- A zero-hour budget row no longer accepts allocations.
- The Task shows one Time Budget table, people by month with Personnel, Budget, Allocated and Overrun frozen. People and budgets are added, changed and removed from it; they are stored in the hidden `custom_budget` rows (formerly `custom_time_allocation`), and each change saves the Task so the server checks it. The Task's Total Allocated Hours becomes Total Allocated (`custom_total_allocated`, formerly `custom_total_hours`), stored in hours and shown in the view unit; the hidden Total Allocated Days (`custom_total_days`) is removed.
- Project Budget stays a money budget per account and is not part of this design.
