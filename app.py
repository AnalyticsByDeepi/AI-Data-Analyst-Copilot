"""app.py - Streamlit interface for the AI-Powered Data Analyst Copilot.
Run with:  py -m streamlit run app.py
"""
import streamlit as st

import bi
import rag_engine
from config import TABLES, LLM_PROVIDER, LLM_MODEL, missing_llm_settings, log_event
from database import database_status
from router import answer_question

st.set_page_config(page_title="AI-Powered Data Analyst Copilot", page_icon="📊", layout="wide")

EXAMPLES = {
    "Sales questions (SQL)": [
        "What is the total revenue?",
        "What are the monthly sales?",
        "Which product categories generate the most revenue?",
        "What are the top 5 product categories by revenue?",
        "Which payment method is most commonly used?",
        "How is the review score distributed?",
    ],
    "Document questions (RAG)": [
        "What is the leave policy?",
        "What does the IT policy say?",
        "What are the travel guidelines?",
        "What is the definition of revenue according to the business document?",
    ],
    "Both (HYBRID)": [
        "How does the metrics document define cancellation rate, and what is the cancellation rate in our data?",
        "What is the customer return period in the policy, and how many orders were returned?",
    ],
}


def pick_example(q):
    """Button callback: put the example in the box and run it."""
    st.session_state["question"] = q
    st.session_state["run_now"] = True


# =========================== sidebar ===========================
with st.sidebar:
    st.header("About")
    st.write("Ask questions in plain English. The copilot decides whether to query the **MySQL sales database** "
             "(Text-to-SQL), search **business documents** (RAG), or use both. Only validated, read-only SQL is ever executed.")

    st.header("System status")
    if st.button("Refresh status") or "db_status" not in st.session_state:
        st.session_state["db_status"] = database_status()
    db = st.session_state["db_status"]
    if db["ok"]:
        st.success("Database: connected")
    else:
        st.error(db["message"])

    rag = rag_engine.rag_status()
    if rag["ready"]:
        st.success(f"RAG: index ready ({rag['chunks']} chunks, {len(rag['documents'])} documents)")
    else:
        st.info("RAG: " + rag["message"])

    missing = missing_llm_settings()
    if missing:
        st.error("LLM not configured. Missing in .env: " + ", ".join(missing))
    else:
        st.success(f"LLM: {LLM_PROVIDER} / {LLM_MODEL}")

    st.header("Available tables")
    for t in TABLES:
        count = db["tables"].get(t)
        st.write(f"- `{t}`" + (f" ({count:,} rows)" if count is not None else ""))

    if st.button("Rebuild document index"):
        with st.spinner("Rebuilding the document index..."):
            try:
                n = rag_engine.build_index()
                st.success(f"Index rebuilt: {n} chunks.")
            except Exception as e:
                st.error("Could not rebuild the index: " + str(e)[:150])

    st.header("Example questions")
    for group, questions in EXAMPLES.items():
        st.caption(group)
        for i, q in enumerate(questions):
            st.button(q, key=f"{group}-{i}", on_click=pick_example, args=(q,))


# =========================== result renderers ===========================
def render_sql(res, question):
    st.markdown(f"**Status:** `{res['status']}`")
    if res["sql"]:
        with st.expander("Generated SQL", expanded=False):
            st.code(res["sql"], language="sql")
            v = res["validation"]
            if v:
                st.caption(f"Validation: {'passed' if v['valid'] else 'blocked'} ({v['code']})")
    df = res["df"]
    if df is None or df.empty:
        st.warning(res["message"] or "No matching records were found.")
        return
    spec = bi.choose_visual(df, question)
    if spec["type"] == "kpi":
        st.subheader("KPI")
        items = bi.kpi_items(df)
        cols = st.columns(min(len(items), 4))
        for i, (label, value) in enumerate(items):
            cols[i % len(cols)].metric(label, value)
    st.subheader("Results")
    st.dataframe(df)
    fig = bi.make_chart(df, spec)
    if fig is not None:
        st.subheader("Chart")
        st.plotly_chart(fig)
        note = bi.low_period_note(df, spec)
        if note:
            st.warning(note)
    st.caption("Visual chosen: " + spec["reason"])
    if res["explanation"]:
        st.subheader("AI business insight")
        st.info(res["explanation"])
    if res["validation"]:
        st.caption("Source: MySQL database, tables used: " + ", ".join(res["validation"]["tables"]))


def render_rag(res):
    st.markdown(f"**Status:** `{res['status']}`")
    if res["answer"]:
        st.subheader("Answer")
        st.write(res["answer"])
        st.markdown("**Source:** " + "; ".join(res["sources"]))
        if res["unsupported_numbers"]:
            st.warning("These numbers are in the answer but not in the retrieved text: " + ", ".join(res["unsupported_numbers"]))
    else:
        st.warning(res["message"])
    if res["hits"]:
        used = {h["chunk_id"] for h in res["used"]}
        with st.expander("Retrieved passages"):
            for h in res["hits"]:
                flag = "sent to the LLM" if h["chunk_id"] in used else "not used"
                st.markdown(f"**#{h['rank']}** `{h['source']}` score {h['score']:.2f} ({flag})")
                st.caption(h["text"])


def render(res):
    st.markdown(f"**Question type:** `{res['route']}` (decided by {res['method']})")
    if res["route"] == "UNSUPPORTED":
        st.warning(res["message"])
    elif res["route"] == "SQL":
        render_sql(res["sql"], res["question"])
    elif res["route"] == "RAG":
        render_rag(res["rag"])
    else:
        sq = res["sub_questions"]
        st.caption(f"Split into a document question and a data question (by {sq['split_by']}).")
        left, right = st.columns(2)
        with left:
            st.subheader("From the documents (facts)")
            st.caption(sq["document_question"])
            render_rag(res["rag"])
        with right:
            st.subheader("From the database (calculation)")
            st.caption(sq["data_question"])
            render_sql(res["sql"], sq["data_question"])
        if res["summary"]:
            st.subheader("Combined summary")
            st.info(res["summary"])


# =========================== main page ===========================
st.title("📊 AI-Powered Data Analyst Copilot")
st.caption("Text-to-SQL + RAG + Business Intelligence on the Olist sales database")

question = st.text_input("Ask your business question:", key="question")
run = st.button("Analyze", type="primary") or st.session_state.pop("run_now", False)

if run:
    if not question.strip():
        st.warning("Please type a question first.")
    elif missing_llm_settings():
        st.error("The LLM is not configured. Add the missing settings to your .env file and restart the app.")
    else:
        with st.spinner("Analyzing..."):
            try:
                result = answer_question(question.strip())
            except Exception as e:                      # last safety net: never show a traceback to the user
                log_event(question, "APP", "", "-", "APP_ERROR", str(e)[:200])
                result = None
        if result is None:
            st.error("Something went wrong while answering. Please try rephrasing your question.")
        else:
            render(result)
