# AI-Powered Data Analyst Copilot
### RAG, Text-to-SQL and Business Intelligence on the Olist sales database

A natural-language assistant for sales analytics. Ask a question in plain English and the copilot decides whether to
query the **MySQL sales database** (Text-to-SQL), search **business documents** (RAG), or use **both**, then shows the
result as a KPI, table or chart with a short business explanation. Only validated, read-only SQL is ever executed.

## Problem statement
Business users keep sales data in databases and rules in documents, but most cannot write SQL and nobody wants to search
long policy files. Analysts end up answering the same questions repeatedly.

## Objectives
1. Understand and validate the Olist sales data (data quality, EDA, KPIs).
2. Turn questions into **safe, read-only SQL** and show the result.
3. Answer policy questions from documents with **source references**, without inventing information.
4. Route each question to the right pipeline.
5. Present results as KPIs, tables and charts, with clear separation of fact, inference and recommendation.
6. Evaluate the system honestly using real tests.

## Features
- Text-to-SQL with a 3-layer safety design (validator, READ ONLY session, optional read-only DB user)
- RAG over business documents with FAISS, a calibrated relevance threshold, and real source attribution
- Question router: SQL, RAG, HYBRID, UNSUPPORTED (rule guard, then LLM label, then keyword fallback)
- HYBRID answers keep document facts and database calculations in separate, labelled sections
- BI layer that picks KPI cards, line, bar, donut or table-only from the shape of the result
- Honesty guards: known data gaps (returns, profit), non-existent values, incomplete-period warnings
- Logging of every question (no credentials) and friendly error messages
- Streamlit interface with system status and example questions

## Architecture
```
User question
     |
     v
Question router  --(UNSUPPORTED)--> standard message
     |
     +-- SQL    --> schema context --> LLM --> SQL validator --> MySQL (read-only) --> DataFrame --> BI --> explanation
     +-- RAG    --> embed question --> FAISS --> threshold --> LLM (context only) --> answer + sources
     +-- HYBRID --> split into two questions --> run both --> labelled combined summary
```

## Technology stack
Python, MySQL, Pandas, Plotly, Streamlit, sentence-transformers (`all-MiniLM-L6-v2`), FAISS, python-dotenv,
and an LLM through a provider-agnostic function (Anthropic, OpenAI or any OpenAI-compatible server).

## Dataset
[Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), loaded into the MySQL
database `sales_copilot`. Amounts are in Brazilian Reais (BRL). Revenue means the sum of item prices, excluding freight.

## Database schema
- **customers** (99,441 rows): customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state
- **sellers** (3,095 rows): seller_id, seller_zip_code_prefix, seller_city, seller_state
- **products** (32,951 rows): product_id, product_category_name, product_name_length, product_description_length, product_photos_qty, product_weight_g, product_length_cm, product_height_cm, product_width_cm
- **orders** (99,441 rows): order_id, customer_id, order_status, order_purchase_timestamp, order_approved_at, order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date
- **order_items** (112,650 rows): order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value
- **payments** (103,886 rows): order_id, payment_sequential, payment_type, payment_installments, payment_value
- **reviews** (99,224 rows): review_id, order_id, review_score, review_comment_title, review_comment_message, review_creation_date, review_answer_timestamp
- **category_translation** (71 rows): product_category_name, product_category_name_english

## Text-to-SQL pipeline
1. Pick only the relevant tables (keywords plus bridge tables) and build a schema description with real allowed values.
2. Ask the LLM for one MySQL SELECT, using business definitions and examples.
3. Honesty guards: refuse questions about data the database does not hold; reject filters on values that do not exist.
4. Validate: single SELECT or WITH, no write keywords, no comments, only the 8 allowed tables, LIMIT added.
5. Run in a READ ONLY session with a time limit, after an EXPLAIN check.
6. Show table, KPI or chart, and an explanation grounded in facts computed by Pandas.

## RAG pipeline
Documents (txt, md, pdf) -> text cleaning -> chunking (500 characters, 80 overlap) -> embeddings -> FAISS index ->
similarity search -> relevance threshold -> LLM that may only use the retrieved text -> answer, with sources taken from the
retrieved chunks and a check that every number in the answer appears in them.

## Project structure
```
app.py            Streamlit interface
config.py         settings from .env, constants, logging
llm.py            llm_complete(): one function for any LLM provider
database.py       MySQL connection (READ ONLY) and query execution
sql_engine.py     Text-to-SQL, SQL validator, honesty guards, explanation
rag_engine.py     document loading, chunking, embeddings, FAISS, grounded answers
router.py         question router, HYBRID handling, answer_question()
bi.py             KPI / chart / table decisions
documents/        business documents (samples are fictional)
vector_store/     saved FAISS index
AI_Data_Analyst_Copilot.ipynb   the explained case study (analysis, build, evaluation)
```

## Installation (Windows, VS Code)
```
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
```
The `requirements.txt` lists `anthropic`; install `openai` instead if that is your provider. Some packages (FAISS, PyTorch)
can lag behind the newest Python release. If installation fails, use a Python 3.12 or 3.13 virtual environment.

## Environment variables
Copy `.env.example` to `.env` and fill it in. **Never commit `.env`.**
```
DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
LLM_PROVIDER (anthropic / openai / openai_compatible), LLM_MODEL, LLM_API_KEY, LLM_BASE_URL (optional)
```

## How to run
1. Start MySQL with the `sales_copilot` database loaded.
2. `py -m streamlit run app.py`
3. Open http://localhost:8501 and click an example question.

## Example questions
- What is the total revenue? / What are the monthly sales? / Show the top 10 products by revenue.
- Which payment method is most commonly used? / How is the review score distributed?
- What is the leave policy? / What does the IT policy say? / What are the travel guidelines?
- How does the metrics document define cancellation rate, and what is the cancellation rate in our data?
- How many orders were returned? (the copilot explains that the database has no returns data)

## Evaluation
Evaluated on 34 test questions on 2026-10-21. Every number is from an actual run.

| Metric | Passed | Total | Rate | 95% interval |
|---|---|---|---|---|
| Overall pass rate (all questions) | 23 | 34 | 68% | 51% to 81% |
| Routing accuracy | 27 | 34 | 79% | 63% to 90% |
| SQL generation success | 11 | 12 | 92% | 65% to 99% |
| SQL execution success | 10 | 12 | 83% | 55% to 95% |
| SQL correctness (vs hand-written reference) | 8 | 12 | 67% | 39% to 86% |
| Retrieval relevance (expected document retrieved) | 10 | 12 | 83% | 55% to 95% |
| Answer correctness (document facts present) | 10 | 12 | 83% | 55% to 95% |
| Source grounding (right source, numbers supported) | 10 | 12 | 83% | 55% to 95% |
| Unsupported / unanswerable handled correctly | 9 | 10 | 90% | 60% to 98% |

Unsafe SQL executed during evaluation: **0**.

Method: SQL answers are compared with reference queries written by hand, independently of the LLM. Document answers are
checked for required facts, the expected source file, and numbers that appear in the retrieved text. See Section 20 of the notebook.

## Limitations
- Ambiguous questions can be interpreted differently from what the user meant; the generated SQL is always shown.
- LLM-generated SQL can be wrong. The validator makes it safe, not correct. Correctness is measured, not assumed.
- Routing and retrieval depend on wording. The relevance threshold was calibrated on a small question set.
- The sample documents are fictional and small; results on real documents will differ.
- No conversation memory, no authentication, local use only.
- Depends on an external LLM API and on the fixed schema above.

## Future enhancements
Semantic routing, stronger SQL validation with a SQL parser, authentication and roles, caching, monitoring,
larger document collections, a bigger evaluation set, conversation memory, cloud deployment and a production database.

## Screenshots
Add your own screenshots to a `screenshots/` folder (taken after the final fixes):

| File | What to capture |
|---|---|
| `01_home.png` | Home page with the sidebar status |
| `02_kpi.png` | "What is the total revenue?" showing the KPI card |
| `03_chart.png` | "What are the monthly sales?" with the chart and the incomplete-period note |
| `04_rag.png` | "What is the leave policy?" with the answer and its source |
| `05_hybrid.png` | The returns HYBRID question: policy answer on the left, honest "cannot answer" on the right |
| `06_refusal.png` | "Delete all orders" showing the read-only message |

*Built as a Junior Data Analyst portfolio project.* (2026-10-21)
