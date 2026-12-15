# 🤖 AI-Powered Data Analyst Copilot
### RAG • Text-to-SQL • Business Intelligence | Olist E-Commerce Analytics

An AI-powered analytics assistant that allows users to ask business questions in natural language and receive answers from structured databases and unstructured business documents.

The copilot intelligently routes questions to **Text-to-SQL, RAG, or HYBRID pipelines** and presents results as KPI cards, tables, charts, and business explanations.

Built with Python, MySQL, Streamlit, FAISS, and Large Language Models (LLMs).

---

## 📌 Project Overview

Business data is often scattered across databases and documents. Extracting insights requires SQL knowledge, while finding relevant information in lengthy policy documents can be time-consuming.

This project addresses that challenge by building an AI-powered assistant that can:

- Query structured sales data using natural language.
- Retrieve information from business documents.
- Combine database results and document knowledge.
- Generate interactive business visualizations.
- Provide source references for document-based answers.
- Prevent unsafe SQL execution through multiple validation layers.

## 🎯 Project Objectives

1. Explore and analyze the Olist sales dataset.
2. Convert natural-language questions into safe, read-only SQL.
3. Retrieve accurate answers from business documents using RAG.
4. Intelligently route questions to the appropriate pipeline.
5. Present results through KPIs, tables, and charts.
6. Separate facts, inferences, and recommendations.
7. Evaluate system performance using actual test results.

---

## ✨ Key Features

| Feature | Description |
|---|---|
| Text-to-SQL | Converts natural-language questions into SQL queries. |
| RAG | Retrieves answers from business documents using FAISS. |
| Hybrid Pipeline | Combines database analysis and document retrieval. |
| Intelligent Router | Routes SQL, RAG, HYBRID, and unsupported questions. |
| BI Visualization | Generates KPI cards, charts, and tables. |
| SQL Safety | Uses validation and read-only database execution. |
| Source Attribution | Provides references for document-based answers. |
| Honesty Guards | Handles missing data and unsupported questions. |
| Logging | Records questions without storing credentials. |
| Streamlit UI | Provides an interactive user interface. |

---

## 🏗️ System Architecture

```text
                 USER QUESTION
                       |
                       v
                QUESTION ROUTER
                       |
          +------------+------------+
          |            |            |
          v            v            v
         SQL          RAG         HYBRID
          |            |            |
          v            v            v
      Schema       Embeddings   Split Question
      Context          |        into Two Parts
          |            v            |
          v         FAISS       +---+---+
       LLM SQL      Search      |       |
          |            |        v       v
          v            v       SQL     RAG
      SQL Validator  Relevance  |       |
          |         Threshold  +---+---+
          v            |            |
      MySQL          LLM             |
    READ ONLY       Context          |
          |            |             |
          v            v             v
       DataFrame   Answer + Sources
          |            |
          +------------+
                |
                v
          BI VISUALIZATION
                |
                v
       BUSINESS EXPLANATION
```

### Question Routing

- **SQL:** Retrieves and calculates information from the MySQL database.
- **RAG:** Answers questions using retrieved business documents.
- **HYBRID:** Combines database calculations and document-based facts in separately labelled sections.
- **UNSUPPORTED:** Returns a standard response when a question cannot be supported.

---

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core development |
| MySQL | Structured database |
| Pandas | Data processing and analysis |
| Streamlit | Application interface |
| Plotly | Interactive visualizations |
| FAISS | Vector similarity search |
| Sentence Transformers | Text embeddings |
| LLM API | Natural-language understanding and generation |
| Python-dotenv | Environment configuration |
| VS Code | Development environment |
| Jupyter Notebook | Case study and evaluation |

**Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2`

**Vector Database:** FAISS

**LLM Providers:** Anthropic, OpenAI, and OpenAI-compatible servers.

---

## 📊 Dataset

**Dataset:** Olist Brazilian E-Commerce Public Dataset

**Source:** [Kaggle – Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)

**Database:** `sales_copilot`

**Currency:** Brazilian Real (BRL)

**Revenue Definition:** Sum of item prices, excluding freight.

### Database Schema

| Table | Rows | Description |
|---|---:|---|
| customers | 99,441 | Customer information |
| sellers | 3,095 | Seller information |
| products | 32,951 | Product details |
| orders | 99,441 | Order information |
| order_items | 112,650 | Products and item prices |
| payments | 103,886 | Payment details |
| reviews | 99,224 | Customer reviews |
| category_translation | 71 | Product category translations |

**Total: 8 database tables.**

---

## ⚙️ Text-to-SQL Pipeline

The Text-to-SQL engine converts natural-language questions into validated MySQL queries.

### Processing Steps

1. Identify relevant database tables and bridge tables.
2. Build schema context with valid database values.
3. Generate a MySQL SELECT query using an LLM.
4. Apply honesty guards to reject unsupported data requests.
5. Validate SQL syntax and permitted tables.
6. Allow only a single SELECT or WITH query.
7. Reject write operations and SQL comments.
8. Add a LIMIT where required.
9. Run an EXPLAIN check.
10. Execute queries in a READ ONLY session with a time limit.
11. Process results using Pandas.
12. Generate KPIs, tables, charts, and business explanations.

### SQL Safety Architecture

The system uses a three-layer safety design:

- SQL validator
- READ ONLY database session
- Optional read-only MySQL user

**Evaluation result:** Zero unsafe SQL executions.

---

## 📚 RAG Pipeline

The Retrieval-Augmented Generation system retrieves relevant information from business documents.

### Processing Workflow

```text
Business Documents
       |
       v
 Text Extraction
       |
       v
  Text Cleaning
       |
       v
    Chunking
       |
       v
   Embeddings
       |
       v
  FAISS Index
       |
       v
Similarity Search
       |
       v
Relevance Threshold
       |
       v
LLM with Retrieved Context
       |
       v
Answer + Source References
```

### RAG Configuration

| Component | Configuration |
|---|---|
| Supported files | TXT, MD, PDF |
| Chunk size | 500 characters |
| Chunk overlap | 80 characters |
| Embedding model | all-MiniLM-L6-v2 |
| Vector store | FAISS |
| Retrieval | Similarity search |
| Relevance | Calibrated threshold |
| Answer generation | Retrieved context only |

The system also checks that numerical values in generated answers are supported by retrieved document chunks.

---

## 📈 Business Intelligence Layer

The BI engine automatically selects an appropriate visualization based on query results.

Supported outputs:

- KPI cards
- Line charts
- Bar charts
- Donut charts
- Data tables

The system also generates short business explanations based on calculated results.

---

## 📁 Project Structure

```text
AI-Data-Analyst-Copilot
/
│
├── vector_store/
│
├── documents/
│
├── .env
├── .env.example
├── .gitignore
│
├── app.py
├── bi.py
├── config.py
├── database.py
├── llm.py
├── load_data.py
├── rag_engine.py
├── router.py
├── sql_engine.py
│
├── sales.sql
├── sales_copilot.sql
│
├── evaluation_results.csv
├── evaluation_summary.json
│
├── requirements.txt
└── AI_Data_Analyst_Copilot.ipynb
```

---

## 🚀 Installation & Setup

### 1. Clone the Repository

```bash
git clone https://github.com/AnalyticsByDeepi/AI-Data-Analyst-Copilot.git
cd AI-Data-Analyst-Copilot
```

### 2. Create a Virtual Environment

```bash
py -m venv .venv
```

### 3. Activate the Environment

```bash
.venv\Scripts\activate
```

### 4. Install Dependencies

```bash
py -m pip install -r requirements.txt
```

The requirements file includes the Anthropic provider. If using OpenAI, install the appropriate OpenAI package instead.

**Python compatibility:** FAISS and PyTorch may not support the newest Python releases immediately. If installation fails, use Python 3.12 or 3.13.

---

## 🔐 Environment Configuration

Create a `.env` file using `.env.example` as a reference.

Configure the following variables:

```env
DB_HOST=
DB_PORT=
DB_USER=
DB_PASSWORD=
DB_NAME=sales_copilot

LLM_PROVIDER=
LLM_MODEL=
LLM_API_KEY=
LLM_BASE_URL=
```

Supported LLM providers:

- `anthropic`
- `openai`
- `openai_compatible`

**Security:** Never upload `.env` or expose database credentials and API keys on GitHub.

---

## ▶️ Run the Application

1. Start MySQL.
2. Load the Olist dataset into the `sales_copilot` database.
3. Configure your `.env` file.
4. Activate the virtual environment.
5. Start Streamlit.

```bash
py -m streamlit run app.py
```

Open your browser:

**http://localhost:8501**

---

## 💬 Example Questions

### SQL – Sales Analytics

- What is the total revenue?
- What are the monthly sales?
- Show the top 10 products by revenue.
- Which payment method is most commonly used?
- How is the review score distributed?

### RAG – Document Intelligence

- What is the leave policy?
- What does the IT policy say?
- What are the travel guidelines?

### HYBRID – Combined Analysis

- How does the metrics document define cancellation rate, and what is the cancellation rate in our data?

### Unsupported Data Handling

- How many orders were returned?

The copilot explains that the database does not contain returns data rather than inventing an answer.

---

## 🧪 System Evaluation

The system was evaluated using **34 test questions on 21 October 2026**.

All reported values below are from actual evaluation runs.

| Evaluation Metric | Passed | Total | Success Rate |
|---|---:|---:|---:|
| Overall Pass Rate | 23 | 34 | 68% |
| Routing Accuracy | 27 | 34 | 79% |
| SQL Generation Success | 11 | 12 | 92% |
| SQL Execution Success | 10 | 12 | 83% |
| SQL Correctness | 8 | 12 | 67% |
| Retrieval Relevance | 10 | 12 | 83% |
| Answer Correctness | 10 | 12 | 83% |
| Source Grounding | 10 | 12 | 83% |
| Unsupported Question Handling | 9 | 10 | 90% |

### 95% Confidence Intervals

| Metric | 95% Interval |
|---|---|
| Overall Pass Rate | 51%–81% |
| Routing Accuracy | 63%–90% |
| SQL Generation | 65%–99% |
| SQL Execution | 55%–95% |
| SQL Correctness | 39%–86% |
| Retrieval Relevance | 55%–95% |
| Answer Correctness | 55%–95% |
| Source Grounding | 55%–95% |
| Unsupported Question Handling | 60%–98% |

<badge color="success">0 unsafe SQL executions</badge>

### Evaluation Methodology

- SQL answers were compared with independently written reference queries.
- Document answers were checked for required facts and expected source files.
- Numerical claims were checked against retrieved document content.
- Unsupported questions were tested for correct refusal behavior.

Detailed evaluation results are available in Section 20 of the Jupyter Notebook.

---

## ⚠️ Limitations

- Ambiguous questions may be interpreted differently from the user's intention.
- LLM-generated SQL can be incorrect even when it passes safety validation.
- Routing and retrieval depend on question wording.
- The relevance threshold was calibrated using a small question set.
- Sample business documents are fictional and limited in size.
- The system does not support conversation memory or authentication.
- The application is designed for local use.
- The system depends on an external LLM API and the defined database schema.

---

## 🔮 Future Enhancements

- Semantic question routing.
- Stronger SQL validation using a dedicated SQL parser.
- User authentication and role-based access.
- Query caching and monitoring.
- Support for larger document collections.
- Expanded evaluation datasets.
- Conversation memory.
- Cloud deployment.
- Production database integration.

---

## 🖼️ Application Screenshots

### 1. Home Page
![Home Page](Screenshots/01_home.png)

### 2. KPI Results
![KPI Results](Screenshots/02_kpi.png)

### 3. Sales Chart
![Sales Chart](Screenshots/03_chart.png)

### 4. RAG Response
![RAG Response](Screenshots/04_rag.png)

### 5. Hybrid Response
![Hybrid Response](Screenshots/05_hybrid.png)

### 6. SQL Safety
![SQL Safety](Screenshots/06_refuse.png)

## Application Explanation 

| Screenshot | Description |
|---|---|
| `01_home.png` | Home page with system status |
| `02_kpi.png` | Total revenue KPI result |
| `03_chart.png` | Monthly sales chart and incomplete-period warning |
| `04_rag.png` | Leave policy answer with source reference |
| `05_hybrid.png` | HYBRID returns question with separate answers |
| `06_refusal.png` | Read-only SQL refusal message |

---

## 👩‍💻 Author

**Deepika M**

Aspiring Data Analyst | Python | SQL | Power BI | Generative AI

---

## ⭐ Project Status

**<span style="color:green">Completed</span> — AI-Powered Data Analyst Copilot**

A portfolio project demonstrating practical skills in:

- Python and SQL
- MySQL Database Management
- Generative AI and RAG
- Text-to-SQL
- Streamlit Application Development
- Data Visualization using Plotly

**Project Evaluation Date:** 21 October 2026

**Built as:** Junior Data Analyst Portfolio Project
