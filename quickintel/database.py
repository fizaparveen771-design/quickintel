"""Load validated data transactionally and cross-check PostgreSQL results."""

import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import dotenv_values
from sqlalchemy import MetaData, Table, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from .analysis import kpis
from .migrations import apply_migrations
from .prepare import KEYS, require


ROOT = Path(__file__).resolve().parents[1]
FACT_COLUMNS = ["order_id", "customer_id", "store_id", "order_date", "area", "order_total",
                "delivered", "cancelled", "duration_minutes", "on_time", "distance_km",
                "item_subtotal", "category"]


def engine_from_env():
    raw = os.getenv("DATABASE_URL") or dotenv_values(ROOT / ".env").get("DATABASE_URL")
    if not raw:
        raise ValueError("Set DATABASE_URL in the environment or in .env.")
    try:
        url = make_url(raw)
    except (ValueError, SQLAlchemyError):
        raise ValueError("DATABASE_URL is not a valid PostgreSQL connection URL.") from None
    require(url.drivername in {"postgres", "postgresql", "postgresql+psycopg"},
            "DATABASE_URL must use PostgreSQL.")
    url = url.set(drivername="postgresql+psycopg")
    if "sslmode" not in url.query:
        url = url.update_query_dict({"sslmode": "require"})
    return create_engine(url, hide_parameters=True, connect_args={"connect_timeout": 15})


def load_table(connection, name, frame):
    table = Table(name, MetaData(), schema="quickintel", autoload_with=connection)
    columns = [column.name for column in table.columns]
    require(set(columns) == set(frame.columns), f"Database columns differ from the cleaned {name} schema")
    stage = f"qi_stage_{name}"
    fields = ", ".join(columns)
    keys = ", ".join(KEYS[name])

    connection.exec_driver_sql(f"CREATE TEMP TABLE {stage} (LIKE quickintel.{name}) ON COMMIT DROP")
    with connection.connection.driver_connection.cursor() as cursor:
        with cursor.copy(f"COPY {stage} ({fields}) FROM STDIN") as copy:
            clean = frame[columns].astype(object).where(frame[columns].notna(), None)
            for row in clean.itertuples(index=False, name=None):
                copy.write_row(row)
    updates = ", ".join(f"{column} = excluded.{column}" for column in columns if column not in KEYS[name])
    action = f"DO UPDATE SET {updates}" if updates else "DO NOTHING"
    connection.exec_driver_sql(
        f"INSERT INTO quickintel.{name} ({fields}) SELECT {fields} FROM {stage} WHERE true "
        f"ON CONFLICT ({keys}) {action}"
    )
    count = connection.exec_driver_sql(f"SELECT count(*) FROM quickintel.{name}").scalar_one()
    require(count == len(frame),
            f"The existing quickintel.{name} table contains rows outside this snapshot. The load was rolled back.")


def load_and_analyze(tables, local_facts):
    engine = engine_from_env()
    try:
        with engine.begin() as connection:
            apply_migrations(connection)
            for name in KEYS:
                load_table(connection, name, tables[name])
            facts = pd.read_sql_query("SELECT * FROM quickintel.order_facts ORDER BY order_id", connection)
            result = connection.execute(text((ROOT / "sql/analysis.sql").read_text(encoding="utf-8"))).mappings().one()
            local = local_facts.sort_values("order_id")[FACT_COLUMNS].reset_index(drop=True)
            normalized = facts[FACT_COLUMNS].copy()
            # PostgreSQL represents nullable booleans and strings differently across driver versions.
            for column in ("on_time", "cancelled", "delivered"):
                local[column] = local[column].astype("boolean")
                normalized[column] = normalized[column].astype("boolean")
            for column in ("area", "category"):
                local[column] = local[column].astype("string")
                normalized[column] = normalized[column].astype("string")
            for column in ("duration_minutes", "distance_km", "item_subtotal", "order_total"):
                local[column] = local[column].astype(float)
                normalized[column] = pd.to_numeric(normalized[column], errors="raise").astype(float)
            try:
                pd.testing.assert_frame_equal(local, normalized, check_dtype=False, rtol=0, atol=1e-8)
            except AssertionError:
                raise ValueError("PostgreSQL order facts differ from the cleaned CSV facts. The load was rolled back.") from None

            for key, expected in kpis(local).items():
                actual = result[key]
                same = actual is None if expected is None else actual is not None and abs(float(actual) - expected) <= 1e-6
                require(same, f"PostgreSQL KPI {key} differs from the CSV calculation. The load was rolled back.")
            return normalized
    except (SQLAlchemyError, psycopg.Error) as error:
        raise safe_database_error(error) from None
    finally:
        engine.dispose()


def migrate_database():
    engine = engine_from_env()
    try:
        with engine.begin() as connection:
            return apply_migrations(connection)
    except (SQLAlchemyError, psycopg.Error) as error:
        raise safe_database_error(error) from None
    finally:
        engine.dispose()


def safe_database_error(error):
    original = getattr(error, "orig", error)
    code = getattr(original, "sqlstate", None)
    detail = f", SQLSTATE {code}" if code else ""
    return ValueError(f"PostgreSQL operation failed ({type(original).__name__}{detail}). "
                      "Check the connection, TLS settings, and schema permissions.")
