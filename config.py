"""config.py - settings and constants shared by every module.

Secrets (database password, API keys) are read from the .env file.
They are never written in code and never written to the log.
"""
import os
import logging
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# ---------------- MySQL ----------------
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "sales_copilot"),
}

# ---------------- LLM (provider is configurable) ----------------
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "").strip().lower()   # anthropic / openai / openai_compatible
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL") or None

# ---------------- RAG ----------------
DOC_DIR = BASE_DIR / "documents"
VECTOR_DIR = BASE_DIR / "vector_store"
LOG_DIR = BASE_DIR / "logs"
EMBED_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
CHUNK_SIZE = 500
CHUNK_OVERLAP = 80
TOP_K = 4
RELATIVE_MARGIN = 0.15
DEFAULT_MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.35"))   # overridden by vector_store/meta.json if present

# ---------------- SQL ----------------
MAX_ROWS = 1000
CURRENCY = "BRL"
TABLES = ["customers", "sellers", "products", "orders", "order_items", "payments", "reviews", "category_translation"]

EXPECTED_COLUMNS = {
    "customers": ["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city", "customer_state"],
    "sellers": ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
    "products": ["product_id", "product_category_name", "product_name_length", "product_description_length",
                 "product_photos_qty", "product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm"],
    "orders": ["order_id", "customer_id", "order_status", "order_purchase_timestamp", "order_approved_at",
               "order_delivered_carrier_date", "order_delivered_customer_date", "order_estimated_delivery_date"],
    "order_items": ["order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_date", "price", "freight_value"],
    "payments": ["order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value"],
    "reviews": ["review_id", "order_id", "review_score", "review_comment_title", "review_comment_message",
                "review_creation_date", "review_answer_timestamp"],
    "category_translation": ["product_category_name", "product_category_name_english"],
}

# (child_table, child_column, parent_table, parent_column, relationship)
RELATIONSHIPS = [
    ("orders", "customer_id", "customers", "customer_id", "many orders : 1 customer record"),
    ("order_items", "order_id", "orders", "order_id", "many items : 1 order"),
    ("order_items", "product_id", "products", "product_id", "many items : 1 product"),
    ("order_items", "seller_id", "sellers", "seller_id", "many items : 1 seller"),
    ("payments", "order_id", "orders", "order_id", "many payments : 1 order"),
    ("reviews", "order_id", "orders", "order_id", "many reviews : 1 order"),
    ("products", "product_category_name", "category_translation", "product_category_name", "many products : 1 category"),
]

# ---------------- Standard messages ----------------
NOT_FOUND_MESSAGE = "I couldn't find enough information in the available business documents to answer that question."
RETRIEVAL_FAIL_MESSAGE = "I couldn't retrieve relevant information from the available documents."
UNSUPPORTED_MESSAGE = "This question is outside the current scope of the Data Analyst Copilot."
READ_ONLY_MESSAGE = "This copilot is read-only. It can answer questions about the data, but it cannot change it."

# ---------------- Logging (never logs credentials) ----------------
def get_logger():
    logger = logging.getLogger("copilot")
    if not logger.handlers:
        LOG_DIR.mkdir(exist_ok=True)
        handler = logging.FileHandler(LOG_DIR / "copilot.log", encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def log_event(question, qtype, sql, validation, status, error=""):
    """One line per question: timestamp, type, status, validation result, question, SQL, error."""
    get_logger().info(f"type={qtype} | status={status} | validation={validation} | question={question!r} | sql={sql!r} | error={error!r}")


def missing_llm_settings():
    """Names (never values) of LLM settings that are missing from .env."""
    missing = []
    if not LLM_PROVIDER:
        missing.append("LLM_PROVIDER")
    if not LLM_MODEL:
        missing.append("LLM_MODEL")
    if not LLM_API_KEY and LLM_PROVIDER != "openai_compatible":
        missing.append("LLM_API_KEY")
    return missing
