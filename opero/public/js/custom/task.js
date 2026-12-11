// Opero: client scripts for Task

frappe.provide("opero.task_allocation");

opero.task_allocation.MONTHS = [
	"Jan",
	"Feb",
	"Mar",
	"Apr",
	"May",
	"Jun",
	"Jul",
	"Aug",
	"Sep",
	"Oct",
	"Nov",
	"Dec",
];

opero.task_allocation.OVERRUN_STYLE = "color: var(--orange-600)";

// The unit each project's Time Budget is viewed in, when someone switches away from the project's unit.
opero.task_allocation.views = {};

// The unit each open task's Time Budget is shown in, by task name.
opero.task_allocation.displays = {};

// ERPNext stores Expected Start and End as Datetime; tasks are planned by day.
opero.task_allocation.show_expected_dates_as_dates = function (frm) {
	for (const fieldname of ["exp_start_date", "exp_end_date"]) {
		const field = frm.fields_dict[fieldname];
		if (field && field.df.fieldtype !== "Date") {
			frm.layout.replace_field(fieldname, { ...field.df, fieldtype: "Date" }, true);
		}
	}
};

frappe.ui.form.on("Task", {
	setup(frm) {
		opero.task_allocation.show_expected_dates_as_dates(frm);
	},
	refresh(frm) {
		opero.task_allocation.load_budget_unit(frm);
		opero.task_allocation.load(frm);
	},
	project(frm) {
		opero.task_allocation.load_budget_unit(frm);
	},
});

opero.task_allocation.load_budget_unit = function (frm) {
	return frappe
		.xcall("opero.events.project.get_budget_unit", { project: frm.doc.project || null })
		.then((budget) => {
			frm.opero_budget = budget;
			opero.task_allocation.show_budget_unit(frm);
		});
};

// Hours stay stored; the unit only changes how the Time Budget table reads.
opero.task_allocation.show_budget_unit = function (frm) {
	const budget = frm.opero_budget;
	if (!budget) return;
	const per_day = flt(budget.hours_per_day);
	const view = per_day ? opero.task_allocation.views[frm.doc.project] || budget.unit : "Hours";
	opero.task_allocation.displays[frm.doc.name] = {
		in_days: view === "Days",
		per_day,
		view: per_day ? view : null,
	};
	opero.task_allocation.show_hour_totals(frm);
	if (frm.opero_allocation_grid) opero.task_allocation.render(frm, frm.opero_allocation_grid);
};

// Total Budget and Used are stored in hours and read "25 hours" or "3.13 days" in the switch's unit.
opero.task_allocation.show_hour_totals = function (frm) {
	const fields = frappe.meta.docfield_map.Task;
	if (!fields || !fields.expected_time || !fields.actual_time) return;
	const in_view = (value, doc) => {
		const display = opero.task_allocation.displays[doc && doc.name] || {};
		return display.in_days
			? __("{0} days", [flt(flt(value) / display.per_day, 2)])
			: __("{0} hours", [flt(value, 2)]);
	};
	// frappe.format reads formatters from the shared docfield map, so each task finds its own view.
	fields.expected_time.formatter = (value, field, options, doc) => in_view(value, doc);
	fields.actual_time.formatter = (value, field, options, doc) => in_view(value, doc);
	frm.refresh_field("expected_time");
	frm.refresh_field("actual_time");
};

opero.task_allocation.unit_switch = function (frm, view) {
	return frappe.ui
		.tab_buttons({
			label: __("Budget Unit"),
			css_class: "opero-budget-unit",
			value: view,
			options: [
				{ label: __("Hours"), value: "Hours" },
				{ label: __("Days"), value: "Days" },
			],
			on_change: (unit) => {
				opero.task_allocation.views[frm.doc.project] = unit;
				opero.task_allocation.show_budget_unit(frm);
			},
		})
		.css("margin-left", "var(--margin-sm)");
};

opero.task_allocation.is_budget_row_ready = function (frm, row) {
	if (frm.is_new() || frm.is_dirty()) {
		frappe.msgprint(__("Save the task before allocating hours."));
		return false;
	}
	if (!row || !row.personnel) {
		frappe.msgprint(__("Choose the personnel on this budget row first."));
		return false;
	}
	return true;
};

opero.task_allocation.new_for_budget_row = function (frm, row) {
	if (!opero.task_allocation.is_budget_row_ready(frm, row)) return;
	frappe.new_doc("Monthly Time Allocation", { task: frm.doc.name, employee: row.personnel });
};

opero.task_allocation.distribute = function (frm, row) {
	if (!opero.task_allocation.is_budget_row_ready(frm, row)) return;
	const args = { task: frm.doc.name, employee: row.personnel };
	const load = (include_past) =>
		frappe.xcall("opero.api.monthly_time_allocation.get_distribution", {
			...args,
			include_past: include_past ? 1 : 0,
		});
	load(false).then((plan) => {
		let months = plan.months;
		const reload = (include_past) =>
			load(include_past).then((next) => {
				months = next.months;
				opero.task_allocation.show_distribution_note(dialog, next);
				dialog.fields_dict.months.df.data = months;
				dialog.fields_dict.months.grid.refresh();
			});
		const create = (values) =>
			frappe
				.xcall("opero.api.monthly_time_allocation.create_distribution", {
					...args,
					rows: values.months || [],
				})
				.then((names) => {
					dialog.hide();
					frm.reload_doc();
					frappe.show_alert({
						message: __("{0} months allocated.", [names.length]),
						indicator: "green",
					});
				});
		const dialog = new frappe.ui.Dialog({
			title: __("Distribute {0}h", [plan.remaining]),
			fields: [
				{ fieldtype: "HTML", fieldname: "note" },
				{
					fieldtype: "Table",
					fieldname: "months",
					label: __("Months"),
					cannot_add_rows: true,
					cannot_delete_rows: true,
					in_place_edit: true,
					data: months,
					get_data: () => months,
					fields: [
						{
							fieldname: "month",
							label: __("Month"),
							fieldtype: "Data",
							read_only: 1,
							in_list_view: 1,
						},
						{
							fieldname: "year",
							label: __("Year"),
							fieldtype: "Data",
							read_only: 1,
							in_list_view: 1,
						},
						{
							fieldname: "allocated",
							label: __("Allocated"),
							fieldtype: "Float",
							read_only: 1,
							in_list_view: 1,
						},
						{
							fieldname: "hours",
							label: __("Add"),
							fieldtype: "Float",
							in_list_view: 1,
						},
					],
				},
			],
			primary_action_label: __("Allocate"),
			primary_action: create,
		});
		opero.task_allocation.show_distribution_note(dialog, plan);
		opero.task_allocation.add_past_months_switch(dialog, reload);
		dialog.show();
	});
};

// Sits beside the Months title; the dialog's grid wrapper is the .grid-field holding that label.
opero.task_allocation.add_past_months_switch = function (dialog, reload) {
	const label = dialog.fields_dict.months.grid.wrapper.children(".control-label");
	$(`<label class="opero-include-past small text-muted" style="margin-left: var(--margin-md); font-weight: normal;">
		<input type="checkbox" style="vertical-align: middle;"> ${__("Include past months")}
	</label>`)
		.appendTo(label)
		.find("input")
		.on("change", (event) => reload(event.currentTarget.checked));
};

opero.task_allocation.distribution_note = function (plan) {
	const spread = !plan.months.length
		? __("All of this task's months are past. Tick Include past months to allocate them.")
		: plan.months.some((month) => month.hours > 0)
		? plan.evenly
			? __(
					"The hours left are split evenly across the months with nothing allocated yet, because the Holiday List does not cover all of them."
			  )
			: __(
					"The hours left are split by working days across the months with nothing allocated yet."
			  )
		: __("Every month listed already has hours. Type any extra hours in Add.");
	return spread;
};

opero.task_allocation.show_distribution_note = function (dialog, plan) {
	const $wrapper = dialog.fields_dict.note.$wrapper;
	$wrapper.html(
		`<p class="text-muted small">${opero.task_allocation.distribution_note(plan)}</p>`
	);
};

opero.task_allocation.load = function (frm) {
	const field = frm.get_field("custom_allocation_grid");
	if (!field) return;
	if (frm.is_new()) {
		field.$wrapper.html(`<p class="text-muted">${__("Save the task to allocate hours.")}</p>`);
		return;
	}
	frappe
		.xcall("opero.api.monthly_time_allocation.get_allocation_grid", { task: frm.doc.name })
		.then((grid) => opero.task_allocation.render(frm, grid));
};
