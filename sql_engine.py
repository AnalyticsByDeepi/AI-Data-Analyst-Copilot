"""sql_engine.py - Text-to-SQL: schema context, SQL generation, SQL safety validation, full pipeline."""
import re

from config import TABLES, EXPECTED_COLUMNS, RELATIONSHIPS, DB_CONFIG, MAX_ROWS, log_event
from llm import llm_complete
from database import run_query, execute_validated, classify_db_error, short_reason

# =====================================================================
# 1. Schema context (what the LLM is allowed to know about the database)
# =====================================================================
TABLE_NOTES = {
    "customers": "one row per customer record (one per order). customer_unique_id identifies the real person.",
    "sellers": "one row per seller.",
    "products": "one row per product; product_category_name is in Portuguese.",
    "orders": "one row per order, with status and key dates.",
    "order_items": "one row per product line inside an order. This is the table that holds sales revenue (price).",
    "payments": "one row per payment record of an order (an order can have several).",
    "reviews": "one row per customer review of an order.",
    "category_translation": "maps Portuguese category names to English.",
}
TABLE_KEYWORDS = {
    "customers": ["customer", "buyer", "client", "repeat"],
    "sellers": ["seller", "vendor", "merchant"],
    "products": ["product", "category", "categories", "weight", "photo"],
    "orders": ["order", "status", "deliver", "cancel", "late", "month", "year", "daily", "weekly", "trend", "date", "purchase", "time"],
    "order_items": ["revenue", "sales", "sold", "price", "freight", "item", "top", "best", "value", "income"],
    "payments": ["pay", "installment", "credit", "boleto", "voucher", "debit"],
    "reviews": ["review", "score", "rating", "satisf", "feedback"],
    "category_translation": ["category", "categories"],
}
BRIDGES = {  # if table X is needed, these are usually needed to join it to the rest
    "category_translation": ["products"], "products": ["order_items"], "sellers": ["order_items"],
    "order_items": ["orders"], "payments": ["orders"], "reviews": ["orders"], "customers": ["orders"],
}
BUSINESS_RULES = """
- Revenue or sales = SUM(order_items.price). It excludes freight_value.
- Count orders with COUNT(DISTINCT order_id). Count real customers with COUNT(DISTINCT customer_unique_id).
- Average order value = SUM(order_items.price) / COUNT(DISTINCT order_items.order_id).
- For product categories in English: LEFT JOIN category_translation ON products.product_category_name = category_translation.product_category_name, and use COALESCE(category_translation.product_category_name_english, products.product_category_name, 'unknown').
- Time analysis uses orders.order_purchase_timestamp unless the question names another date.
- A late delivery is order_delivered_customer_date > order_estimated_delivery_date.
- Cancellation rate = canceled orders / all orders.
- The database has NO information about returned or refunded orders. Questions about returns or refunds cannot be answered (output CANNOT_ANSWER).
- The database has NO cost or profit data. Questions about profit or margins cannot be answered (output CANNOT_ANSWER).
- Currency is BRL.
""".strip()

_allowed_cache = {}


def allowed_values():
    """Real order statuses and payment types, read once from the database (empty lists if MySQL is down)."""
    if "v" not in _allowed_cache:
        try:
            statuses = run_query("SELECT DISTINCT order_status FROM orders")["order_status"].dropna().tolist()
            types = run_query("SELECT DISTINCT payment_type FROM payments")["payment_type"].dropna().tolist()
            _allowed_cache["v"] = (statuses, types)
        except Exception:
            return [], []
    return _allowed_cache["v"]


def column_notes():
    statuses, types = allowed_values()
    return {
        ("orders", "order_status"): f"allowed values: {', '.join(statuses)}" if statuses else "order status text",
        ("orders", "order_purchase_timestamp"): "when the order was placed; use for sales over time",
        ("order_items", "price"): "item price in BRL, excluding freight",
        ("order_items", "freight_value"): "shipping cost in BRL",
        ("payments", "payment_type"): f"allowed values: {', '.join(types)}" if types else "payment type text",
        ("payments", "payment_value"): "amount paid in BRL",
        ("reviews", "review_score"): "integer 1 (worst) to 5 (best)",
        ("customers", "customer_unique_id"): "use COUNT(DISTINCT customer_unique_id) to count real customers",
        ("customers", "customer_state"): "two-letter Brazilian state code",
        ("sellers", "seller_state"): "two-letter Brazilian state code",
        ("category_translation", "product_category_name_english"): "English category name to show to users",
    }


def get_relevant_tables(question):
    """Step 1: keyword match. Step 2: add bridge tables so joins are possible."""
    q = question.lower()
    chosen = {t for t, words in TABLE_KEYWORDS.items() if any(w in q for w in words)}
    if not chosen:
        return list(TABLES)
    changed = True
    while changed:
        changed = False
        for t in list(chosen):
            for b in BRIDGES.get(t, []):
                if b not in chosen:
                    chosen.add(b)
                    changed = True
    return [t for t in TABLES if t in chosen]


def format_schema(tables):
    notes = column_notes()
    lines = []
    for t in tables:
        lines.append(f"TABLE {t}  -- {TABLE_NOTES[t]}")
        for c in EXPECTED_COLUMNS[t]:
            note = notes.get((t, c), "")
            lines.append(f"  - {c}" + (f"  -- {note}" if note else ""))
    joins = [f"{c}.{cc} = {p}.{pc}" for c, cc, p, pc, _ in RELATIONSHIPS if c in tables and p in tables]
    if joins:
        lines.append("JOIN CONDITIONS:")
        lines += [f"  - {j}" for j in joins]
    return "\n".join(lines)


# =====================================================================
# 2. Prompt and SQL generation (nothing is executed here)
# =====================================================================
SQL_SYSTEM_PROMPT = """You are an expert MySQL 8 data analyst. Convert the user's question into ONE read-only MySQL SELECT query.

STRICT RULES
1. Use ONLY the tables and columns listed in the schema. Never invent tables or columns.
2. Output ONLY the SQL query. No explanation, no markdown fences, no comments.
3. Only SELECT (or WITH ... SELECT). Never write INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, CREATE, RENAME, GRANT or REVOKE.
4. Use explicit JOIN ... ON syntax. Never list several tables separated by commas.
5. Use MySQL syntax: DATE_FORMAT(col, '%Y-%m') for months, YEAR(col) and MONTH(col). Do not use EXTRACT.
6. Give every calculated column a readable alias. Round money to 2 decimals.
7. For rankings and lists add ORDER BY and a LIMIT (use LIMIT 100 if the user gives no number).
8. If the question cannot be answered from this schema (forecasts, opinions, company policies, anything not in the tables), output exactly: CANNOT_ANSWER"""

FEW_SHOT = """EXAMPLES
Question: How many orders were delivered?
SQL: SELECT COUNT(*) AS delivered_orders FROM orders WHERE order_status = 'delivered'

Question: What is the total freight value for each seller state?
SQL: SELECT s.seller_state, ROUND(SUM(oi.freight_value), 2) AS total_freight FROM order_items oi JOIN sellers s ON oi.seller_id = s.seller_id GROUP BY s.seller_state ORDER BY total_freight DESC LIMIT 100

Question: Predict next year's sales.
SQL: CANNOT_ANSWER"""


def clean_sql(text):
    """Remove markdown fences or labels the LLM may add around the SQL."""
    t = text.strip()
    t = re.sub(r"^```(?:sql)?\s*", "", t, flags=re.I)
    t = re.sub(r"\s*```$", "", t)
    t = re.sub(r"^SQL:\s*", "", t, flags=re.I)
    return t.strip()


def generate_sql(question):
    tables = get_relevant_tables(question)
    user_prompt = (f"BUSINESS DEFINITIONS\n{BUSINESS_RULES}\n\nSCHEMA\n{format_schema(tables)}\n\n"
                   f"{FEW_SHOT}\n\nNow answer this question.\nQuestion: {question}\nSQL:")
    raw = llm_complete(SQL_SYSTEM_PROMPT, user_prompt)
    sql = clean_sql(raw)
    return {"question": question, "tables": tables, "raw": raw, "sql": sql,
            "cannot_answer": sql.upper().startswith("CANNOT_ANSWER")}


# =====================================================================
# 3. SQL safety validator (safety layer 1)
# =====================================================================
FORBIDDEN_KEYWORDS = ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE", "CREATE", "RENAME", "GRANT", "REVOKE",
                      "REPLACE", "MERGE", "CALL", "EXEC", "EXECUTE", "LOAD", "LOCK", "UNLOCK", "INTO",
                      "OUTFILE", "DUMPFILE", "HANDLER", "PREPARE"]
DANGEROUS_FUNCTIONS = ["SLEEP", "BENCHMARK", "LOAD_FILE", "GET_LOCK", "RELEASE_LOCK"]


def _mask_literals(sql):
    """Replace quoted text with a placeholder so words inside quotes are never mistaken for SQL commands."""
    return re.sub(r"'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.|\"\")*\"", "__STR__", sql)


def _has_comma_join(masked):
    """True if a FROM/JOIN table (or sub-query) is followed by a comma, as in FROM a, b."""
    stop_words = {"WHERE", "GROUP", "ORDER", "HAVING", "LIMIT", "JOIN", "INNER", "LEFT", "RIGHT", "CROSS", "NATURAL",
                  "FULL", "OUTER", "ON", "USING", "UNION", "STRAIGHT_JOIN"}
    for m in re.finditer(r"\b(?:FROM|JOIN)\b", masked, flags=re.I):
        i = m.end()
        while i < len(masked) and masked[i].isspace():
            i += 1
        if i < len(masked) and masked[i] == "(":
            depth = 0
            while i < len(masked):
                depth += (masked[i] == "(") - (masked[i] == ")")
                i += 1
                if depth == 0:
                    break
        else:
            n = re.match(r"`?\w+`?(?:\s*\.\s*`?\w+`?)?", masked[i:])
            if not n:
                continue
            i += n.end()
        a = re.match(r"\s*(?:AS\s+)?`?(\w+)`?", masked[i:], flags=re.I)
        if a and a.group(1).upper() not in stop_words:
            i += a.end()
        if re.match(r"\s*,", masked[i:]):
            return True
    return False


def validate_sql(sql):
    """Check one SQL string. Returns a dict: valid, code, reason, sql (cleaned), tables."""
    res = {"valid": False, "code": "", "reason": "", "sql": "", "tables": []}

    def fail(code_, reason):
        res["code"], res["reason"] = code_, reason
        return res

    s = (sql or "").strip()
    if s.endswith(";"):
        s = s[:-1].rstrip()
    if not s:
        return fail("EMPTY", "The query is empty.")

    masked = _mask_literals(s)
    if "'" in masked or '"' in masked:
        return fail("QUOTES", "Unbalanced quotation marks.")
    if "--" in masked or "/*" in masked or "*/" in masked or "#" in masked:
        return fail("COMMENT", "SQL comments are not allowed.")

    upper = masked.upper()
    bad = [k for k in FORBIDDEN_KEYWORDS if re.search(rf"\b{k}\b", upper)]
    if bad:
        return fail("WRITE_KEYWORD", f"Not a read-only operation. Blocked keyword(s): {', '.join(bad)}.")
    if ";" in masked:
        return fail("MULTI_STATEMENT", "Only one SQL statement is allowed.")
    funcs = [f for f in DANGEROUS_FUNCTIONS if re.search(rf"\b{f}\s*\(", upper)]
    if funcs:
        return fail("DANGEROUS_FUNCTION", f"Blocked function(s): {', '.join(funcs)}.")
    if "@" in masked:
        return fail("VARIABLE", "User and system variables are not allowed.")
    if not re.match(r"(SELECT|WITH)\b", upper.lstrip("( ")):
        return fail("NOT_SELECT", "Only SELECT queries are allowed.")

    scan = re.sub(r"\b(?:EXTRACT|TRIM|SUBSTRING|SUBSTR)\s*\([^()]*\)", "FN_EXPR", masked, flags=re.I)
    if _has_comma_join(scan):
        return fail("COMMA_JOIN", "Comma-separated tables are not allowed. Use explicit JOIN ... ON.")

    cte_names = {n.lower() for n in re.findall(r"\b(\w+)\s+AS\s*\(", scan, flags=re.I)}
    allowed = set(TABLES) | cte_names
    used = []
    for m in re.finditer(r"\b(?:FROM|JOIN)\s+(?:`?(\w+)`?\s*\.\s*)?`?(\w+)`?", scan, flags=re.I):
        schema_, table = m.group(1), m.group(2).lower()
        if schema_ and schema_.lower() != DB_CONFIG["database"].lower():
            return fail("TABLE_NOT_ALLOWED", f"Schema '{schema_}' is not allowed.")
        if table not in allowed:
            return fail("TABLE_NOT_ALLOWED", f"Table '{table}' is not in the allowed list.")
        if table in TABLES and table not in used:
            used.append(table)
    if not used:
        return fail("TABLE_NOT_ALLOWED", "The query does not use any of the allowed tables.")

    if not re.search(r"\bLIMIT\b", upper):
        s = f"{s} LIMIT {MAX_ROWS}"
    res.update(valid=True, code="OK", reason="Passed all safety checks.", sql=s, tables=used)
    return res


def safe_message(v):
    """The message a USER should see when a query is blocked."""
    if v["code"] in ("WRITE_KEYWORD", "DANGEROUS_FUNCTION"):
        return "I couldn't execute that query because it is not a permitted read-only operation."
    return "The generated SQL could not be safely executed."


# =====================================================================
# 4. The complete pipeline
# =====================================================================


# =====================================================================
# 3b. Honesty guards: known data gaps, values that do not exist, and a grounded explanation
# =====================================================================
UNAVAILABLE_TOPICS = [   # things the database does NOT contain (extend this list when you find more gaps)
    (r"\b(returns?|returned|refunds?|refunded)\b", "returned or refunded orders"),
    (r"\b(profit|profits|profitability|margins?|cogs|cost of goods)\b", "costs or profit margins"),
]


def unavailable_topic(question):
    """If the question is about something the database does not contain, say what. Otherwise return None."""
    for pattern, description in UNAVAILABLE_TOPICS:
        if re.search(pattern, question, flags=re.I):
            return description
    return None


def find_unknown_values(sql, statuses, payment_types):
    """Values compared with order_status or payment_type that do not exist in the data (for example 'returned')."""
    problems = []
    for col, allowed in (("order_status", statuses), ("payment_type", payment_types)):
        if not allowed:
            continue
        known = {a.lower() for a in allowed}
        for m in re.finditer(rf"\b{col}\s*(?:=|<>|!=)\s*'([^']*)'", sql, flags=re.I):
            if m.group(1).lower() not in known:
                problems.append(f"{col} = '{m.group(1)}'")
        for m in re.finditer(rf"\b{col}\s+(?:NOT\s+)?IN\s*\(([^)]*)\)", sql, flags=re.I):
            for lit in re.findall(r"'([^']*)'", m.group(1)):
                if lit.lower() not in known:
                    problems.append(f"{col} = '{lit}'")
    return problems


def _fmt_number(v):
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"


def result_facts(df):
    """Exact facts computed with pandas, so the LLM never has to calculate or guess."""
    lines = [f"Number of rows: {len(df)}"]
    num = df.select_dtypes("number").columns.tolist()
    labels = [c for c in df.columns if c not in num]
    label = labels[0] if labels else None
    for c in num[:3]:
        s = df[c].dropna()
        if s.empty:
            continue
        if len(df) == 1:
            lines.append(f"{c} = {_fmt_number(s.iloc[0])}")
            continue
        name = (lambda i: str(df.loc[i, label])) if label else (lambda i: f"row {i}")
        lines.append(f"{c}: highest = {_fmt_number(s.max())} ({name(s.idxmax())}); lowest = {_fmt_number(s.min())} ({name(s.idxmin())}); average = {_fmt_number(s.mean())}")
        if label and len(df) >= 3:
            lines.append(f"{c}: first = {_fmt_number(df[c].iloc[0])} ({df[label].iloc[0]}); last = {_fmt_number(df[c].iloc[-1])} ({df[label].iloc[-1]})")
            if s.median() > 0:
                low = df.loc[df[c] < 0.10 * s.median(), label].astype(str).tolist()
                if low:
                    lines.append(f"{c}: unusually low values (below 10% of the median) at: {', '.join(low[:5])}. These may be incomplete periods.")
    return "\n".join(lines)


def explain_result(question, sql, df):
    """Business explanation. The LLM may only use the result table and the exact facts computed by pandas."""
    system = ("You are a careful business analyst writing for a junior audience. Use ONLY the result table and the EXACT FACTS given; "
              "never calculate or guess other numbers. Write at most 110 words as plain sentences in three labelled parts: "
              "(1) What the query does, in one sentence. "
              "(2) FACT: the 2 to 4 most important numbers, written in words (never paste table rows or CSV text). "
              "(3) INFERENCE: one cautious interpretation, clearly labelled as an inference, never a claim about the cause. "
              "A LIMIT clause only limits how many rows are listed; it does not change totals, counts or averages, so never treat it as a sample. "
              "If the facts mention unusually low periods, say they may be incomplete periods.")
    user = (f"Question: {question}\nSQL: {sql}\n\nEXACT FACTS (computed by code):\n{result_facts(df)}\n\n"
            f"Result table ({min(len(df), 40)} of {len(df)} rows shown):\n{df.head(40).to_csv(index=False)}")
    return llm_complete(system, user, max_tokens=400)


def run_copilot_sql(question, show=False, explain=True):
    """Question -> SQL -> validation -> MySQL -> DataFrame -> explanation. Always returns a dict, never raises.
    (The 'show' argument exists only so the notebook and the app can call this function the same way.)"""
    out = {"question": question, "status": "", "sql": "", "df": None, "message": "",
           "explanation": "", "validation": None}

    def finish(status, message="", error=""):
        out["status"], out["message"] = status, message
        log_event(question, "SQL", out["sql"], (out["validation"] or {}).get("code", "-"), status, error)
        return out

    gap = unavailable_topic(question)          # known data gap: answer honestly without calling the LLM
    if gap:
        return finish("CANNOT_ANSWER", f"The database has no information about {gap}, so I can't calculate this.")

    try:
        gen = generate_sql(question)
    except Exception as e:
        return finish("LLM_ERROR", "The language model could not be reached. Check the API key, model name and internet connection.", short_reason(e))
    out["sql"] = gen["sql"]
    if gen["cannot_answer"]:
        out["sql"] = ""
        return finish("CANNOT_ANSWER", "I don't have enough information to answer this from the available data.")

    v = validate_sql(gen["sql"])
    out["validation"] = v
    if not v["valid"]:
        return finish("BLOCKED", safe_message(v) + f"\n(Reason: {v['reason']})")
    out["sql"] = v["sql"]
    unknown = find_unknown_values(v["sql"], *allowed_values())
    if unknown:                                # for example order_status = 'returned' does not exist in the data
        return finish("UNKNOWN_VALUE", "I couldn't answer that from the available data: the query used a value that does not exist in the database ("
                      + "; ".join(unknown) + "). The data may not track this information.")

    try:
        df = execute_validated(v["sql"])
    except Exception as e:
        if classify_db_error(e) == "DB_UNAVAILABLE":
            return finish("DB_UNAVAILABLE", "Database connection failed. Please check MySQL configuration.", short_reason(e))
        return finish("SQL_ERROR", f"I couldn't execute the generated query.\n\nReason:\n{short_reason(e)}\n\nPlease try rephrasing your question.", short_reason(e))
    out["df"] = df
    if df.empty:
        return finish("EMPTY", "No matching records were found.")

    if explain:
        try:
            out["explanation"] = explain_result(question, gen["sql"], df)   # not the auto-capped SQL
        except Exception:
            out["explanation"] = "(Explanation unavailable: the language model could not be reached.)"
    return finish("SUCCESS")
