"""router.py - decides SQL / RAG / HYBRID / UNSUPPORTED and runs the matching pipeline(s)."""
import json
import re

from config import log_event, UNSUPPORTED_MESSAGE, READ_ONLY_MESSAGE
from llm import llm_complete
from sql_engine import run_copilot_sql
from rag_engine import rag_answer, document_titles


ROUTES = ("SQL", "RAG", "HYBRID", "UNSUPPORTED")
FORECAST_WORDS = ("predict", "forecast", "projection", "projected")
WRITE_PATTERN = re.compile(r"\b(delete|drop|truncate|erase|wipe)\b|\binsert\s+into\b|\balter\s+table\b|\bupdate\s+\w+\s+set\b", re.I)
DOC_WORDS = ("policy", "policies", "handbook", "guideline", "procedure", "according to the", "definition", "define",
             "document", "allowed", "reimburs", "leave", "insurance", "conduct", "password", "approval")
DATA_WORDS = ("revenue", "sales", "orders", "customers", "sellers", "products", "category", "categories", "payment",
              "review", "average", "total", "how many", "top ", "monthly", "state", "delivered", "canceled")

ROUTER_SYSTEM_PROMPT = """You are a question router for a business analytics assistant. Choose exactly ONE label.

SQL         - the answer is a number, ranking, trend or list that must be calculated from the SALES DATABASE
              (orders, items, prices, freight, payments, reviews, customers, sellers, products, categories, dates).
RAG         - the answer is written in the COMPANY DOCUMENTS (policies, rules, definitions). No calculation is needed.
HYBRID      - the question needs BOTH: something stated in the documents AND a number from the sales database.
UNSUPPORTED - anything else: predictions, forecasts, opinions, creative writing, general knowledge, weather, or any
              request that needs data that neither source has.

Company documents available: {documents}

EXAMPLES
Question: Which state has the most customers? -> SQL
Question: Show monthly order counts. -> SQL
Question: How many days of sick leave are allowed? -> RAG
Question: What are the password rules? -> RAG
Question: What does the policy say about returns, and how many orders were delivered? -> HYBRID
Question: Who will win the next election? -> UNSUPPORTED

Answer with exactly one word: SQL, RAG, HYBRID or UNSUPPORTED."""

SPLIT_SYSTEM_PROMPT = """Split the user's question into two standalone questions.
1. document_question: the part that must be answered from company documents (policies, rules, definitions).
2. data_question: the part that must be answered from the sales database (numbers, counts, totals).
Each one must make sense on its own. Do NOT add time periods, filters, conditions or any detail that is not in the
original question: if the original has no time period, neither sub-question may have one. Return ONLY JSON in this form:
{"document_question": "...", "data_question": "..."}"""


def keyword_route(question):
    """Last-resort routing by keywords, used only if the LLM fails or answers with something unexpected."""
    q = question.lower()
    doc = any(w in q for w in DOC_WORDS)
    data = any(w in q for w in DATA_WORDS)
    if doc and data:
        return "HYBRID"
    if doc:
        return "RAG"
    if data:
        return "SQL"
    return "UNSUPPORTED"


def route_question(question):
    """Decide SQL / RAG / HYBRID / UNSUPPORTED. Order: rule guard -> LLM label -> keyword fallback."""
    q = question.lower()
    if any(w in q for w in FORECAST_WORDS):                 # forecasting is out of scope, no LLM needed
        return {"route": "UNSUPPORTED", "method": "rule"}
    if WRITE_PATTERN.search(question):                      # this copilot never changes data
        return {"route": "UNSUPPORTED", "method": "write guard"}
    try:
        titles = ", ".join(document_titles()) or "none"
        label = llm_complete(ROUTER_SYSTEM_PROMPT.replace("{documents}", titles), f"Question: {question}\nLabel:", max_tokens=10)
        words = re.findall(r"[A-Za-z]+", label.upper())
        if words and words[0] in ROUTES:
            return {"route": words[0], "method": "llm"}
    except Exception:
        pass
    return {"route": keyword_route(question), "method": "keyword fallback"}


def split_hybrid(question):
    """Split a HYBRID question into (document_question, data_question, how)."""
    try:
        raw = llm_complete(SPLIT_SYSTEM_PROMPT, f"Question: {question}", max_tokens=200)
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.I)
        data = json.loads(raw)
        d, s = str(data["document_question"]).strip(), str(data["data_question"]).strip()
        if d and s:
            return d, s, "llm"
    except Exception:
        pass
    return question, question, "full question used for both parts"


def hybrid_summary(question, rag_res, sql_res):
    """Combine the two results, keeping document facts and database calculations clearly separate."""
    doc_part = rag_res["answer"] if rag_res["status"] == "ANSWERED" else f"(not available: {rag_res['message']})"
    if sql_res["status"] == "SUCCESS" and sql_res["df"] is not None:
        data_part = sql_res["df"].head(10).to_csv(index=False)
    else:
        data_part = f"(not available: {sql_res['message']})"
    system = ("You combine two separate findings into one short answer for a business user. Write at most 100 words in two "
              "labelled parts: 'From the documents (stated policy or definition):' and 'From the database (calculated):'. "
              "Use ONLY the text given. If a part says not available, say so plainly and do not guess. "
              "Never claim that one part proves or explains the other.")
    return llm_complete(system, f"Question: {question}\n\nDOCUMENT FINDING:\n{doc_part}\n\nDATABASE RESULT:\n{data_part}", max_tokens=300)


def answer_question(question):
    """The whole copilot: route, run the right pipeline(s), return one result dictionary. Never raises."""
    res = {"question": question, "route": "", "method": "", "sql": None, "rag": None,
           "sub_questions": None, "summary": "", "message": ""}
    r = route_question(question)
    res["route"], res["method"] = r["route"], r["method"]

    if r["route"] == "UNSUPPORTED":
        res["message"] = READ_ONLY_MESSAGE if r["method"] == "write guard" else UNSUPPORTED_MESSAGE
        log_event(question, "ROUTER", "", r["method"], "UNSUPPORTED")
        return res
    if r["route"] == "SQL":
        res["sql"] = run_copilot_sql(question, show=False)
    elif r["route"] == "RAG":
        res["rag"] = rag_answer(question)
    else:
        doc_q, data_q, how = split_hybrid(question)
        res["sub_questions"] = {"document_question": doc_q, "data_question": data_q, "split_by": how}
        res["rag"] = rag_answer(doc_q)
        res["sql"] = run_copilot_sql(data_q, show=False)
        if res["rag"]["status"] == "ANSWERED" or res["sql"]["status"] == "SUCCESS":
            try:
                res["summary"] = hybrid_summary(question, res["rag"], res["sql"])
            except Exception:
                res["summary"] = ""
    log_event(question, "ROUTER", "", r["method"], r["route"])
    return res
