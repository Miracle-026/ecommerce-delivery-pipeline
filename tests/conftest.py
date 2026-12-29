"""Shared fixtures: invented Olist files and a throwaway database."""

import uuid

import psycopg
import pytest
from psycopg import sql

from delay_ews.config import get_settings
from delay_ews.db import connect
from delay_ews.ingest.load import read_files
from delay_ews.schema import create_tables

ORDERS = """\
order_id,customer_id,order_status,order_purchase_timestamp,order_approved_at,\
order_delivered_carrier_date,order_delivered_customer_date,order_estimated_delivery_date
on_time,c1,delivered,2018-05-20 10:00:00,2018-05-20 11:00:00,2018-05-22 09:00:00,\
2018-06-02 15:00:00,2018-06-10 00:00:00
late,c2,delivered,2018-05-25 10:00:00,2018-05-25 11:00:00,2018-05-28 09:00:00,\
2018-06-05 15:00:00,2018-06-02 00:00:00
canceled,c3,canceled,2018-05-30 10:00:00,2018-05-30 11:00:00,,,2018-06-03 00:00:00
stuck,c4,processing,2018-05-31 23:59:59,2018-06-01 08:00:00,,,2018-06-04 00:00:00
new,c5,delivered,2018-06-01 00:00:00,2018-06-01 00:10:00,2018-06-02 09:00:00,\
2018-06-04 12:00:00,2018-06-20 00:00:00
"""

ITEMS = """\
order_id,order_item_id,product_id,seller_id,shipping_limit_date,price,freight_value
on_time,1,p1,s1,2018-05-24 10:00:00,58.90,13.29
on_time,2,p1,s1,2018-05-24 10:00:00,58.90,13.29
late,1,p2,s2,2018-05-29 10:00:00,10.00,5.00
stuck,1,p1,s1,2018-06-05 10:00:00,58.90,13.29
new,1,p2,s2,2018-06-05 10:00:00,10.00,5.00
"""

CUSTOMERS = """\
customer_id,customer_unique_id,customer_zip_code_prefix,customer_city,customer_state
c1,u1,01037,sao paulo,SP
c2,u2,20000,rio de janeiro,RJ
c3,u3,01037,sao paulo,SP
c4,u1,01037,sao paulo,SP
c5,u5,20000,rio de janeiro,RJ
"""

SELLERS = """\
seller_id,seller_zip_code_prefix,seller_city,seller_state
s1,01037,sao paulo,SP
s2,20000,rio de janeiro,RJ
"""

PRODUCTS = """\
product_id,product_category_name,product_name_lenght,product_description_lenght,\
product_photos_qty,product_weight_g,product_length_cm,product_height_cm,product_width_cm
p1,perfumaria,40,287,1,225,16,10,14
p2,,,,,300,20,10,15
"""

# The last point is in Portugal, so it must not move the median.
GEOLOCATION = """\
geolocation_zip_code_prefix,geolocation_lat,geolocation_lng,geolocation_city,geolocation_state
01037,-23.50,-46.60,sao paulo,SP
01037,-23.60,-46.70,sao paulo,SP
20000,-22.90,-43.20,rio de janeiro,RJ
20000,38.70,-9.10,rio de janeiro,RJ
"""

# r1 covers two orders. The review of "late" is answered five days after the survey is sent.
REVIEWS = """\
review_id,order_id,review_score,review_comment_title,review_comment_message,\
review_creation_date,review_answer_timestamp
r1,on_time,5,,NA,2018-06-03 00:00:00,2018-06-03 12:00:00
r1,new,5,,,2018-06-05 00:00:00,2018-06-05 12:00:00
r2,late,1,ruim,atrasado,2018-06-01 00:00:00,2018-06-06 12:00:00
"""


@pytest.fixture
def data_dir(tmp_path):
    """Write the invented files under the names of the real ones."""
    tables = {
        "orders": ORDERS,
        "order_items": ITEMS,
        "customers": CUSTOMERS,
        "sellers": SELLERS,
        "products": PRODUCTS,
        "geolocation": GEOLOCATION,
        "order_reviews": REVIEWS,
    }
    for table, text in tables.items():
        (tmp_path / f"olist_{table}_dataset.csv").write_text(text)
    return tmp_path


@pytest.fixture
def files(data_dir):
    return read_files(data_dir)


@pytest.fixture
def database(monkeypatch):
    """Create an empty database for one test, then drop it.

    Tests never touch the data loaded by `make load`, and never run against Neon.
    """
    url = get_settings().database_url
    server = psycopg.conninfo.conninfo_to_dict(url)
    if server.get("host") not in ("localhost", "127.0.0.1"):
        pytest.fail("Integration tests only run against a local Postgres")

    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        monkeypatch.setenv("DATABASE_URL", psycopg.conninfo.make_conninfo(url, dbname=name))
        try:
            with connect() as conn:
                conn.autocommit = True
                create_tables(conn)
                yield conn
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
