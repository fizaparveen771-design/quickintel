"use strict";

(() => {
  const report = window.QUICKINTEL_REPORT;
  const byId = id => document.getElementById(id);
  const pages = {
    overview: ["Overview", "Performance overview", "Demand, sales and delivery performance across the supplied order history."],
    demand: ["Demand", "Order demand", "Explore when orders are placed and which areas and categories generate demand."],
    delivery: ["Delivery", "Delivery performance", "Review delivery speed, reliability and the relationship between distance and duration."],
    sales: ["Sales", "Delivered sales", "Compare order totals across categories, stores and reporting months."],
    operations: ["Operations", "Customers and operations", "Explore repeat orders, feedback, campaign returns and inventory movement."]
  };
  const number = new Intl.NumberFormat("en-IN", {maximumFractionDigits: 2});
  const inr = new Intl.NumberFormat("en-IN", {style: "currency", currency: "INR", maximumFractionDigits: 0});
  const exactInr = new Intl.NumberFormat("en-IN", {style: "currency", currency: "INR"});
  const short = new Intl.NumberFormat("en-IN", {notation: "compact", maximumFractionDigits: 1});
  const month = new Intl.DateTimeFormat("en-IN", {month: "short", year: "2-digit", timeZone: "UTC"});
  const date = new Intl.DateTimeFormat("en-IN", {dateStyle: "medium", timeZone: "UTC"});
  const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const durationLabels = ["Under 10 min", "10–19 min", "20–29 min", "30–39 min", "40–49 min", "50–59 min", "60+ min"];
  const format = value => value == null ? "—" : number.format(value);
  const money = value => value == null ? "—" : inr.format(value);
  const percent = value => value == null ? "—" : format(value) + "%";
  const minutes = value => value == null ? "—" : format(value) + " min";
  const formatMonth = value => month.format(new Date(value + "-01T00:00:00Z"));
  const formatDate = value => date.format(new Date(value + "T00:00:00Z"));
  const set = (id, value) => { byId(id).textContent = value; };

  function el(tag, className, value) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (value != null) element.textContent = value;
    return element;
  }

  if (!report) {
    byId("missing").hidden = false;
    document.querySelectorAll(".report-page").forEach(panel => { panel.hidden = true; });
    set("source-label", "Data unavailable");
    return;
  }

  const period = byId("period");
  for (const year of report.years) period.append(new Option(year, year));
  period.disabled = false;
  set("source-label", report.source);
  let trendMetric = "orders";
  let trendPoints = [];
  let activePage = "overview";
  const current = () => report.periods[period.value];

  function metrics(id, items) {
    byId(id).replaceChildren(...items.map(([name, value, note, icon]) => {
      const card = el("article", "metric");
      const label = el("p", "metric-label");
      const badge = el("span", "metric-icon", icon);
      badge.setAttribute("aria-hidden", "true");
      label.append(badge, name);
      card.append(label, el("strong", "metric-value", value), el("p", "metric-note", note));
      return card;
    }));
  }

  function table(id, headers, rows, empty = "No records in the selected period.") {
    if (!rows.length) {
      byId(id).replaceChildren(el("p", "empty", empty));
      return;
    }
    const wrap = el("div", "table-wrap");
    const view = el("table", "table");
    const head = view.createTHead().insertRow();
    const body = view.createTBody();
    for (const header of headers) {
      const cell = el("th", "", header);
      cell.scope = "col";
      head.append(cell);
    }
    for (const row of rows) {
      const line = body.insertRow();
      for (const value of row) line.append(el("td", "", value));
    }
    wrap.append(view);
    byId(id).replaceChildren(wrap);
  }

  function bars(id, rows, key, display) {
    if (!rows.length) {
      byId(id).replaceChildren(el("p", "empty", "No records in the selected period."));
      return;
    }
    const max = Math.max(1, ...rows.map(row => row[key]));
    const list = el("div", "bars");
    for (const row of rows) {
      const item = el("div", "bar-row");
      const track = el("span", "bar-track");
      track.setAttribute("aria-hidden", "true");
      const bar = el("i");
      bar.style.width = Math.max(0, row[key]) / max * 100 + "%";
      track.append(bar);
      item.append(el("span", "bar-name", row.name), track, el("span", "bar-value", display(row[key])));
      list.append(item);
    }
    byId(id).replaceChildren(list);
  }

  function legend(id, rows) {
    byId(id).replaceChildren(...rows.map(([name, value, shade]) => {
      const item = el("div");
      const label = el("dt");
      if (shade) {
        const swatch = el("i", shade);
        swatch.setAttribute("aria-hidden", "true");
        label.append(swatch);
      }
      label.append(name);
      item.append(label, el("dd", "", value));
      return item;
    }));
  }

  function renderHeatmap(id, grid) {
    const max = Math.max(1, ...grid.flat());
    const wrap = el("div", "heat-wrap");
    const heat = el("table", "heat-grid");
    heat.createCaption().append(el("span", "sr-only", "Orders by weekday and hour of placement"));
    const header = heat.createTHead().insertRow();
    header.append(el("th", "", "Day"));
    for (let hour = 0; hour < 24; hour++) {
      const th = el("th");
      th.scope = "col";
      th.append(el("span", hour % 3 ? "sr-only" : "", String(hour).padStart(2, "0")));
      header.append(th);
    }
    const body = heat.createTBody();
    grid.forEach((hours, day) => {
      const row = body.insertRow();
      const label = el("th", "", weekdays[day]);
      label.scope = "row";
      row.append(label);
      hours.forEach((count, hour) => {
        const data = row.insertCell();
        const strength = count / max;
        const rgb = [233, 244, 237].map((value, i) => Math.round(value + ([26, 119, 83][i] - value) * Math.sqrt(strength)));
        data.style.backgroundColor = "rgb(" + rgb.join(",") + ")";
        data.title = weekdays[day] + " " + String(hour).padStart(2, "0") + ":00 · " + format(count) + " orders";
        data.append(el("span", "sr-only", format(count)));
      });
    });
    const key = el("div", "heat-key");
    key.append("0", el("i"), format(max) + " orders");
    wrap.append(heat);
    byId(id).replaceChildren(wrap, key);
  }

  function peak(grid) {
    let count = 0;
    let slots = [];
    grid.forEach((hours, day) => hours.forEach((value, hour) => {
      if (value > count) {
        count = value;
        slots = [];
      }
      if (value === count && count) slots.push([day, hour]);
    }));
    if (!slots.length) return "No orders in the selected period.";
    const [day, hour] = slots[0];
    const label = weekdays[day] + " at " + String(hour).padStart(2, "0") + ":00";
    return "Peak " + label + " · " + format(count) + " orders" + (slots.length > 1 ? " · " + slots.length + " tied slots" : "");
  }

  function drawTrend(data) {
    const canvas = byId("trend-chart");
    canvas.setAttribute("aria-label", trendMetric === "sales" ? "Monthly delivered sales chart" : "Monthly order volume chart");
    set("trend-caption", trendMetric === "sales" ? "Delivered order totals by month" : "Monthly orders in the selected period");
    byId("trend-tooltip").hidden = true;
    trendPoints = window.QuickIntelCharts.line(canvas, data.trend, trendMetric,
      value => (trendMetric === "sales" ? "₹" : "") + short.format(value), formatMonth);
  }

  function overview(data) {
    metrics("overview-metrics", [
      ["Total orders", format(data.orders), format(data.customers) + " ordering customers", "▦"],
      ["Delivered sales", money(data.delivered_sales), format(data.delivered_orders) + " delivered orders", "₹"],
      ["Avg. delivery time", minutes(data.average_delivery_minutes == null ? null : Math.round(data.average_delivery_minutes * 10) / 10),
        "Median " + minutes(data.medianMinutes), "◷"],
      ["On-time rate", percent(data.onTimeRate), format(data.timed_deliveries) + " deliveries with both timestamps", "✓"]
    ]);
    byId("donut").style.setProperty("--rate", (data.onTimeRate ?? 0) + "%");
    set("donut-value", percent(data.onTimeRate));
    const late = data.timed_deliveries - data.on_time_orders;
    legend("delivery-legend", [["On time", format(data.on_time_orders), "on-time"], ["Late", format(late), "late"]]);
    set("delivery-note", data.timed_deliveries ? percent(100 * late / data.timed_deliveries) + " arrived after the promise." : "No deliveries have both timestamps.");
    set("peak-note", peak(data.heatmap));
    renderHeatmap("overview-heatmap", data.heatmap);
    bars("overview-categories", data.categories.slice(0, 6), "sales", money);
    table("trend-table", ["Month", "Orders", "Delivered sales", "On-time rate"],
      data.trend.map(row => [formatMonth(row.month), format(row.orders), money(row.sales), percent(row.onTime)]));
    drawTrend(data);
  }

  function demand(data) {
    metrics("demand-metrics", [
      ["Total orders", format(data.orders), "All recorded order statuses", "▦"],
      ["Ordering customers", format(data.customers), "Unique customer IDs", "◎"],
      ["Repeat customer rate", percent(data.repeatRate), format(data.repeatCustomers) + " customers with 2+ orders", "↻"],
      ["Category groups", format(data.categories.length), "Distinct order category groups", "▥"]
    ]);
    set("demand-peak", peak(data.heatmap));
    renderHeatmap("demand-heatmap", data.heatmap);
    bars("areas", data.areas, "orders", format);
    bars("category-demand", [...data.categories].sort((a, b) => b.orders - a.orders), "orders", format);
  }

  function delivery(data) {
    const late = data.timed_deliveries - data.on_time_orders;
    metrics("delivery-metrics", [
      ["Delivered orders", format(data.delivered_orders), "Delivered status recorded", "✓"],
      ["On-time rate", percent(data.onTimeRate), format(late) + " of " + format(data.timed_deliveries) + " timed deliveries were late", "◷"],
      ["Median duration", minutes(data.medianMinutes), "50th percentile", "↔"],
      ["90th percentile", minutes(data.p90Minutes), "90% arrived within this duration", "↗"]
    ]);
    bars("durations", durationLabels.map((name, index) => ({name, count: data.durationBins[index]})), "count", format);
    const {r, p, n} = data.correlation;
    set("correlation", r == null ? "Insufficient variation for a Pearson correlation." :
      "Pearson r = " + r.toFixed(3) + " · " + format(n) + " deliveries · " + (p < .001 ? "p < .001" : "p = " + p.toFixed(3)));
    table("slow-stores", ["Store ID", "Mean duration", "Timed deliveries"],
      data.slowStores.map(row => [row.name, minutes(row.minutes), format(row.sample)]),
      "No stores meet the 10-delivery threshold in this period.");
    window.QuickIntelCharts.scatter(byId("distance-chart"), data.distanceDensity);
  }

  function sales(data) {
    metrics("sales-metrics", [
      ["Delivered sales", money(data.delivered_sales), exactInr.format(data.delivered_sales) + " recorded", "₹"],
      ["Avg. delivered order", money(data.delivered_orders ? data.delivered_sales / data.delivered_orders : null), "Sales per delivered order", "÷"],
      ["Delivered orders", format(data.delivered_orders), "Orders included in sales", "✓"],
      ["Active store IDs", format(data.activeStores), "At least one recorded order", "▥"]
    ]);
    bars("category-sales", data.categories, "sales", money);
    table("store-sales", ["Store ID", "Orders", "Delivered sales"], data.storeSales.map(row => [row.name, format(row.orders), money(row.sales)]));
    table("monthly-sales", ["Month", "Delivered sales", "Recorded orders"],
      data.trend.map(row => [formatMonth(row.month), money(row.sales), format(row.orders)]));
  }

  function operations(data) {
    metrics("operations-metrics", [
      ["Repeat customer rate", percent(data.repeatRate), format(data.repeatCustomers) + " customers with 2+ orders", "↻"],
      ["Average rating", data.averageRating == null ? "—" : format(data.averageRating) + " / 5", format(data.ratings) + " submitted ratings", "☆"],
      ["Cancellation rate", percent(data.cancellationRate), format(data.cancelled_orders) + " recorded cancellations", "×"],
      ["Ordering customers", format(data.customers), "Unique customer IDs", "◎"]
    ]);
    table("marketing", ["Channel", "Spend", "Revenue", "ROAS", "CTR"], report.marketing.map(row =>
      [row.name, money(row.spend), money(row.revenue), row.roas == null ? "—" : format(row.roas) + "×", percent(row.ctr)]));
    legend("inventory", [["Product-day records", format(report.inventory.rows)], ["Units received", format(report.inventory.received)],
      ["Damaged units", format(report.inventory.damaged)]]);
    table("quality", ["Source file", "Rows", "Retained", "Notes"], Object.entries(report.quality.sources).map(([name, check]) =>
      [name, format(check.rows), format(check.retained), check.decision || (check.duplicates_removed ? format(check.duplicates_removed) + " duplicate rows removed" : "Validated")]));
    const mismatch = report.quality.checks.on_time_status_disagrees;
    if (mismatch) set("status-check", format(mismatch) + " recorded delivery status labels disagree with actual versus promised arrival times. The on-time KPI uses timestamps.");
  }

  const renderers = {overview, demand, delivery, sales, operations};
  function render() {
    const data = current();
    const start = period.value === "all" ? report.start : [report.start, period.value + "-01-01"].sort().at(-1);
    const end = period.value === "all" ? report.end : [report.end, period.value + "-12-31"].sort()[0];
    set("date-range", formatDate(start) + " – " + formatDate(end));
    const firstPartial = !start.endsWith("-01");
    const nextDay = new Date(end + "T00:00:00Z");
    nextDay.setUTCDate(nextDay.getUTCDate() + 1);
    const lastPartial = nextDay.getUTCDate() !== 1;
    const note = byId("partial-months");
    note.hidden = !firstPartial && !lastPartial;
    note.textContent = firstPartial && lastPartial ? "The first and last months cover partial periods." :
      firstPartial ? "The first month covers a partial period." : "The last month covers a partial period.";
    renderers[activePage](data);
  }

  function route(focus = false) {
    const requested = location.hash.slice(1);
    if (requested === "main") return;
    activePage = Object.hasOwn(pages, requested) ? requested : "overview";
    const [label, heading, description] = pages[activePage];
    document.querySelectorAll(".report-page").forEach(panel => { panel.hidden = panel.id !== activePage; });
    document.querySelectorAll(".sidebar nav a").forEach(link => {
      if (link.hash === "#" + activePage) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    set("breadcrumb", label);
    set("page-title", heading);
    set("page-description", description);
    document.title = "QuickIntel · " + label;
    render();
    if (focus) byId("main").focus();
  }

  document.querySelectorAll("[data-trend]").forEach(button => button.addEventListener("click", () => {
    trendMetric = button.dataset.trend;
    document.querySelectorAll("[data-trend]").forEach(item => item.setAttribute("aria-pressed", String(item === button)));
    drawTrend(current());
  }));
  const canvas = byId("trend-chart");
  const tip = byId("trend-tooltip");
  canvas.addEventListener("pointermove", event => {
    if (!trendPoints.length) return;
    const x = event.clientX - canvas.getBoundingClientRect().left;
    const point = trendPoints.reduce((best, item) => Math.abs(item.x - x) < Math.abs(best.x - x) ? item : best);
    tip.textContent = formatMonth(point.row.month) + " · " + (trendMetric === "sales" ? money(point.row.sales) : format(point.row.orders) + " orders");
    tip.hidden = false;
    tip.style.left = Math.max(0, Math.min(canvas.clientWidth - tip.offsetWidth, point.x + 9)) + "px";
    tip.style.top = Math.max(0, point.y - 33) + "px";
  });
  canvas.addEventListener("pointerleave", () => { tip.hidden = true; });
  period.addEventListener("change", render);
  window.addEventListener("hashchange", () => route(true));
  new ResizeObserver(() => { if (activePage === "overview") drawTrend(current()); }).observe(canvas);
  const scatter = byId("distance-chart");
  new ResizeObserver(() => { if (activePage === "delivery") window.QuickIntelCharts.scatter(scatter, current().distanceDensity); }).observe(scatter);
  if (location.hash === "#main") history.replaceState(null, "", "#overview");
  route();
})();
