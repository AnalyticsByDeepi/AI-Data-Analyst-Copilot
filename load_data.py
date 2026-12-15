import pandas as pd
import mysql.connector
from getpass import getpass
from pathlib import Path
from datetime import datetime

# ============================================================
# CONFIGURATION
# ============================================================

DATA_DIR = Path(r"C:\Users\Lenovo\Desktop\GEN PROJECT\DATA")

DB_HOST = "localhost"
DB_PORT = 3306
DB_USER = "root"
DB_NAME = "sales_copilot"


# ============================================================
# MYSQL CONNECTION
# ============================================================

password = getpass("Enter your MySQL root password: ")

connection = mysql.connector.connect(
    host=DB_HOST,
    port=DB_PORT,
    user=DB_USER,
    password=password,
    database=DB_NAME
)

cursor = connection.cursor()

print("\nConnected to MySQL successfully!")
print(f"Database: {DB_NAME}\n")


# ============================================================
# HELPER FUNCTION
# ============================================================

def clean_value(value):
    """Convert Pandas values into MySQL-compatible values."""

    if pd.isna(value):
        return None

    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()

    # Convert NumPy scalar values to normal Python values
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass

    return value


def load_table(csv_file, table_name, columns, insert_sql,
               date_columns=None, chunksize=5000):

    print(f"Loading {table_name}...")

    file_path = DATA_DIR / csv_file

    total_rows = 0

    for chunk in pd.read_csv(
        file_path,
        usecols=columns,
        chunksize=chunksize
    ):

        # Convert date columns
        if date_columns:
            for column in date_columns:
                chunk[column] = pd.to_datetime(
                    chunk[column],
                    errors="coerce"
                )

        # Replace NaN/NaT with None
        rows = [
            tuple(clean_value(value) for value in row)
            for row in chunk[columns].itertuples(index=False, name=None)
        ]

        cursor.executemany(insert_sql, rows)
        connection.commit()

        total_rows += len(rows)

        print(f"   Loaded: {total_rows:,} rows")

    print(f"✓ {table_name}: {total_rows:,} rows loaded\n")


# # ============================================================
# # 1. CUSTOMERS
# # ============================================================

load_table(
    "olist_customers_dataset.csv",
    "customers",

    [
        "customer_id",
        "customer_unique_id",
        "customer_zip_code_prefix",
        "customer_city",
        "customer_state"
    ],

    """
    INSERT INTO customers (
        customer_id,
        customer_unique_id,
        customer_zip_code_prefix,
        customer_city,
        customer_state
    )
    VALUES (%s, %s, %s, %s, %s)
    """
)


# # ============================================================
# # 2. SELLERS
# # ============================================================

load_table(
    "olist_sellers_dataset.csv",
    "sellers",

    [
        "seller_id",
        "seller_zip_code_prefix",
        "seller_city",
        "seller_state"
    ],

    """
    INSERT INTO sellers (
        seller_id,
        seller_zip_code_prefix,
        seller_city,
        seller_state
    )
    VALUES (%s, %s, %s, %s)
    """
)

# ============================================================
# 3. PRODUCTS
# ============================================================

load_table(
    "olist_products_dataset.csv",
    "products",

    [
    "product_id",
    "product_category_name",
    "product_name_lenght",
    "product_description_lenght",
    "product_photos_qty",
    "product_weight_g",
    "product_length_cm",
    "product_height_cm",
    "product_width_cm"
],

    """
    INSERT INTO products (
        product_id,
        product_category_name,
        product_name_length,
        product_description_length,
        product_photos_qty,
        product_weight_g,
        product_length_cm,
        product_height_cm,
        product_width_cm
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
)


# ============================================================
# 4. CATEGORY TRANSLATION
# ============================================================

load_table(
    "product_category_name_translation.csv",
    "category_translation",

    [
        "product_category_name",
        "product_category_name_english"
    ],

    """
    INSERT INTO category_translation (
        product_category_name,
        product_category_name_english
    )
    VALUES (%s, %s)
    """
)


# ============================================================
# 5. ORDERS
# ============================================================

load_table(
    "olist_orders_dataset.csv",
    "orders",

    [
        "order_id",
        "customer_id",
        "order_status",
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date"
    ],

    """
    INSERT INTO orders (
        order_id,
        customer_id,
        order_status,
        order_purchase_timestamp,
        order_approved_at,
        order_delivered_carrier_date,
        order_delivered_customer_date,
        order_estimated_delivery_date
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """,

    date_columns=[
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date"
    ]
)


# ============================================================
# 6. ORDER ITEMS
# ============================================================

load_table(
    "olist_order_items_dataset.csv",
    "order_items",

    [
        "order_id",
        "order_item_id",
        "product_id",
        "seller_id",
        "shipping_limit_date",
        "price",
        "freight_value"
    ],

    """
    INSERT INTO order_items (
        order_id,
        order_item_id,
        product_id,
        seller_id,
        shipping_limit_date,
        price,
        freight_value
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    """,

    date_columns=[
        "shipping_limit_date"
    ]
)


# ============================================================
# 7. PAYMENTS
# ============================================================

load_table(
    "olist_order_payments_dataset.csv",
    "payments",

    [
        "order_id",
        "payment_sequential",
        "payment_type",
        "payment_installments",
        "payment_value"
    ],

    """
    INSERT INTO payments (
        order_id,
        payment_sequential,
        payment_type,
        payment_installments,
        payment_value
    )
    VALUES (%s, %s, %s, %s, %s)
    """
)


# ============================================================
# 8. REVIEWS
# ============================================================

load_table(
    "olist_order_reviews_dataset.csv",
    "reviews",

    [
        "review_id",
        "order_id",
        "review_score",
        "review_comment_title",
        "review_comment_message",
        "review_creation_date",
        "review_answer_timestamp"
    ],

    """
    INSERT INTO reviews (
        review_id,
        order_id,
        review_score,
        review_comment_title,
        review_comment_message,
        review_creation_date,
        review_answer_timestamp
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    """,

    date_columns=[
        "review_creation_date",
        "review_answer_timestamp"
    ]
)


# ============================================================
# FINISH
# ============================================================

cursor.close()
connection.close()

print("=" * 60)
print("ALL DATA LOADED SUCCESSFULLY!")
print("=" * 60)