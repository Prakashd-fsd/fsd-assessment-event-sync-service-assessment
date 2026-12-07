const state = { meetings: [] };

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatDate(value) {
  if (!value) return "Date unknown";
  const date = new Date(`${value}T12:00:00`);
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    weekday: "short"
  }).format(date);
}

function formatTime(value) {
  if (!value) return "Time unknown";
  const [hours, minutes] = value.split(":").map(Number);
  const date = new Date(2025, 0, 1, hours, minutes);
  return new Intl.DateTimeFormat("en-US", {
    hour: "numeric",
    minute: "2-digit"
  }).format(date);
}

function sourceEntry(name, id, value) {
  if (value === null || value === undefined || value === "") return null;
  const displayValue = Array.isArray(value)
    ? (value.length ? value.join(", ") : "None listed")
    : String(value);
  return { name, id, value: displayValue };
}

function getFieldSources(meeting) {
  const crm = meeting.sourceRecords?.crm;
  const calendars = meeting.sourceRecords?.calendar || [];
  const crmId = crm?.crm_id;
  const crmValue = (field, value) => sourceEntry("CRM", crmId, value ?? crm?.[field]);
  const calendarValues = (field, valueForRecord = (record) => record[field]) =>
    calendars.map((record) => sourceEntry("Calendar", record.event_id, valueForRecord(record))).filter(Boolean);

  const crmStart = crmValue("meeting_time", crm?.meeting_time);
  const calendarStart = calendarValues("start_time", (record) => {
    const match = record.start_time?.match(/T(\d{2}:\d{2})/);
    return match ? match[1] : record.start_time;
  });
  const crmDate = crmValue("meeting_date", crm?.meeting_date);
  const calendarDate = calendarValues("start_time", (record) => record.start_time?.slice(0, 10));

  return [
    { label: "Title", entries: [crmValue("subject"), ...calendarValues("title")].filter(Boolean) },
    { label: "Date", entries: [crmDate, ...calendarDate].filter(Boolean) },
    { label: "Start time", entries: [crmStart, ...calendarStart].filter(Boolean) },
    { label: "End time", entries: calendarValues("end_time", (record) => {
      const match = record.end_time?.match(/T(\d{2}:\d{2})/);
      return match ? match[1] : record.end_time;
    }) },
    { label: "Client", entries: [crmValue("client_name")].filter(Boolean) },
    { label: "Company", entries: [crmValue("client_company")].filter(Boolean) },
    { label: "Location", entries: [crmValue("location"), ...calendarValues("location")].filter(Boolean) },
    { label: "Owner / organizer", entries: [crmValue("relationship_owner"), ...calendarValues("organizer")].filter(Boolean) },
    { label: "Status", entries: [crmValue("status"), ...calendarValues("status")].filter(Boolean) },
    { label: "Meeting type", entries: [crmValue("meeting_type")].filter(Boolean) },
    { label: "Notes / description", entries: [crmValue("notes"), ...calendarValues("description")].filter(Boolean) },
    { label: "Attendees", entries: calendarValues("attendees") },
    { label: "Recurring", entries: calendarValues("is_recurring", (record) =>
      typeof record.is_recurring === "boolean" ? (record.is_recurring ? "Yes" : "No") : record.is_recurring
    ) }
  ].filter((field) => field.entries.length);
}

function renderProvenance(meeting) {
  return getFieldSources(meeting).map((field) => `
    <div class="field-row">
      <div class="field-name">${escapeHtml(field.label)}</div>
      <div class="field-values">
        ${field.entries.map((entry) => `
          <div class="field-value">
            <span class="source-label ${entry.name.toLowerCase()}">${escapeHtml(entry.name)}<small>${escapeHtml(entry.id)}</small></span>
            <span>${escapeHtml(entry.value)}</span>
          </div>
        `).join("")}
      </div>
    </div>
  `).join("");
}

async function loadSummary() {
  const [health, summary] = await Promise.all([
    fetch("/api/health").then((response) => response.json()),
    fetch("/api/summary").then((response) => response.json())
  ]);
  document.querySelector("#health").innerHTML = "<span></span> Service healthy";

  const cards = [
    ["Reconciled", summary.reconciledCount],
    ["CRM only", summary.crmOnlyCount],
    ["Calendar only", summary.calendarOnlyCount],
    ["Conflicts", summary.conflictCount],
    ["Total", summary.totalMeetings]
  ];
  document.querySelector("#summary").innerHTML = cards.map(([label, count]) =>
    `<article class="stat"><strong>${count}</strong><span>${label}</span></article>`
  ).join("");

  const conflictBanner = document.querySelector("#conflict-banner");
  if (summary.conflictCount) {
    conflictBanner.hidden = false;
    conflictBanner.textContent =
      `${summary.conflictCount} meetings have source disagreements. Open a meeting to compare values and see each field's source.`;
  }
  if (summary.duplicateCalendarCount) {
    conflictBanner.hidden = false;
    conflictBanner.textContent += ` ${summary.duplicateCalendarCount} possible calendar duplicate record(s) detected: ${summary.duplicateCalendarIds.join(", ")}.`;
  }

  return health;
}

async function loadMeetings() {
  const params = new URLSearchParams();
  const source = document.querySelector("#source").value;
  const date = document.querySelector("#date").value;
  const search = document.querySelector("#search").value;
  if (source) params.set("source", source);
  if (date) params.set("date", date);
  if (search) params.set("search", search);

  const response = await fetch(`/api/meetings?${params}`);
  const data = await response.json();
  state.meetings = data.meetings;
  renderMeetings();
}

function renderMeetings() {
  const container = document.querySelector("#meetings");
  if (!state.meetings.length) {
    container.innerHTML = `<div class="empty">No meetings match these filters.</div>`;
    return;
  }

  container.innerHTML = state.meetings.map((meeting) => {
    const conflictCount = Object.keys(meeting.conflicts).length;
    const sourceBadges = meeting.sources.map((source) =>
      `<span class="badge ${source}">${escapeHtml(source)}</span>`
    ).join("");
    const conflictDetails = Object.entries(meeting.conflicts).map(([field, values]) => `
      <div class="conflict-row">
        <strong>${escapeHtml(field)} differs</strong>
        <span><b>CRM · ${escapeHtml(meeting.provenance.crm || "record")}:</b> ${escapeHtml(values.crm)}</span>
        <span><b>Calendar · ${escapeHtml(meeting.provenance.calendar.join(", ") || "record")}:</b> ${escapeHtml(values.calendar)}</span>
      </div>
    `).join("");
    const conflictSummary = conflictCount
      ? `<span class="badge conflict">${conflictCount} conflict${conflictCount === 1 ? "" : "s"}</span>`
      : "";

    return `
      <article class="meeting">
        <div class="meeting-main">
          <div class="meeting-date">
            <strong>${escapeHtml(formatDate(meeting.date).replace(/,.*$/, ""))}</strong>
            <span>${escapeHtml(formatTime(meeting.time))}</span>
          </div>
          <div>
            <h2>${escapeHtml(meeting.title)}</h2>
            <div class="meta">
              ${meeting.client ? `<span>${escapeHtml(meeting.client)}</span>` : ""}
              ${meeting.company ? `<span>${escapeHtml(meeting.company)}</span>` : ""}
              ${meeting.location ? `<span>${escapeHtml(meeting.location)}</span>` : ""}
              ${meeting.owner ? `<span>${escapeHtml(meeting.owner)}</span>` : ""}
            </div>
          </div>
          <div class="badges">
            ${sourceBadges}
            <span class="badge status">${escapeHtml(meeting.status)}</span>
            ${conflictSummary}
          </div>
        </div>
        <details class="provenance">
          <summary>View field sources and original values</summary>
          <div class="provenance-content">
            ${conflictCount ? `<section class="conflicts"><h3>Conflicting values</h3>${conflictDetails}</section>` : ""}
            ${meeting.duplicateCalendarIds.length ? `
              <div class="duplicate-note">
                <strong>Possible duplicate calendar records</strong>
                <span>${escapeHtml(meeting.duplicateCalendarIds.join(", "))}</span>
              </div>
            ` : ""}
            <section class="field-list" aria-label="Field values by source">
              <h3>Field-by-field source data</h3>
              ${renderProvenance(meeting)}
            </section>
          </div>
        </details>
      </article>
    `;
  }).join("");
}

document.querySelector("#search").addEventListener("input", () => loadMeetings());
document.querySelector("#source").addEventListener("change", () => loadMeetings());
document.querySelector("#date").addEventListener("change", () => loadMeetings());
document.querySelector("#clear").addEventListener("click", () => {
  document.querySelector("#search").value = "";
  document.querySelector("#source").value = "";
  document.querySelector("#date").value = "";
  loadMeetings();
});

loadSummary().then(loadMeetings).catch(() => {
  document.querySelector("#health").textContent = "Service unavailable";
  document.querySelector("#meetings").innerHTML = '<div class="empty">Could not load meetings.</div>';
});
