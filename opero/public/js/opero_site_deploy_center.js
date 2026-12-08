// Deploy Center: changes waiting to deploy, and deploying the ticked ones.
// Website status and history live in opero_site_deploy_history.js.
/* global renderStatus, renderHistory */

frappe.ui.form.on("Deploy Center", {
	refresh(frm) {
		frm.disable_save();
		renderStatus(frm);
		renderHistory(frm);
		bindPendingPush(frm);
		if (!frm.has_perm("write")) {
			return;
		}
		updateDeployButton(frm);
		frm.page.add_menu_item(__("Check GitHub again"), () => syncPending(frm));
		frm.page.add_menu_item(__("Load all from website"), () => loadAllFromWebsite(frm));
		loadPending(frm);
	},
});

const PROGRESS_EVENT = "opero_site_progress";
const PENDING_EVENT = "opero_site_pending";
const SEARCH_FROM_ROWS = 15;
const CONFIRM_LIST_UP_TO = 10;
const TYPE_LABELS = {
	"Site pages": "Site page",
	Publications: "Publication",
	Team: "Team member",
	Enterprises: "Enterprise",
	Partners: "Partner",
};
const TYPE_ORDER = ["Site page", "Publication", "Team member", "Enterprise", "Partner", "File"];
const CHANGE_VERBS = {
	"To publish": "Publish",
	"To update": "Update",
	"To unpublish": "Unpublish",
};

function typeLabel(row) {
	return TYPE_LABELS[row.group] || "File";
}

function changeVerb(row) {
	return CHANGE_VERBS[row.website_status] || (row.action === "delete" ? "Remove" : "Update");
}

function sortedChanges(files) {
	const order = (row) => TYPE_ORDER.indexOf(typeLabel(row));
	return files
		.slice()
		.sort(
			(a, b) => order(a) - order(b) || (a.title || a.path).localeCompare(b.title || b.path)
		);
}

function renderPending(frm, wrap, payload) {
	const files = (payload && payload.files) || [];
	const pending = new Set(files.map((row) => row.path));
	frm._opero_selected = new Set(
		[...(frm._opero_selected || [])].filter((path) => pending.has(path))
	);
	if (!files.length) {
		const message = (payload && payload.message) || __("Nothing to deploy.");
		wrap.html(`<p class="opero-changes-empty">${frappe.utils.escape_html(message)}</p>`);
		updateDeployButton(frm);
		return;
	}
	const search =
		files.length > SEARCH_FROM_ROWS
			? `<input type="search" class="form-control input-sm opero-changes-search" placeholder="${__(
					"Search"
			  )}">`
			: "";
	const rows = sortedChanges(files)
		.map((row) => changeRowHtml(row, frm._opero_selected.has(row.path)))
		.join("");
	wrap.html(`${search}<table class="opero-changes">
		<thead><tr>
			<th class="opero-changes__check"><input type="checkbox" class="opero-changes-all" aria-label="${__(
				"Select all"
			)}"></th>
			<th>${__("Title")}</th><th>${__("Type")}</th><th>${__("Change")}</th><th></th>
		</tr></thead>
		<tbody>${rows}</tbody>
	</table>`);
	bindChanges(frm, wrap);
	updateDeployButton(frm, wrap);
}

function changeRowHtml(row, isSelected = false) {
	const path = frappe.utils.escape_html(row.path);
	const title = frappe.utils.escape_html(row.title || row.path);
	const search = frappe.utils.escape_html(`${row.title || ""} ${row.path}`.toLowerCase());
	const checked = isSelected ? " checked" : "";
	const load =
		row.path.startsWith("content/") && row.path.endsWith(".md")
			? `<a href="#" class="small opero-pending-load" data-path="${path}" data-title="${title}">${__(
					"Load from website"
			  )}</a>`
			: "";
	return `<tr class="opero-change" data-search="${search}">
		<td class="opero-changes__check"><input type="checkbox" class="opero-pending-select" data-path="${path}"${checked}></td>
		<td title="${path}">${recordLink(row, title)}</td>
		<td class="text-muted">${__(typeLabel(row))}</td>
		<td>${__(changeVerb(row))}</td>
		<td class="opero-changes__more"><button class="btn btn-xs btn-link opero-change-diff" data-path="${path}">${__(
		"Changes"
	)} ⌄</button></td>
	</tr>
	<tr class="opero-change-detail" hidden><td></td><td colspan="4"><div class="opero-change-detail__diff"></div>${load}</td></tr>`;
}

function recordLink(row, title) {
	if (!row.doctype || (!row.is_single && !row.docname)) {
		return title;
	}
	const doctype = frappe.utils.escape_html(row.doctype);
	const docname = row.is_single
		? ""
		: ` data-docname="${frappe.utils.escape_html(row.docname)}"`;
	return `<a href="#" class="opero-pending-open" data-doctype="${doctype}"${docname}>${title}</a>`;
}

function updateDeployButton(frm, wrap) {
	const count = (frm._opero_selected || new Set()).size;
	if (frm.page && frm.page.set_primary_action) {
		frm.page.set_primary_action(count ? __("Deploy {0}", [count]) : __("Deploy"), () =>
			reviewSelectedDeploy(frm)
		);
	}
	if (wrap) {
		const boxes = wrap.find(".opero-change:not(.is-hidden) .opero-pending-select").toArray();
		wrap.find(".opero-changes-all").prop(
			"checked",
			boxes.length > 0 && boxes.every((box) => box.checked)
		);
	}
}

function bindChanges(frm, wrap) {
	wrap.find(".opero-pending-select").on("change", (e) => {
		const path = $(e.currentTarget).data("path");
		if (e.currentTarget.checked) {
			frm._opero_selected.add(path);
		} else {
			frm._opero_selected.delete(path);
		}
		updateDeployButton(frm, wrap);
	});
	wrap.find(".opero-changes-all").on("change", (e) => {
		const checked = e.currentTarget.checked;
		wrap.find(".opero-change:not(.is-hidden) .opero-pending-select").each((_index, box) => {
			box.checked = checked;
			const path = $(box).data("path");
			checked ? frm._opero_selected.add(path) : frm._opero_selected.delete(path);
		});
		updateDeployButton(frm, wrap);
	});
	wrap.find(".opero-changes-search").on("input", (e) => {
		filterChanges(wrap, e.currentTarget.value);
		updateDeployButton(frm, wrap);
	});
	wrap.find(".opero-change-diff").on("click", (e) => {
		e.preventDefault();
		const button = $(e.currentTarget);
		toggleChangeDetail(
			button.closest(".opero-change").next(".opero-change-detail"),
			button.data("path")
		);
	});
	bindRecordLinks(frm, wrap);
}

function filterChanges(wrap, query) {
	const text = String(query || "")
		.trim()
		.toLowerCase();
	wrap.find(".opero-change").each((_index, el) => {
		const row = $(el);
		const hidden = Boolean(text) && !String(row.data("search")).includes(text);
		row.toggleClass("is-hidden", hidden);
		if (hidden) {
			row.next(".opero-change-detail").prop("hidden", true);
		}
	});
}

function bindRecordLinks(frm, wrap) {
	wrap.find(".opero-pending-load").on("click", (e) => {
		e.preventDefault();
		const el = $(e.currentTarget);
		loadFileFromWebsite(frm, el.data("path"), el.data("title"));
	});
	wrap.find(".opero-pending-open").on("click", (e) => {
		e.preventDefault();
		const el = $(e.currentTarget);
		if (el.data("docname")) {
			frappe.set_route("Form", el.data("doctype"), el.data("docname"));
		} else {
			frappe.set_route("Form", el.data("doctype"));
		}
	});
}

function toggleChangeDetail(detail, path) {
	if (!detail.prop("hidden")) {
		detail.prop("hidden", true);
		return;
	}
	detail.prop("hidden", false);
	const box = detail.find(".opero-change-detail__diff");
	if (box.data("loaded")) {
		return;
	}
	box.html(`<p class="text-muted">${__("Loading...")}</p>`);
	frappe.call({
		method: "opero.opero_site.publish.preview_content_diff",
		args: { path },
		callback(r) {
			box.data("loaded", true).html(renderDiffHtml(r.message || {}));
		},
		error() {
			box.html(`<p class="text-danger">${__("Could not load the changes.")}</p>`);
		},
	});
}

function setBusy(frm, busy) {
	frm._opero_busy = busy;
	if (frm.page.btn_primary) {
		frm.page.btn_primary.prop("disabled", busy);
	}
	if (frm.page.btn_secondary) {
		frm.page.btn_secondary.prop("disabled", busy);
	}
}

function showProgress(wrap, label) {
	wrap.html(`<div class="opero-deploy-progress">
		<div class="progress" style="height: 8px;">
			<div class="progress-bar progress-bar-striped progress-bar-animated" style="width: 100%;"></div>
		</div>
		<p class="text-muted opero-deploy-label" style="margin-top: 8px;">${frappe.utils.escape_html(
			label
		)}</p>
	</div>`);
}

function bindProgress(wrap) {
	if (!frappe.realtime || !frappe.realtime.on) {
		return () => {};
	}
	if (frappe.realtime.off) {
		frappe.realtime.off(PROGRESS_EVENT);
	}
	const handler = (data) => {
		const total = Number(data.total || 0);
		const done = Number(data.done || 0);
		const pct = total ? Math.max(4, Math.round((done / total) * 100)) : 100;
		const bar = wrap.find(".progress-bar");
		bar.removeClass("progress-bar-striped progress-bar-animated");
		bar.css("width", `${pct}%`);
		if (data.path) {
			wrap.find(".opero-deploy-label").text(data.path);
		}
	};
	frappe.realtime.on(PROGRESS_EVENT, handler);
	return () => {
		if (frappe.realtime.off) {
			frappe.realtime.off(PROGRESS_EVENT);
		}
	};
}

function diffLineClass(line) {
	if (line.startsWith("+")) {
		return "is-add";
	}
	if (line.startsWith("-")) {
		return "is-del";
	}
	if (line.startsWith("@@")) {
		return "is-hunk";
	}
	return "";
}

function renderDiffHtml(payload) {
	if (payload.is_binary) {
		return `<p class="text-muted">${__("Binary file changed; no text diff available.")}</p>`;
	}
	if (payload.is_new) {
		const lines = (payload.diff || [])
			.map(
				(line) =>
					`<div class="opero-diff__line is-add">+ ${frappe.utils.escape_html(
						line
					)}</div>`
			)
			.join("");
		return `<div class="opero-diff">${lines}</div>`;
	}
	if (payload.is_delete) {
		const lines = (payload.diff || [])
			.map(
				(line) =>
					`<div class="opero-diff__line is-del">- ${frappe.utils.escape_html(
						line
					)}</div>`
			)
			.join("");
		return `<div class="opero-diff">${lines}</div>`;
	}
	const lines = (payload.diff || []).filter(
		(line) => !line.startsWith("---") && !line.startsWith("+++")
	);
	if (!lines.length) {
		return `<p class="text-muted">${frappe.utils.escape_html(
			payload.message || __("No differences.")
		)}</p>`;
	}
	const rendered = lines
		.map(
			(line) =>
				`<div class="opero-diff__line ${diffLineClass(line)}">${frappe.utils.escape_html(
					line
				)}</div>`
		)
		.join("");
	return `<div class="opero-diff">${rendered}</div>`;
}

function bindPendingPush(frm) {
	if (!frappe.realtime || !frappe.realtime.on || frm._opero_pending_bound) {
		return;
	}
	frm._opero_pending_bound = true;
	frappe.realtime.on(PENDING_EVENT, (data) => {
		pushPending(frm, data);
	});
}

function pushPending(frm, data) {
	const incoming = (data && data.files) || [];
	if (!incoming.length) {
		return;
	}
	if (frm._opero_busy) {
		frm._opero_pending_queue = (frm._opero_pending_queue || []).concat(incoming);
		return;
	}
	applyPendingFiles(frm, incoming);
}

function applyPendingQueue(frm) {
	const queued = frm._opero_pending_queue || [];
	frm._opero_pending_queue = [];
	if (queued.length) {
		applyPendingFiles(frm, queued);
	}
}

function applyPendingFiles(frm, incoming) {
	const byPath = {};
	for (const row of frm._opero_pending_files || []) {
		byPath[row.path] = row;
	}
	for (const row of incoming) {
		if (row && row.path) {
			byPath[row.path] = row;
		}
	}
	const files = Object.keys(byPath)
		.sort()
		.map((path) => byPath[path]);
	frm._opero_pending_files = files;
	renderPending(frm, frm.get_field("pending_html").$wrapper, { files });
}

function loadPending(frm) {
	if (frm._opero_busy) {
		return;
	}
	const wrap = frm.get_field("pending_html").$wrapper;
	setBusy(frm, true);
	frappe.call({
		method: "opero.opero_site.publish.preview_pending",
		callback(r) {
			setBusy(frm, false);
			const payload = r.message || {};
			frm._opero_pending_files = payload.files || [];
			renderPending(frm, wrap, payload);
			applyPendingQueue(frm);
		},
		error() {
			setBusy(frm, false);
			wrap.html(
				`<p class="text-danger">${__("Could not load pending website changes.")}</p>`
			);
			applyPendingQueue(frm);
		},
	});
}

function syncPending(frm) {
	if (frm._opero_busy) {
		return;
	}
	const wrap = frm.get_field("pending_html").$wrapper;
	showProgress(wrap, __("Checking the public site repository..."));
	const stop = bindProgress(wrap);
	setBusy(frm, true);
	frappe.call({
		method: "opero.opero_site.publish.preview_deploy",
		callback(r) {
			stop();
			setBusy(frm, false);
			const payload = r.message || {};
			frm._opero_pending_files = payload.files || [];
			renderPending(frm, wrap, payload);
			applyPendingQueue(frm);
		},
		error() {
			stop();
			setBusy(frm, false);
			wrap.html(`<p class="text-danger">${__("Could not compare Desk with GitHub.")}</p>`);
			applyPendingQueue(frm);
		},
	});
}

function reviewSelectedDeploy(frm) {
	const paths = [...(frm._opero_selected || [])];
	if (frm._opero_busy) {
		return;
	}
	if (!paths.length) {
		frappe.msgprint(__("Tick the changes to deploy."));
		return;
	}
	frappe.call({
		method: "opero.opero_site.publish.preview_selected_deploy",
		args: { paths },
		freeze: true,
		freeze_message: __("Checking the public site repository..."),
		callback(r) {
			const payload = r.message || {};
			frappe.confirm(selectedDeployMessage(payload.files || [], paths), () =>
				deploySelected(frm, payload.paths)
			);
		},
	});
}

function selectedDeployMessage(files, selectedPaths = []) {
	if (!files.length) {
		return __(
			"The website already matches the ticked records. Deploying marks them up to date."
		);
	}
	const selected = new Set(selectedPaths);
	const lines =
		files.length <= CONFIRM_LIST_UP_TO
			? files.map((row) => {
					const title = frappe.utils.escape_html(row.title || row.path);
					const note =
						selected.size && !selected.has(row.path)
							? ` <span class="text-muted">${__("(left by a rename)")}</span>`
							: "";
					return `<li>${__(changeVerb(row))} ${title}${note}</li>`;
			  })
			: verbCounts(files).map(([verb, count]) => `<li>${__(verb)}: ${count}</li>`);
	return `${__("Deploy to the website:")}<ul class="opero-confirm">${lines.join("")}</ul>${__(
		"Unticked changes stay waiting."
	)}`;
}

function verbCounts(files) {
	const counts = {};
	for (const row of files) {
		const verb = changeVerb(row);
		counts[verb] = (counts[verb] || 0) + 1;
	}
	return Object.entries(counts);
}

function deploySelected(frm, paths) {
	const wrap = frm.get_field("pending_html").$wrapper;
	showProgress(wrap, __("Deploying to the public site..."));
	const stop = bindProgress(wrap);
	setBusy(frm, true);
	frappe.call({
		method: "opero.opero_site.publish.deploy_selected",
		args: { paths },
		callback(r) {
			stop();
			setBusy(frm, false);
			frm._opero_selected = new Set();
			const payload = r.message || {};
			if (payload.commit_url) {
				frappe.show_alert({
					message: __("Sent to the website. The build is running."),
					indicator: "green",
				});
				frm.reload_doc();
				return;
			}
			frappe.show_alert({
				message: payload.message || __("No content changes."),
				indicator: "blue",
			});
			loadPending(frm);
		},
		error() {
			stop();
			setBusy(frm, false);
			loadPending(frm);
		},
	});
}

function loadFileFromWebsite(frm, path, title) {
	if (frm._opero_busy) {
		return;
	}
	frappe.confirm(
		__(
			"Replace {0} in Desk with the version on the website? Desk changes to it that are not deployed are lost. Other pending changes stay.",
			[`<strong>${frappe.utils.escape_html(title || path)}</strong>`]
		),
		() => {
			setBusy(frm, true);
			frappe.call({
				method: "opero.opero_site.load.load_file_from_website",
				args: { path },
				freeze: true,
				freeze_message: __("Loading from the website..."),
				callback(r) {
					setBusy(frm, false);
					const files = (frm._opero_pending_files || []).filter(
						(row) => row.path !== path
					);
					frm._opero_pending_files = files;
					renderPending(frm, frm.get_field("pending_html").$wrapper, { files });
					frappe.show_alert({ message: (r.message || {}).message, indicator: "green" });
				},
				error() {
					setBusy(frm, false);
				},
			});
		}
	);
}

function loadAllFromWebsite(frm) {
	if (frm._opero_busy) {
		return;
	}
	frappe.confirm(
		__(
			"Load every changed file from the website? Desk changes that are not deployed are lost for each record the website changes. Extra personnel on this site are kept."
		),
		() => {
			setBusy(frm, true);
			frappe.call({
				method: "opero.opero_site.load.load_from_website",
				freeze: true,
				freeze_message: __("Loading from the website..."),
				callback(r) {
					setBusy(frm, false);
					frappe.msgprint((r.message || {}).message || __("Website content loaded."));
					loadPending(frm);
				},
				error() {
					setBusy(frm, false);
				},
			});
		}
	);
}
