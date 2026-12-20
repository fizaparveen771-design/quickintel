"""Build report metrics at order grain and export only aggregate data."""

import numpy as np
import pandas as pd
from scipy import stats

from .prepare import require


def rounded(value, digits=2):
    return round(float(value), digits) if pd.notna(value) else None


def ratio(numerator, denominator, factor=1):
    return rounded(factor * numerator / denominator) if denominator else None


def kpis(facts):
    delivered = facts.loc[facts.delivered]
    return {
        "orders": len(facts),
        "delivered_orders": len(delivered),
        "cancelled_orders": int(facts.cancelled.sum()),
        "delivered_sales": rounded(delivered.order_total.sum()),
        "timed_deliveries": int(delivered.on_time.count()),
        "on_time_orders": int(delivered.on_time.sum()),
        "average_delivery_minutes": rounded(delivered.duration_minutes.mean(), 6),
    }


def report_slice(facts, feedback, start, end):
    totals = kpis(facts)
    delivered = facts.loc[facts.delivered].copy()
    delivered["month"] = delivered.order_date.dt.strftime("%Y-%m")
    months = pd.period_range(start, end, freq="M").astype(str).tolist()
    order_months = facts.order_date.dt.strftime("%Y-%m").value_counts()
    monthly_sales = delivered.groupby("month").order_total.sum()
    monthly_ot = delivered.groupby("month").on_time.agg(["sum", "count"])
    trend = [{"month": month, "orders": int(order_months.get(month, 0)),
              "sales": rounded(monthly_sales.get(month, 0)),
              "onTime": ratio(monthly_ot.at[month, "sum"], monthly_ot.at[month, "count"], 100)
              if month in monthly_ot.index else None} for month in months]

    days = facts.order_date.dt.dayofweek
    hours = facts.order_date.dt.hour
    counts = pd.crosstab(days, hours).reindex(index=range(7), columns=range(24), fill_value=0)
    categories = facts.groupby("category").size().rename("orders").to_frame()
    categories["sales"] = delivered.groupby("category").order_total.sum().reindex(categories.index, fill_value=0)
    categories = categories.sort_values(["sales", "orders"], ascending=False)
    area_counts = facts.groupby("area", sort=True).size().sort_values(ascending=False, kind="stable")
    stores = facts.groupby("store_id").size().rename("orders").to_frame()
    stores["sales"] = delivered.groupby("store_id").order_total.sum().reindex(stores.index, fill_value=0)
    stores["timed"] = delivered.groupby("store_id").duration_minutes.count().reindex(stores.index, fill_value=0)
    stores["mean"] = delivered.groupby("store_id").duration_minutes.mean()
    sales_stores = stores[stores.sales.gt(0)].sort_values("sales", ascending=False, kind="stable").head(8)
    slow_stores = stores[stores.timed.ge(10)].sort_values("mean", ascending=False, kind="stable").head(8)

    durations = delivered.duration_minutes.dropna().astype(float)
    bins = [0, 10, 20, 30, 40, 50, 60, np.inf]
    histogram = np.histogram(durations, bins=bins)[0].tolist()
    pairs = delivered[["distance_km", "duration_minutes"]].dropna().astype(float)
    correlation = {"n": len(pairs), "r": None, "p": None}
    if len(pairs) >= 3 and pairs.nunique().min() > 1:
        pearson = stats.pearsonr(pairs.distance_km, pairs.duration_minutes)
        correlation.update(r=rounded(pearson.statistic, 4), p=rounded(pearson.pvalue, 8))
    distance_width = max(0.5, float(pairs.distance_km.max()) / 20) if len(pairs) else 0.5
    duration_width = max(5, float(pairs.duration_minutes.max()) / 20) if len(pairs) else 5
    density = pairs.assign(x=np.floor(pairs.distance_km / distance_width) * distance_width + distance_width / 2,
                           y=np.floor(pairs.duration_minutes / duration_width) * duration_width + duration_width / 2)
    density = density.groupby(["x", "y"]).size()
    customer_orders = facts.groupby("customer_id").size()
    ratings = feedback.loc[feedback.order_id.isin(facts.order_id), "rating"].dropna()
    return {
        **totals, "onTimeRate": ratio(totals["on_time_orders"], totals["timed_deliveries"], 100),
        "cancellationRate": ratio(totals["cancelled_orders"], totals["orders"], 100),
        "medianMinutes": rounded(durations.median()), "p90Minutes": rounded(durations.quantile(.9)),
        "customers": len(customer_orders), "repeatCustomers": int(customer_orders.gt(1).sum()),
        "repeatRate": ratio(customer_orders.gt(1).sum(), len(customer_orders), 100),
        "averageRating": rounded(ratings.mean()) if len(ratings) else None, "ratings": len(ratings),
        "activeStores": len(stores), "trend": trend, "heatmap": counts.to_numpy(dtype=int).tolist(),
        "categories": [{"name": str(name), "orders": int(row.orders), "sales": rounded(row.sales)}
                       for name, row in categories.iterrows()],
        "areas": [{"name": str(name), "orders": int(value)} for name, value in area_counts.head(8).items()],
        "storeSales": [{"name": str(name), "orders": int(row.orders), "sales": rounded(row.sales)}
                       for name, row in sales_stores.iterrows()],
        "slowStores": [{"name": str(name), "minutes": rounded(row["mean"]), "sample": int(row.timed)}
                       for name, row in slow_stores.iterrows()],
        "durationBins": histogram, "correlation": correlation,
        "distanceDensity": [{"x": rounded(x, 4), "y": rounded(y, 4), "count": int(n)}
                            for (x, y), n in density.items()],
    }


def campaign_summary(marketing):
    if marketing.empty:
        return []
    marketing = marketing.copy()
    marketing["channel"] = marketing.channel.fillna("Unknown")
    channels = marketing.groupby("channel")[["impressions", "clicks", "conversions", "spend",
                                             "revenue_generated"]].sum(min_count=1)
    return [{"name": str(channel), "spend": rounded(row.spend), "revenue": rounded(row.revenue_generated),
             "roas": ratio(row.revenue_generated, row.spend) if pd.notna(row.spend) else None,
             "ctr": ratio(row.clicks, row.impressions, 100) if pd.notna(row.impressions) else None}
            for channel, row in channels.sort_values("spend", ascending=False).iterrows()]


def build_report(facts, tables, quality, source):
    start, end = facts.order_date.min().date(), facts.order_date.max().date()
    feedback = tables["feedback"]
    periods = {"all": report_slice(facts, feedback, start, end)}
    years = []
    for year, subset in facts.groupby(facts.order_date.dt.year):
        key = str(year)
        years.append(key)
        periods[key] = report_slice(subset, feedback, max(start, pd.Timestamp(year=int(year), month=1, day=1).date()),
                                    min(end, pd.Timestamp(year=int(year), month=12, day=31).date()))
    totals = periods["all"]
    require(sum(item["orders"] for item in totals["trend"]) == totals["orders"], "Monthly order totals do not reconcile")
    require(sum(map(sum, totals["heatmap"])) == totals["orders"], "Weekday/hour counts do not reconcile")
    require(sum(row["orders"] for row in totals["categories"]) == totals["orders"], "Category order counts do not reconcile")
    require(np.isclose(sum(row["sales"] for row in totals["categories"]), totals["delivered_sales"], rtol=0, atol=.01),
            "Category sales do not reconcile")
    labelled = tables["orders"].set_index("order_id").delivery_status.str.lower()
    status = facts.order_id.map(labelled)
    timed = facts.on_time.notna() & status.isin({"on time", "slightly delayed", "significantly delayed"})
    quality["checks"]["on_time_status_compared"] = int(timed.sum())
    quality["checks"]["on_time_status_disagrees"] = int(
        facts.loc[timed, "on_time"].ne(status[timed].eq("on time")).sum()
    )
    comparable = facts.item_subtotal.notna()
    quality["checks"]["orders_with_item_subtotals"] = int(comparable.sum())
    quality["checks"]["subtotal_differs_from_order_total"] = int((~np.isclose(
        facts.loc[comparable, "order_total"].astype(float), facts.loc[comparable, "item_subtotal"].astype(float),
        atol=.010001, rtol=0)).sum())
    inventory = tables["inventory"]
    inventory_summary = {"rows": len(inventory),
                         "received": int(inventory.stock_received.sum()),
                         "damaged": int(inventory.damaged_stock.sum())}
    return {"source": source, "start": start.isoformat(), "end": end.isoformat(), "years": years,
            "periods": periods, "marketing": campaign_summary(tables["marketing"]),
            "inventory": inventory_summary, "quality": quality}
