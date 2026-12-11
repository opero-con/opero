frappe.provide("opero.task_allocation");

opero.task_allocation.get_row_actions = function (frm, row) {
	const blocked = frm.is_new() || frm.is_dirty() ? __("Save the task first") : "";
	const grid = frm.opero_allocation_grid || {};
	const cannot_allocate =
		blocked || (grid.can_create ? "" : __("You cannot create allocations"));
	const cannot_edit = blocked || (grid.can_edit_budget ? "" : __("You cannot edit this task"));
	const remaining = flt(row.hours) - flt(row.committed);
	const left =
		remaining > 0
			? __("{0} left", [opero.task_allocation.format_in_view(frm, remaining)])
			: "";
	return [
		{
			label: __("Allocate a month"),
			icon: "calendar-plus",
			disabled: !!cannot_allocate,
			description: cannot_allocate,
			onclick: () => opero.task_allocation.new_for_budget_row(frm, row),
		},
		{
			label: __("Distribute remaining"),
			icon: "calendar-range",
			disabled: !!cannot_allocate || !left,
			description: cannot_allocate || left || __("Nothing left to distribute"),
			onclick: () => opero.task_allocation.distribute(frm, row),
		},
		{
			label: __("Revise budget"),
			icon: "pencil",
			disabled: !!cannot_edit,
			description: cannot_edit,
			onclick: () => opero.task_allocation.edit_budget(frm, row),
		},
		{
			label: __("Remove from budget"),
			icon: "trash-2",
			theme: "red",
			disabled: !!cannot_edit || flt(row.committed) > 0,
			description:
				cannot_edit ||
				(flt(row.committed) > 0 ? __("Delete their allocations first") : ""),
			onclick: () => opero.task_allocation.remove_person(frm, row),
		},
	];
};

// Budgets are typed in the view unit and stored in hours; each change saves the task so the server checks it.
opero.task_allocation.budget_field = function (frm, value_in_hours) {
	const display = opero.task_allocation.displays[frm.doc.name] || {};
	return {
		fieldname: "budget",
		fieldtype: "Float",
		label: display.in_days ? __("Budget (days)") : __("Budget (hours)"),
		reqd: 1,
		non_negative: 1,
		default: flt(display.in_days ? value_in_hours / display.per_day : value_in_hours, 2),
	};
};

opero.task_allocation.to_hours = function (frm, value) {
	const display = opero.task_allocation.displays[frm.doc.name] || {};
	return flt(display.in_days ? value * display.per_day : value, 2);
};

opero.task_allocation.edit_budget = function (frm, row) {
	frappe.prompt(
		[opero.task_allocation.budget_field(frm, row.hours)],
		({ budget }) => {
			frappe.model.set_value(
				row.doctype,
				row.name,
				"hours",
				opero.task_allocation.to_hours(frm, budget)
			);
			frm.save();
		},
		__("Revise budget for {0}", [row.personnel])
	);
};

opero.task_allocation.add_person = function (frm) {
	frappe.prompt(
		[
			{
				fieldname: "personnel",
				fieldtype: "Link",
				options: "Employee",
				label: __("Personnel"),
				reqd: 1,
			},
			opero.task_allocation.budget_field(frm, 0),
		],
		({ personnel, budget }) => {
			if ((frm.doc.custom_budget || []).some((row) => row.personnel === personnel)) {
				frappe.throw(__("{0} already has a Time Budget on this task.", [personnel]));
			}
			frm.add_child("custom_budget", {
				personnel,
				hours: opero.task_allocation.to_hours(frm, budget),
			});
			frm.save();
		},
		__("Add person")
	);
};

opero.task_allocation.remove_person = function (frm, row) {
	frappe.confirm(__("Remove {0} from this task's Time Budget?", [row.personnel]), () => {
		frappe.model.clear_doc(row.doctype, row.name);
		frm.save();
	});
};

// Hours are typed in the view unit; clearing hours and Deliverables deletes the month.
// The dialog stays open when the save is refused, so hours freed from its message can be saved again.
opero.task_allocation.edit_month = function (frm, employee, month_start) {
	const args = { task: frm.doc.name, employee, month_start };
	return frappe
		.xcall("opero.api.monthly_time_allocation.get_month_allocation", args)
		.then((allocation) => {
			const display = opero.task_allocation.displays[frm.doc.name] || {};
			const person = frm.opero_allocation_grid.employees.find(
				(e) => e.employee === employee
			);
			const dialog = new frappe.ui.Dialog({
				title: __("{0} in {1}", [
					(person && person.employee_name) || employee,
					moment(month_start).format("MMM YYYY"),
				]),
				fields: [
					{
						...opero.task_allocation.budget_field(frm, flt(allocation.hours)),
						fieldname: "hours",
						reqd: 0,
						label: display.in_days ? __("Allocated (days)") : __("Allocated (hours)"),
					},
					{
						fieldname: "deliverables",
						fieldtype: "Small Text",
						label: __("Deliverables"),
						default: allocation.deliverables,
					},
				],
				primary_action_label: __("Save"),
				primary_action: ({ hours, deliverables }) =>
					frappe
						.xcall("opero.api.monthly_time_allocation.set_allocation", {
							...args,
							hours: opero.task_allocation.to_hours(frm, hours || 0),
							deliverables: deliverables || "",
						})
						.then(() => {
							dialog.hide();
							frm.reload_doc();
						}),
			});
			// Lets a Free link in a refusal message fill in the hours that now fit.
			opero.task_allocation.month_editor = {
				get_hours: () =>
					opero.task_allocation.to_hours(frm, dialog.get_value("hours") || 0),
				set_hours: (hours) =>
					dialog.set_value(
						"hours",
						display.in_days ? flt(hours / display.per_day, 2) : flt(hours, 2)
					),
			};
			dialog.onhide = () => (opero.task_allocation.month_editor = null);
			dialog.show();
			return dialog;
		});
};

opero.task_allocation.format_in_view = function (frm, hours) {
	const display = opero.task_allocation.displays[frm.doc.name];
	return display && display.in_days
		? __("{0} days", [flt(hours / display.per_day, 2)])
		: __("{0}h", [flt(hours, 2)]);
};

// Personnel, Budget, Allocated and Overrun stay in view while the months scroll; each fits its header.
opero.task_allocation.ensure_table_styles = function () {
	if ($("style[data-opero-allocation-table]").length) return;
	let left = 0;
	const frozen = [
		["person", 160],
		["budget", 72],
		["allocated", 88],
		["overrun", 78],
	]
		.map(([name, width]) => {
			const rule = `.opero-allocation-table .is-${name} { left: ${left}px; width: ${width}px; min-width: ${width}px; max-width: ${width}px; }`;
			left += width;
			return rule;
		})
		.join("\n");
	$("<style data-opero-allocation-table>")
		.text(
			`.opero-allocation-head { display: flex; align-items: center; margin-bottom: var(--margin-sm); }
			.opero-allocation-table { border-collapse: separate; border-spacing: 0; }
			.opero-allocation-table .is-frozen { position: sticky; z-index: 1; background: var(--card-bg); }
			.opero-allocation-table .is-person > div { display: flex; align-items: center; justify-content: space-between; gap: var(--margin-xs); }
			.opero-allocation-table .is-person > .opero-total-label > strong { margin-left: auto; }
			${frozen}`
		)
		.appendTo("head");
};

opero.task_allocation.render = function (frm, grid) {
	frm.opero_allocation_grid = grid;
	grid.can_edit_budget = !!(frm.perm && frm.perm[0] && frm.perm[0].write);
	const field = frm.get_field("custom_allocation_grid");
	if (!field) return;
	opero.task_allocation.ensure_table_styles();
	const display = opero.task_allocation.displays[frm.doc.name] || {};
	const fmt = (hours) =>
		format_number(
			display.in_days ? (hours || 0) / display.per_day : hours || 0,
			null,
			2
		).replace(/\.00$/, "");
	const allocated = opero.task_allocation.by_person_and_month(grid.allocated);
	const used = opero.task_allocation.by_person_and_month(grid.used);
	const has_overrun = Object.values(grid.budgets).some((budget) => budget.overrun > 0);
	const context = { frm, grid, fmt, allocated, used, has_overrun };
	const body = grid.employees.map((person) => opero.task_allocation.person_row(context, person));
	const empty = `<tr><td colspan="${grid.months.length + 4}" class="text-muted">${__(
		"No one has a budget on this task yet."
	)}</td></tr>`;

	field.$wrapper.html(`
		<div class="opero-allocation-head"><span class="control-label">${__("Time Budget")}</span></div>
		<div style="overflow-x:auto">
			<table class="table table-bordered table-sm opero-allocation-table">
				<thead>${opero.task_allocation.header_row(context)}</thead>
				<tbody>${body.join("") || empty}</tbody>
				<tfoot>${opero.task_allocation.totals_row(context)}</tfoot>
			</table>
		</div>
		${
			grid.months.length
				? ""
				: `<p class="text-muted small">${__(
						"Set the task's From and To dates to show months."
				  )}</p>`
		}`);
	if (display.view) {
		opero.task_allocation
			.unit_switch(frm, display.view)
			.appendTo(field.$wrapper.find(".opero-allocation-head"));
	}
	opero.task_allocation.bind_table(frm, field.$wrapper);
};

opero.task_allocation.by_person_and_month = function (rows) {
	const map = {};
	rows.forEach(([employee, month, hours]) => (map[`${employee}|${month}`] = hours));
	return map;
};

opero.task_allocation.frozen_cells = function (context, cells) {
	const [person, budget, allocated, overrun] = cells;
	return (
		`<td class="is-frozen is-person">${person}</td>` +
		`<td class="is-frozen is-budget text-right">${budget}</td>` +
		`<td class="is-frozen is-allocated text-right">${allocated}</td>` +
		(context.has_overrun
			? `<td class="is-frozen is-overrun text-right" style="${opero.task_allocation.OVERRUN_STYLE}">${overrun}</td>`
			: "")
	);
};

opero.task_allocation.header_row = function (context) {
	const month_cells = context.grid.months
		.map((month) => `<th class="text-right">${moment(month).format("MMM YY")}</th>`)
		.join("");
	const frozen = opero.task_allocation
		.frozen_cells(context, [__("Personnel"), __("Budget"), __("Allocated"), __("Overrun")])
		.replace(/<td /g, "<th ")
		.replace(/<\/td>/g, "</th>");
	return `<tr>${frozen}${month_cells}</tr>`;
};

opero.task_allocation.person_row = function (context, { employee, employee_name }) {
	const { grid, fmt, allocated, used } = context;
	const esc = frappe.utils.escape_html;
	const budget = grid.budgets[employee];
	let total = 0;
	const months = grid.months
		.map((month) => {
			const hours = allocated[`${employee}|${month}`] || 0;
			const spent = used[`${employee}|${month}`] || 0;
			total += hours;
			const value = grid.can_create
				? `<a href="#" class="opero-edit-allocation" data-employee="${esc(
						employee
				  )}" data-month="${month}" title="${__("Edit allocation")}">${fmt(hours)}</a>`
				: `<div>${fmt(hours)}</div>`;
			const note = spent
				? `<div class="small ${spent > hours ? "text-danger" : "text-muted"}">${__(
						"used"
				  )} ${fmt(spent)}</div>`
				: "";
			return `<td class="text-right">${value}${note}</td>`;
		})
		.join("");
	const actions =
		budget && (grid.can_edit_budget || grid.can_create)
			? `<button class="btn btn-xs btn-default opero-row-actions" data-employee="${esc(
					employee
			  )}" title="${__("Allocate")}">${frappe.utils.icon("add", "xs")}</button>`
			: "";
	const frozen = opero.task_allocation.frozen_cells(context, [
		`<div><span>${esc(employee_name)}</span>${actions}</div>`,
		budget ? fmt(budget.hours) : `<span class="text-muted">${__("none")}</span>`,
		fmt(total),
		budget && budget.overrun ? fmt(budget.overrun) : "",
	]);
	return `<tr>${frozen}${months}</tr>`;
};

opero.task_allocation.totals_row = function (context) {
	const { grid, fmt, allocated } = context;
	const month_total = (month) =>
		grid.employees.reduce((sum, e) => sum + (allocated[`${e.employee}|${month}`] || 0), 0);
	const budgets = Object.values(grid.budgets);
	const strong = (value) => `<strong>${value}</strong>`;
	const frozen = opero.task_allocation.frozen_cells(context, [
		`<div class="opero-total-label">${
			grid.can_edit_budget
				? `<button class="btn btn-xs btn-default opero-add-person" title="${__(
						"Add person"
				  )}">${frappe.utils.icon("add", "xs")}</button>`
				: ""
		}${strong(__("Total"))}</div>`,
		strong(fmt(budgets.reduce((sum, budget) => sum + budget.hours, 0))),
		strong(fmt(grid.allocated.reduce((sum, row) => sum + row[2], 0))),
		strong(fmt(budgets.reduce((sum, budget) => sum + budget.overrun, 0))),
	]);
	const months = grid.months
		.map((month) => `<td class="text-right">${strong(fmt(month_total(month)))}</td>`)
		.join("");
	return `<tr>${frozen}${months}</tr>`;
};

opero.task_allocation.bind_table = function (frm, $wrapper) {
	$wrapper.find(".opero-edit-allocation").on("click", function (event) {
		event.preventDefault();
		opero.task_allocation.edit_month(frm, this.dataset.employee, this.dataset.month);
	});
	$wrapper.find(".opero-add-person").on("click", () => opero.task_allocation.add_person(frm));
	$wrapper.find(".opero-row-actions").each(function () {
		const employee = this.dataset.employee;
		new frappe.ui.Dropdown({
			trigger: this,
			options: () =>
				opero.task_allocation.get_row_actions(
					frm,
					(frm.doc.custom_budget || []).find((row) => row.personnel === employee)
				),
		});
	});
};
