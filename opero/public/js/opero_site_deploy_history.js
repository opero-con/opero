// Deploy Center: what the website shows now, recent deploys, and rebuilding a failed build.

const WEBSITE_STATUS_COLORS = { Building: "orange", Live: "green", Failed: "red" };
const HISTORY_POLL_MS = 30000;

function renderHistory(frm) {
	frm.toggle_display && frm.toggle_display("deploy_log", false);
	const rows = frm.doc.deploy_log || [];
	renderWebsiteNow(frm, rows);
	const wrap = frm.get_field("history_html").$wrapper;
	if (!rows.length) {
		wrap.html(`<p class="text-muted">${__("No deploys yet.")}</p>`);
		return;
	}
	wrap.html(
		`<ul class="opero-history">${rows
			.map((row) => historyRowHtml(row, frm.has_perm("write")))
			.join("")}</ul>`
	);
	bindHistoryClicks(frm, wrap);
	scheduleHistoryPoll(frm, rows);
}

function renderWebsiteNow(frm, rows) {
	if (!frm.set_intro) {
		return;
	}
	const latest = rows[0];
	const live = rows.find((row) => row.website_status === "Live");
	if (latest && latest.website_status === "Failed") {
		const message = __(
			"The last deploy did not reach the website. The site still shows the previous version; open the build log for the reason."
		);
		frm.set_intro(
			`${frappe.utils.escape_html(message)} ${buildLink(latest, __("View build"))}`,
			"red"
		);
		return;
	}
	if (!live) {
		frm.set_intro("");
		return;
	}
	const building =
		latest && latest.website_status === "Building"
			? ` · ${__("a newer deploy is building")}`
			: "";
	frm.set_intro(`${__("Website now")}: ${deploySummary(live)}${building}`, "green");
}

function deploySummary(row) {
	const parts = [websiteStatusPill(row), commitLink(row.commit_url, row.sha)];
	parts.push(frappe.datetime.comment_when(row.deployed_on));
	const who = deployedByLabel(row.deployed_by);
	if (who) {
		parts.push(frappe.utils.escape_html(who));
	}
	parts.push(frappe.utils.escape_html(fileCountLabel(row.file_count)));
	const build = buildLink(row, __("build"));
	if (build) {
		parts.push(build);
	}
	return parts.join(" · ");
}

function historyRowHtml(row, canRebuild) {
	let rebuild = "";
	if (canRebuild && row.website_status === "Failed" && row.sha) {
		const sha = frappe.utils.escape_html(row.sha);
		rebuild = ` · <a href="#" class="opero-history-rebuild" data-sha="${sha}">${__(
			"Rebuild"
		)}</a>`;
	}
	return `<li>${deploySummary(row)}${rebuild}</li>`;
}

function fileCountLabel(count) {
	const total = Number(count || 0);
	return total === 1 ? __("1 file") : __("{0} files", [total]);
}

function websiteStatusPill(row) {
	const color = WEBSITE_STATUS_COLORS[row.website_status];
	if (!color) {
		return "";
	}
	return `<span class="indicator-pill ${color}">${frappe.utils.escape_html(
		__(row.website_status)
	)}</span>`;
}

function buildLink(row, label) {
	if (!row.build_url) {
		return "";
	}
	const href = frappe.utils.escape_html(row.build_url);
	return `<a href="${href}" target="_blank" rel="noopener">${frappe.utils.escape_html(
		label
	)} ↗</a>`;
}

function deployedByLabel(user) {
	if (!user) {
		return "";
	}
	return (frappe.user_info(user) || {}).fullname || user;
}

function shortSha(sha, url) {
	const fromSha = String(sha || "").trim();
	if (fromSha) {
		return fromSha.slice(0, 7);
	}
	return (
		String(url || "")
			.split("/")
			.pop() || ""
	).slice(0, 7);
}

function commitLink(url, sha) {
	const href = frappe.utils.escape_html(url || "");
	const abbrev = shortSha(sha, url);
	const label = frappe.utils.escape_html(abbrev ? __("commit {0}", [abbrev]) : __("commit"));
	if (!href || !abbrev) {
		return label;
	}
	return `<a href="${href}" target="_blank" rel="noopener">${label}</a>`;
}

function bindHistoryClicks(frm, wrap) {
	wrap.find(".opero-history-rebuild").on("click", (e) => {
		e.preventDefault();
		rebuildDeploy(frm, $(e.currentTarget).data("sha"));
	});
}

function rebuildDeploy(frm, sha) {
	frappe.confirm(
		__(
			"Run the website build for commit {0} again? Use this when the build failed for a reason outside the content, such as a hosting outage.",
			[frappe.utils.escape_html(shortSha(sha))]
		),
		() =>
			frappe.call({
				method: "opero.opero_site.build_status.rebuild_deploy",
				args: { sha },
				freeze: true,
				freeze_message: __("Asking GitHub to rebuild the website..."),
				callback(r) {
					const result = r.message || {};
					for (const row of frm.doc.deploy_log || []) {
						if (row.sha === sha) {
							row.website_status = result.website_status;
							row.build_url = result.build_url || row.build_url;
						}
					}
					renderHistory(frm);
				},
			})
	);
}

function scheduleHistoryPoll(frm, rows) {
	clearTimeout(frm._opero_history_timer);
	if (!rows.some((row) => row.website_status === "Building")) {
		return;
	}
	frm._opero_history_timer = setTimeout(() => refreshHistory(frm), HISTORY_POLL_MS);
}

function refreshHistory(frm) {
	if (frappe.get_route && frappe.get_route()[1] !== "Deploy Center") {
		return;
	}
	frappe.call({
		method: "frappe.client.get",
		args: { doctype: "Deploy Center", name: "Deploy Center" },
		callback(r) {
			frm.doc.deploy_log = (r.message || {}).deploy_log || [];
			renderHistory(frm);
		},
	});
}
