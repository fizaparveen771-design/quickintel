"""Normalize source CSVs and validate the relationships used in the report."""

import calendar
from pathlib import Path

import numpy as np
import pandas as pd


DELIVERED = {"on time", "slightly delayed", "significantly delayed", "delivered"}
CANCELLED = {"cancelled", "canceled"}
STATUSES = DELIVERED | CANCELLED | {"pending", "processing", "in transit", "placed", "failed", "returned"}

# A question mark marks a nullable source column.
SOURCES = {
    "customers": ("customers", "customer_id:i area:s? customer_segment:s? registration_date:d?"),
    "products": ("products", "product_id:i product_name:s category:s brand:s? price:n? mrp:n? "
                 "margin_percentage:n? shelf_life_days:i? min_stock_level:i? max_stock_level:i?"),
    "orders": ("orders", "order_id:i customer_id:i store_id:i order_date:t promised_delivery_time:t? "
               "actual_delivery_time:t? delivery_status:s order_total:n payment_method:s? delivery_partner_id:i?"),
    "order_items": ("order_items", "order_id:i product_id:i quantity:i unit_price:n"),
    "deliveries": ("delivery_performance", "order_id:i delivery_partner_id:i? promised_time:t? actual_time:t? "
                   "delivery_status:s delivery_time_minutes:n? distance_km:n? reasons_if_delayed:s?"),
    "feedback": ("customer_feedback", "feedback_id:i order_id:i customer_id:i rating:i? "
                 "feedback_category:s? sentiment:s? feedback_date:d?"),
    "inventory": ("inventory", "product_id:i date:e stock_received:i damaged_stock:i"),
    "marketing": ("marketing_performance", "campaign_id:i campaign_name:s date:d target_audience:s? channel:s? "
                  "impressions:i? clicks:i? conversions:i? spend:n? revenue_generated:n?"),
}
KEYS = {
    "customers": ["customer_id"], "stores": ["store_id"], "products": ["product_id"],
    "orders": ["order_id"], "order_items": ["order_id", "product_id"], "deliveries": ["order_id"],
    "feedback": ["feedback_id"], "inventory": ["product_id", "date"], "marketing": ["campaign_id"],
}


def require(condition, message):
    if not bool(condition):
        raise ValueError(message)


def read_source(path: Path, fields: str):
    spec = dict(field.split(":") for field in fields.split())
    source = pd.read_csv(path, dtype="string", keep_default_na=False, usecols=list(spec))
    source = source[list(spec)].apply(lambda column: column.str.strip().replace("", pd.NA))
    for name, field in spec.items():
        values = source[name]
        kind = field[0]
        if not field.endswith("?"):
            require(values.notna().all(), f"{path.name}.{name} has missing values")
        if kind in ("i", "n"):
            numeric = pd.to_numeric(values, errors="raise")
            require(np.isfinite(numeric.dropna().astype(float)).all(), f"{path.name}.{name} must be finite")
            if kind == "i":
                require((numeric.dropna() % 1 == 0).all(), f"{path.name}.{name} must be an integer")
                source[name] = numeric.astype("Int64")
            else:
                source[name] = numeric.astype(float)
        elif kind in ("d", "e", "t"):
            formats = {"d": "%Y-%m-%d", "e": "%d-%m-%Y", "t": "%Y-%m-%d %H:%M:%S"}
            parsed = pd.to_datetime(values, format=formats[kind], errors="raise")
            source[name] = parsed if kind == "t" else parsed.dt.date
    return source


def prepare(directory: Path):
    tables = {}
    quality = {"sources": {}, "checks": {}}
    for name, (suffix, spec) in SOURCES.items():
        filename = f"blinkit_{suffix}.csv"
        if name in {"inventory", "marketing", "feedback", "deliveries"} and not (directory / filename).exists():
            continue
        frame = read_source(directory / filename, spec)
        duplicate_count = int(frame.duplicated().sum())
        frame = frame.drop_duplicates().reset_index(drop=True)
        require(not frame.duplicated(KEYS[name]).any(), f"{filename} has conflicting primary keys")
        for column in frame.columns:
            if (column.endswith("_id") or column not in {"delivery_time_minutes"}) and pd.api.types.is_numeric_dtype(frame[column]):
                require((frame[column].dropna() >= 0).all(), f"{filename}.{column} contains negative values")
        tables[name] = frame
        quality["sources"][filename] = {"rows": len(frame) + duplicate_count, "retained": len(frame),
                                        "duplicates_removed": duplicate_count}

    orders = tables["orders"]
    require(len(orders) > 0, "Orders is empty")
    require(orders.delivery_status.str.lower().isin(STATUSES).all(), "Unknown order status")
    for name in ("promised_delivery_time", "actual_delivery_time"):
        require((orders[name].isna() | orders[name].ge(orders.order_date)).all(), f"{name} is earlier than order_date")
    require(tables["order_items"].quantity.gt(0).all(), "Order item quantities must be positive")
    products = tables["products"]
    require(products.margin_percentage.dropna().between(0, 100).all(), "Product margin outside 0-100 percent")
    require((products.max_stock_level >= products.min_stock_level).dropna().all(), "Product stock limits are reversed")

    tables["stores"] = orders[["store_id"]].drop_duplicates().reset_index(drop=True)
    links = [
        ("orders", "customers", "customer_id"), ("order_items", "orders", "order_id"),
        ("order_items", "products", "product_id"), ("deliveries", "orders", "order_id"),
        ("feedback", "orders", "order_id"), ("feedback", "customers", "customer_id"),
        ("inventory", "products", "product_id"),
    ]
    for child, parent, key in links:
        if child in tables:
            require(tables[child][key].isin(tables[parent][key]).all(), f"{child}.{key} has orphaned references")

    checks = quality["checks"]
    indexed = orders.set_index("order_id")
    if "deliveries" in tables:
        deliveries = tables["deliveries"].set_index("order_id")
        fields = {"delivery_partner_id": "delivery_partner_id", "promised_time": "promised_delivery_time",
                  "actual_time": "actual_delivery_time", "delivery_status": "delivery_status"}
        for field, order_field in fields.items():
            left, right = deliveries[field], indexed[order_field].reindex(deliveries.index)
            require((left.eq(right).fillna(False) | (left.isna() & right.isna())).all(),
                    f"Delivery records disagree with orders for {field}")
        variance = (deliveries.actual_time - deliveries.promised_time).dt.total_seconds() / 60
        known = variance.notna() & deliveries.delivery_time_minutes.notna()
        checks["delivery_variance_matches"] = int(np.isclose(
            variance[known], deliveries.loc[known, "delivery_time_minutes"]).sum())
        checks["delivery_variance_compared"] = int(known.sum())
        tables["deliveries"] = deliveries[["distance_km", "reasons_if_delayed"]].reset_index()
    if "feedback" in tables:
        feedback = tables["feedback"]
        require(feedback.rating.dropna().between(1, 5).all(), "Feedback ratings must be between one and five")
        require(feedback.customer_id.eq(feedback.order_id.map(indexed.customer_id)).all(),
                "Feedback customer disagrees with orders")
        tables["feedback"] = feedback.drop(columns="customer_id")
    if "marketing" in tables:
        marketing = tables["marketing"]
        for lower, upper in (("clicks", "impressions"), ("conversions", "clicks")):
            require(marketing[lower].le(marketing[upper]).dropna().all(), f"Marketing {lower} exceeds {upper}")

    alternate = directory / "blinkit_inventoryNew.csv"
    if alternate.is_file():
        monthly = read_source(alternate, "product_id:i date:s stock_received:i damaged_stock:i")
        months = {"%s-%s" % (name, year) for name in calendar.month_abbr[1:]
                  for year in monthly.date.str[-2:].unique() if year.isdigit()}
        require(monthly.date.isin(months).all(), "Alternate inventory contains invalid months")
        require(monthly.product_id.isin(products.product_id).all(), "Alternate inventory has orphaned products")
        quality["sources"][alternate.name] = {
            "rows": len(monthly), "retained": 0,
            "duplicate_product_month_rows": int(monthly.duplicated(["product_id", "date"]).sum()),
            "decision": "Excluded because product-month rows repeat and their aggregation rules are unknown.",
        }

    for optional in ("deliveries", "feedback", "inventory", "marketing"):
        if optional not in tables:
            _, spec = SOURCES[optional]
            columns = [item.split(":")[0] for item in spec.split()]
            if optional == "deliveries":
                columns = ["order_id", "distance_km", "reasons_if_delayed"]
            if optional == "feedback":
                columns.remove("customer_id")
            tables[optional] = pd.DataFrame(columns=columns)
    return tables, quality


def local_facts(tables):
    """Build the same order grain as the PostgreSQL view for preflight and reconciliation."""
    items = tables["order_items"].merge(tables["products"][["product_id", "category"]],
                                        on="product_id", validate="many_to_one")
    items["item_subtotal"] = items.quantity * items.unit_price
    grouped = items.groupby("order_id").agg(category=("category", "min"),
                                            category_count=("category", "nunique"),
                                            item_subtotal=("item_subtotal", "sum"))
    grouped.loc[grouped.category_count.gt(1), "category"] = "Multiple categories"
    facts = (tables["orders"].merge(tables["customers"][["customer_id", "area"]],
                                    on="customer_id", validate="many_to_one")
             .merge(tables["deliveries"][["order_id", "distance_km"]], on="order_id", how="left", validate="one_to_one")
             .join(grouped[["category", "item_subtotal"]], on="order_id", validate="one_to_one"))
    facts["area"] = facts.area.fillna("Unknown")
    facts["category"] = facts.category.fillna("Uncategorized")
    statuses = facts.delivery_status.str.lower()
    facts["delivered"] = statuses.isin(DELIVERED)
    facts["cancelled"] = statuses.isin(CANCELLED)
    facts["duration_minutes"] = ((facts.actual_delivery_time - facts.order_date).dt.total_seconds() / 60
                                 ).where(facts.delivered)
    eligible = facts.delivered & facts.actual_delivery_time.notna() & facts.promised_delivery_time.notna()
    facts["on_time"] = facts.actual_delivery_time.le(facts.promised_delivery_time).astype("boolean").where(eligible)
    require(len(facts) == len(tables["orders"]), "Fact rows must match source order count")
    return facts
