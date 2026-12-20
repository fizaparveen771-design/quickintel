"use strict";

window.QuickIntelCharts = (() => {
  const color = "#187954";
  const grid = "#e3ebe5";
  const muted = "#566760";

  function surface(canvas) {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return null;
    const scale = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    const ctx = canvas.getContext("2d");
    ctx.scale(scale, scale);
    ctx.font = "11px system-ui, sans-serif";
    ctx.fillStyle = muted;
    ctx.strokeStyle = grid;
    return {width, height, ctx};
  }

  function ceiling(maximum) {
    if (maximum < 4) return 4;
    const step = 10 ** Math.floor(Math.log10(maximum / 4));
    return Math.ceil(maximum / (step * 4)) * step * 4;
  }

  function axes(ctx, plot, maximum, format) {
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (let tick = 0; tick <= 4; tick++) {
      const y = plot.bottom - (plot.bottom - plot.top) * tick / 4;
      ctx.beginPath();
      ctx.moveTo(plot.left, y);
      ctx.lineTo(plot.right, y);
      ctx.stroke();
      ctx.fillText(format(maximum * tick / 4), plot.left - 8, y);
    }
  }

  function line(canvas, rows, metric, formatTick, formatMonth) {
    const view = surface(canvas);
    if (!view || !rows.length) return [];
    const {width, height, ctx} = view;
    const plot = {left: metric === "sales" ? 57 : 42, right: width - 12, top: 13, bottom: height - 31};
    const max = ceiling(Math.max(...rows.map(row => row[metric])));
    axes(ctx, plot, max, formatTick);
    const points = rows.map((row, index) => ({
      x: rows.length === 1 ? (plot.left + plot.right) / 2 : plot.left + index * (plot.right - plot.left) / (rows.length - 1),
      y: plot.bottom - row[metric] / max * (plot.bottom - plot.top),
      row
    }));
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    const step = Math.max(1, Math.ceil(rows.length / Math.max(2, Math.floor((plot.right - plot.left) / 66))));
    points.forEach(({x, row}, index) => {
      if (index % step === 0) ctx.fillText(formatMonth(row.month), Math.min(width - 27, x), plot.bottom + 11);
    });
    const paint = ctx.createLinearGradient(0, plot.top, 0, plot.bottom);
    paint.addColorStop(0, "#43a47755");
    paint.addColorStop(1, "#43a47704");
    const trace = () => points.forEach(({x, y}, i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
    ctx.beginPath();
    trace();
    ctx.lineTo(points.at(-1).x, plot.bottom);
    ctx.lineTo(points[0].x, plot.bottom);
    ctx.closePath();
    ctx.fillStyle = paint;
    ctx.fill();
    ctx.beginPath();
    trace();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.4;
    ctx.lineJoin = "round";
    ctx.stroke();
    ctx.fillStyle = color;
    points.forEach(({x, y}) => {
      ctx.beginPath();
      ctx.arc(x, y, 2.75, 0, Math.PI * 2);
      ctx.fill();
    });
    return points;
  }

  function scatter(canvas, rows) {
    const view = surface(canvas);
    if (!view) return;
    const {width, height, ctx} = view;
    const plot = {left: 43, right: width - 13, top: 24, bottom: height - 43};
    const maxX = ceiling(Math.max(4, ...rows.map(row => row.x)));
    const maxY = ceiling(Math.max(4, ...rows.map(row => row.y)));
    axes(ctx, plot, maxY, value => String(value));
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (let tick = 0; tick <= 4; tick++) {
      const x = plot.left + tick * (plot.right - plot.left) / 4;
      ctx.fillText(String(maxX * tick / 4), x, plot.bottom + 7);
    }
    ctx.fillText("Distance (km)", (plot.left + plot.right) / 2, plot.bottom + 25);
    ctx.textAlign = "left";
    ctx.fillText("Duration (min)", 4, 3);
    for (const point of rows) {
      const x = plot.left + point.x / maxX * (plot.right - plot.left);
      const y = plot.bottom - point.y / maxY * (plot.bottom - plot.top);
      ctx.beginPath();
      ctx.arc(x, y, Math.min(13, 1.5 + Math.sqrt(point.count) * .65), 0, 2 * Math.PI);
      ctx.fillStyle = "#23825982";
      ctx.fill();
    }
  }

  return {line, scatter};
})();
