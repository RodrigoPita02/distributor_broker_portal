(() => {
  const FILTER_IDS = [
    "req",
    "manufacturer_part_number",
    "supplier",
    "requester",
    "plant",
    "date_from",
    "date_to",
  ];

  const LABELS = {
    req: "REQ#",
    manufacturer_part_number: "Manufacturer Part Number",
    supplier: "Supplier",
    requester: "Requester",
    plant: "Plant",
    date_from: "Date from",
    date_to: "Date to",
  };

  const NUMERIC_COLUMNS = new Set([
    "Line Impact (in days)",
    "QTY Requested",
    "Qty Available",
    "Unit Price USD",
    "Unit Price EUR",
    "Standard Cost",
    "Total Broker Price ($)",
    "Total Production Price ($)",
    "PPV ($)",
  ]);

  const DATE_COLUMNS = new Set(["Date of Request", "Quote date"]);

  const state = {
    page: 1,
    pageSize: 50,
    total: 0,
    pages: 1,
    columns: [],
    sortBy: "Date of Request",
    sortDir: "desc",
    searched: false,
    searchRequest: 0,
    optionsRequest: 0,
    exporting: false,
    refreshing: false,
  };

  let optionsTimer = null;
  let toastTimer = null;

  const el = (id) => {
    const node = document.getElementById(id);
    if (!node) {
      throw new Error(
        `Missing UI element #${id}. Hard-refresh the page (Ctrl+F5) or pull the latest app.js/index.html.`
      );
    }
    return node;
  };

  // Fail fast if an outdated app.js/HTML mix is being served from cache.
  ["search", "summary", "table-wrap", "export", "chips", "banner"].forEach((id) => el(id));

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    })[char]);
  }

  function filters() {
    const data = {};
    for (const id of FILTER_IDS) {
      const value = el(id).value.trim();
      if (value) data[id] = value;
    }
    return data;
  }

  function activeFilterCount() {
    return Object.keys(filters()).length;
  }

  function setBanner(type, message) {
    const banner = el("banner");
    if (!message) {
      banner.className = "banner hidden";
      banner.textContent = "";
      return;
    }
    banner.className = `banner ${type}`;
    banner.textContent = message;
  }

  function toast(message) {
    const node = el("toast");
    node.textContent = message;
    node.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => node.classList.add("hidden"), 3500);
  }

  function formatDate(value) {
    if (!/^\d{4}-\d{2}-\d{2}/.test(String(value))) return value;
    const [year, month, day] = String(value).slice(0, 10).split("-").map(Number);
    return `${month}/${day}/${year}`;
  }

  function displayValue(column, value) {
    if (value === null || value === undefined || value === "") return "—";
    if (DATE_COLUMNS.has(column)) return formatDate(value);
    return value;
  }

  function updateActiveFiltersLabel() {
    const count = activeFilterCount();
    el("active-filters").textContent = count
      ? `${count} active filter${count === 1 ? "" : "s"}`
      : "No active filters";
  }

  function renderChips() {
    const active = filters();
    el("chips").innerHTML = Object.entries(active)
      .map(
        ([key, value]) => `
        <span class="chip">
          <span><b>${escapeHtml(LABELS[key])}:</b> ${escapeHtml(value)}</span>
          <button type="button" data-clear="${escapeHtml(key)}" aria-label="Clear ${escapeHtml(LABELS[key])}">×</button>
        </span>`
      )
      .join("");
    updateActiveFiltersLabel();
  }

  async function parseError(response) {
    try {
      const payload = await response.json();
      if (typeof payload.detail === "string") return payload.detail;
      return "Request failed.";
    } catch {
      return "Request failed.";
    }
  }

  async function post(url, body, signal) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
    if (!response.ok) throw new Error(await parseError(response));
    return response;
  }

  function setSourceStatus(health) {
    const pill = el("source-pill");
    const updated = el("last-updated");
    const stamp = health.last_success_at || health.last_loaded;
    updated.textContent = stamp
      ? `Last update: ${new Date(stamp * 1000).toLocaleString()}`
      : "Last update: —";

    if (health.status === "ok") {
      pill.className = "pill pill-ok";
      pill.textContent = health.data_source === "sharepoint" ? "SharePoint connected" : "Local workbook ready";
      setBanner(health.cache_stale ? "warning" : "", health.message || "");
    } else if (health.status === "degraded") {
      pill.className = "pill pill-warn";
      pill.textContent = "Cached data (source unavailable)";
      setBanner("warning", health.message || "Serving cached data.");
    } else {
      pill.className = "pill pill-error";
      pill.textContent = "Data unavailable";
      setBanner("error", health.message || "Unable to load workbook data.");
    }
  }

  async function loadHealth() {
    try {
      const response = await fetch("/api/health");
      if (!response.ok) throw new Error(await parseError(response));
      setSourceStatus(await response.json());
    } catch (error) {
      setSourceStatus({
        status: "unavailable",
        message: error.message,
        last_loaded: null,
        last_success_at: null,
      });
    }
  }

  async function loadOptions() {
    const requestNo = ++state.optionsRequest;
    const snapshot = filters();
    try {
      const data = await (await post("/api/options", { filters: snapshot })).json();
      if (requestNo !== state.optionsRequest) return;
      for (const id of ["requester", "plant"]) {
        const select = el(id);
        const current = select.value;
        const values = data[id] || [];
        select.innerHTML =
          `<option value="">All ${LABELS[id].toLowerCase()}s</option>` +
          values.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`).join("");
        if (values.includes(current)) select.value = current;
        else select.value = "";
      }
      renderChips();
    } catch (error) {
      if (requestNo === state.optionsRequest) toast(error.message);
    }
  }

  function scheduleOptions() {
    clearTimeout(optionsTimer);
    optionsTimer = setTimeout(loadOptions, 300);
  }

  function showLoading() {
    el("table-wrap").innerHTML = `
      <div class="loading-state">
        <div class="spinner" aria-hidden="true"></div>
        <h3>Loading results</h3>
        <p>Applying filters and preparing the current page.</p>
      </div>`;
  }

  function updatePager() {
    const pager = el("pager");
    if (!state.searched) {
      pager.classList.add("hidden");
      return;
    }
    pager.classList.remove("hidden");
    el("page-label").textContent = `Page ${state.page} of ${state.pages}`;
    el("prev-page").disabled = state.page <= 1;
    el("next-page").disabled = state.page >= state.pages;
  }

  function renderRows(rows) {
    if (!rows.length) {
      el("table-wrap").innerHTML = `
        <div class="empty-state">
          <h3>No results found</h3>
          <p>No records match the selected filters. Try adjusting or clearing filters.</p>
        </div>`;
      updatePager();
      return;
    }

    const head = state.columns
      .map((column) => {
        const sortMark =
          state.sortBy === column ? (state.sortDir === "asc" ? " ▲" : " ▼") : "";
        const cls = NUMERIC_COLUMNS.has(column) ? "num" : DATE_COLUMNS.has(column) ? "date" : "";
        return `<th class="${cls}" data-col="${escapeHtml(column)}" scope="col">${escapeHtml(column)}${sortMark}</th>`;
      })
      .join("");

    const body = rows
      .map((row) => {
        const cells = state.columns
          .map((column) => {
            const raw = row[column];
            const empty = raw === null || raw === undefined || raw === "";
            const shown = displayValue(column, raw);
            const cls = [
              NUMERIC_COLUMNS.has(column) ? "num" : "",
              DATE_COLUMNS.has(column) ? "date" : "",
              empty ? "empty-cell" : "",
            ]
              .filter(Boolean)
              .join(" ");
            return `<td class="${cls}" title="${escapeHtml(shown)}">${escapeHtml(shown)}</td>`;
          })
          .join("");
        return `<tr>${cells}</tr>`;
      })
      .join("");

    el("table-wrap").innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
    document.querySelectorAll("th[data-col]").forEach((header) => {
      header.addEventListener("click", () => {
        const column = header.dataset.col;
        if (state.sortBy === column) {
          state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
        } else {
          state.sortBy = column;
          state.sortDir = "asc";
        }
        state.page = 1;
        search();
      });
    });
    updatePager();
  }

  async function search() {
    const requestNo = ++state.searchRequest;
    el("search").disabled = true;
    showLoading();
    el("summary").textContent = "Searching…";
    try {
      const payload = {
        filters: filters(),
        page: state.page,
        page_size: state.pageSize,
        sort_by: state.sortBy,
        sort_dir: state.sortDir,
      };
      const data = await (await post("/api/search", payload)).json();
      if (requestNo !== state.searchRequest) return;
      state.total = data.total;
      state.pages = data.pages;
      state.page = data.page;
      state.pageSize = data.page_size;
      state.columns = data.columns;
      state.searched = true;
      renderChips();
      renderRows(data.rows);
      el("summary").textContent = `${data.total.toLocaleString()} result${data.total === 1 ? "" : "s"}`;
      el("results-hint").textContent = data.total
        ? `Showing page ${data.page} of ${data.pages}.`
        : "No matching rows for the current filters.";
      el("export").disabled = data.total === 0;
    } catch (error) {
      if (requestNo !== state.searchRequest) return;
      el("summary").textContent = "Search failed";
      el("table-wrap").innerHTML = `
        <div class="empty-state">
          <h3>Unable to load results</h3>
          <p>${escapeHtml(error.message)}</p>
        </div>`;
      toast(error.message);
    } finally {
      if (requestNo === state.searchRequest) el("search").disabled = false;
    }
  }

  function showExportModal() {
    const active = filters();
    el("modal-text").textContent = `An Excel file will be generated with ${state.total.toLocaleString()} filtered result(s).`;
    el("modal-filters").innerHTML = Object.keys(active).length
      ? `<ul>${Object.entries(active)
          .map(([key, value]) => `<li><b>${escapeHtml(LABELS[key])}:</b> ${escapeHtml(value)}</li>`)
          .join("")}</ul>`
      : "<p><b>No filters applied.</b> All currently matching results will be exported.</p>";
    el("modal").classList.remove("hidden");
    el("confirm").focus();
  }

  async function exportFile() {
    if (state.exporting) return;
    state.exporting = true;
    el("confirm").disabled = true;
    el("export").disabled = true;
    el("confirm").textContent = "Generating…";
    try {
      const response = await post("/api/export", { filters: filters() });
      const blob = await response.blob();
      const anchor = document.createElement("a");
      anchor.href = URL.createObjectURL(blob);
      const disposition = response.headers.get("content-disposition") || "";
      anchor.download = (disposition.match(/filename="([^"]+)"/) || [])[1] || "export.xlsx";
      anchor.click();
      URL.revokeObjectURL(anchor.href);
      el("modal").classList.add("hidden");
      toast("Excel file generated successfully.");
      setBanner("success", "Export completed successfully.");
    } catch (error) {
      toast(error.message);
      setBanner("error", error.message);
    } finally {
      state.exporting = false;
      el("confirm").disabled = false;
      el("confirm").textContent = "Generate Excel";
      el("export").disabled = state.total === 0;
    }
  }

  async function refreshData() {
    if (state.refreshing) return;
    state.refreshing = true;
    el("refresh").disabled = true;
    el("refresh").textContent = "Refreshing…";
    try {
      const payload = await (await post("/api/refresh", {})).json();
      await loadHealth();
      await loadOptions();
      if (state.searched) await search();
      toast(payload.message || "Source data refreshed.");
    } catch (error) {
      toast(error.message);
      setBanner("error", error.message);
    } finally {
      state.refreshing = false;
      el("refresh").disabled = false;
      el("refresh").textContent = "Refresh";
    }
  }

  function clearFilter(id) {
    el(id).value = "";
    state.page = 1;
    scheduleOptions();
    if (state.searched) search();
    else renderChips();
  }

  function clearAll() {
    FILTER_IDS.forEach((id) => {
      el(id).value = "";
    });
    state.page = 1;
    loadOptions();
    search();
  }

  el("search").addEventListener("click", () => {
    state.page = 1;
    search();
  });
  el("clear").addEventListener("click", clearAll);
  el("export").addEventListener("click", showExportModal);
  el("cancel").addEventListener("click", () => el("modal").classList.add("hidden"));
  el("confirm").addEventListener("click", exportFile);
  el("refresh").addEventListener("click", refreshData);
  el("prev-page").addEventListener("click", () => {
    if (state.page > 1) {
      state.page -= 1;
      search();
    }
  });
  el("next-page").addEventListener("click", () => {
    if (state.page < state.pages) {
      state.page += 1;
      search();
    }
  });
  el("page-size").addEventListener("change", () => {
    state.pageSize = Number(el("page-size").value);
    state.page = 1;
    if (state.searched) search();
  });

  el("chips").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-clear]");
    if (!button) return;
    clearFilter(button.dataset.clear);
  });

  ["requester", "plant", "date_from", "date_to"].forEach((id) => {
    el(id).addEventListener("change", () => {
      state.page = 1;
      scheduleOptions();
    });
  });
  ["req", "manufacturer_part_number", "supplier"].forEach((id) => {
    el(id).addEventListener("input", () => {
      state.page = 1;
      scheduleOptions();
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !el("modal").classList.contains("hidden")) {
      el("modal").classList.add("hidden");
    }
    if (event.key === "Enter" && event.target.matches("input, select")) {
      event.preventDefault();
      state.page = 1;
      search();
    }
  });

  loadHealth();
  loadOptions();
})();
