# QuerySense AI SQL Analyst: Complete Learning Roadmap

Your goal should be to understand how every part of your project works, why you used each technology, and how data flows from the user's question to the final answer. You should eventually be able to explain and modify the project without relying on AI-generated explanations.

Your repository, [QuerySense AI SQL Analyst](https://github.com/Yash-Padme/QuerySense-AI-SQL-Analyst?utm_source=chatgpt.com), is an AI-powered analytics application that converts natural-language questions into SQL queries, executes them against a database, and returns useful insights. It also includes query optimization, charts, authentication, and conversation history.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub



## 1. First, understand what you built

Imagine a business manager asks:

> Show me the top 5 products by revenue.

Without QuerySense, the manager might need to know SQL or ask a developer to retrieve the data. Your application aims to let the manager ask the question in plain English.

1\. User asks a question

"Show me the top 5 products by revenue"

2\. Frontend: Next.js

Collects the question and sends an API request

3\. Backend: FastAPI

Receives the request and invokes the AI analyst

4\. AI agent: LangChain + Groq

Uses the database schema and tools to determine what to do

5\. SQL database

Executes the validated query and returns rows

6\. Results returned to the user

Answer, SQL, data table and chart-ready output

This is the high-level flow. Authentication, chat history, schema visualization, and query optimization support this main process.

## 2. Your technology stack, in simple language

| Technology           | What it does in your project                                            |
| -------------------- | ----------------------------------------------------------------------- |
| React                | Builds interactive user interface components                            |
| Next.js 14           | Provides the frontend application structure and routing                 |
| TypeScript           | Adds type checking to JavaScript                                        |
| Axios                | Sends HTTP requests from frontend to backend                            |
| Python               | Implements backend and AI logic                                         |
| FastAPI              | Exposes API endpoints for the frontend                                  |
| Uvicorn              | Runs the FastAPI application                                            |
| LangChain            | Connects the language model to prompts, tools, and conversation history |
| Groq + Llama 3.3 70B | Provides the language model used for analysis and tool selection        |
| SQLAlchemy           | Helps connect to and inspect the database                               |
| SQLite               | Stores the example business data and persistent chat history            |
| Clerk                | Handles user authentication                                             |
| Docker Compose       | Runs and coordinates application services                               |
| GitHub Actions       | Automates CI checks and builds                                          |

These technologies are identified in the project's [README and architecture](https://github.com/Yash-Padme/QuerySense-AI-SQL-Analyst?utm_source=chatgpt.com).&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub



Important: Do not try to learn all these technologies at once. Learn them in the order in which they appear in the application's request flow.

## 3. Learn the project in 8 phases

Follow these phases in order. Do not move to the next phase until you can explain the current phase in your own words.

## Phase 1: Project overview and setup

Start here

Estimated time: 1 day

Goal: Understand what the application does and run it locally.

Learn:

- What frontend, backend, API, and database mean.
- How the project folders are organized.
- How to configure environment variables and dependencies.
- How to run both servers and open the application.

Read these files first:

1. `README.md`
2. `FULLSTACK_SETUP.md`
3. `docker-compose.yml`
4. `backend/app/main.py`

Practice: Start the project and ask it a simple question, such as "List all tables in the database."

Move on when: You can start the application without blindly copying commands and explain what each server does.

## Phase 2: Frontend fundamentals

Estimated time: 2 days

Goal: Understand how the user interface works.

Learn:

- React components, props, and state.
- `useState` and `useEffect`.
- TypeScript interfaces and types.
- Event handling and asynchronous requests.
- Axios and the `async/await` pattern.

Read in this order:

1. `frontend/src/app/page.tsx`
2. `frontend/src/app/layout.tsx`
3. `frontend/src/components/ChatInterface.tsx`
4. `frontend/src/components/ChatMessage.tsx`
5. `frontend/src/lib/analysisService.ts`
6. `frontend/src/lib/api.ts`
7. `frontend/src/lib/types.ts`

Practice: Trace what happens when you type a question and click Send. Find the function that handles the click and the function that calls the API.

Move on when: You can explain how a user action changes React state and triggers a backend request.

## Phase 3: Backend and REST APIs

Estimated time: 2 days

Goal: Understand how the frontend communicates with Python.

Learn:

- FastAPI routes and request handlers.
- HTTP methods: GET, POST, DELETE.
- JSON requests and responses.
- Request validation, status codes, and exceptions.
- CORS and environment variables.

Read in this order:

1. `backend/app/main.py`
2. `backend/app/api/router.py`
3. `backend/app/api/endpoints.py`
4. `frontend/src/lib/analysisService.ts`

Focus on these endpoints:

| Endpoint                                      | Purpose                  |
| --------------------------------------------- | ------------------------ |
| `POST /api/v1/analyst/chat`                   | Submit a question        |
| `GET /api/v1/analyst/schema`                  | Retrieve database schema |
| `GET /api/v1/analyst/history`                 | Retrieve chat sessions   |
| `DELETE /api/v1/analyst/history/{session_id}` | Delete a chat session    |

Practice: Open `http://localhost:8000/docs` and test the available endpoints.

Move on when: You can trace a request from Axios to a FastAPI handler and back to the frontend.

## Phase 4: SQL and database design

Estimated time: 2 days

Goal: Understand the actual data the AI analyzes.

Learn:

- Tables, rows, columns, primary keys, and foreign keys.
- `SELECT`, `WHERE`, `JOIN`, `GROUP BY`, and `ORDER BY`.
- Aggregations such as `SUM`, `COUNT`, and `AVG`.
- Database connections and schema introspection.

Read in this order:

1. `backend/app/database/connection.py`
2. `backend/app/database/schema_viewer.py`
3. `backend/app/database/seed_db.py`
4. `data/company.db`

Your demo database includes these business entities:

Customers

customer_id · customer details

Orders

order_id · customer_id · order details

Order Items

order_id · product_id · quantity

Products

product_id · category · price

Conceptual relationships. Verify exact columns and foreign keys in the database.

Practice: Write SQL queries yourself before asking the AI to answer equivalent business questions.

Move on when: You can explain how the database tables relate and manually solve basic revenue and customer queries.

## Phase 5: LLMs, prompts, and the AI agent

Estimated time: 3 days

Goal: Understand the core intelligence of your project.

Learn:

- What an LLM is and how API-based inference works.
- System prompts and prompt templates.
- The difference between an LLM and an AI agent.
- Tool calling and the ReAct pattern.
- How schema information helps generate SQL.

Read in this order:

1. `backend/app/agent/prompts.py`
2. `backend/app/agent/analyst.py`
3. `backend/app/agent/memory.py`
4. `backend/app/tools/` files

Your project uses LangChain to orchestrate the agent and Groq to access Llama 3.3 70B.

For example, the agent may need to:

1. Inspect available tables.
2. Retrieve the relevant table schema.
3. Generate a SQL query.
4. Execute it using an appropriate tool.
5. Interpret the returned rows and formulate an answer.

The agent chooses tools based on the question and its available context. The exact sequence depends on the request.

Practice: Ask a question, inspect the generated SQL, and identify which tools the agent used.

Move on when: You can explain why the agent needs tools instead of simply asking the model to guess the answer.

## Phase 6: SQL safety and query optimization

Estimated time: 2 days

Goal: Understand how the application limits risky queries and analyzes performance.

Learn:

- Read-only SQL policies and validation.
- SQL injection risks and why generated queries must be checked.
- Query execution plans and indexes.
- SQLite's `EXPLAIN QUERY PLAN`.
- Why an LLM-generated query can be syntactically valid but logically wrong.

Read:

- `backend/app/agent/prompts.py`
- `backend/app/tools/optimizer.py`
- The SQL toolkit setup in `backend/app/agent/analyst.py`

Practice: Try asking for an `UPDATE` or `DROP TABLE` operation and check whether it is rejected. Test valid and invalid SELECT queries too.

Critical point: A prompt saying "only use SELECT" is not a complete security boundary. A robust implementation should enforce read-only access at the database connection or permission level and validate SQL before execution. Verify which protections your code actually implements.

Move on when: You can describe how validation, database permissions, and execution-plan analysis differ.

## Phase 7: Authentication, memory, and charts

Estimated time: 2 days

Goal: Understand the features that make the application usable across sessions.

Learn:

- Authentication versus authorization.
- User and session identifiers.
- In-memory conversation context versus persistent storage.
- Database CRUD operations.
- How query results become chart specifications.

Read:

- `frontend/src/components/LoginModal.tsx`
- `frontend/src/components/Sidebar.tsx`
- `backend/app/agent/memory.py`
- `backend/app/database/chat_history_db.py`
- `backend/app/tools/chart_generator.py`

Practice: Log in, ask follow-up questions, open a previous session, and inspect how the chart specification is generated.

Move on when: You can explain where conversational context lives and how chat history is retrieved.

Security detail: Verify that the backend validates the authenticated identity and enforces ownership of each session. Passing a user's email in a request is not, by itself, secure authentication.

## Phase 8: Testing, Docker, and deployment

Estimated time: 2 days

Goal: Understand how the application is tested and run outside your development environment.

Learn:

- Unit tests versus integration tests.
- FastAPI's `TestClient`.
- Docker images and containers.
- Docker Compose service configuration.
- Environment variables and CI workflows.

Read:

1. `tests/test_main.py`
2. `backend/Dockerfile`
3. `frontend/Dockerfile`
4. `docker-compose.yml`
5. `.github/workflows/ci.yml`
6. `render.yaml`

Practice: Run the tests, build the containers, and inspect the GitHub Actions workflow.

Move on when: You can explain how your application is tested, configured, and deployed.

The time estimates are a suggested schedule, not a requirement. Spend more time on SQL, backend APIs, and agent orchestration because these are central to understanding this project.

## 4. The most important concept: trace one complete request

After Phase 3, begin tracing a single question through the actual code. This is the most effective way to connect all the files.

Suppose the user enters: "What are the top 5 customers by total order value?"

1. Frontend event

   `ChatInterface.tsx` handles the Send action and calls the service layer.
2. HTTP request

   `analysisService.ts` uses Axios to send a JSON request to the FastAPI chat endpoint.
3. API handler

   `endpoints.py` receives the question and relevant session information.
4. Agent execution

   `analyst.py` invokes the LangChain agent with its prompt, model, tools, and conversation context.
5. Database inspection and SQL

   The agent can retrieve schema information, formulate a query, validate it, and call the query tool.
6. Result processing

   The returned rows are used to formulate the response. The agent may also request chart configuration or performance analysis when appropriate.
7. Response rendering

   FastAPI returns the result, and the frontend renders the response in the conversation interface.

This request flow follows the architecture documented in your repository.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub

+1



## 5. Your first practical session

Start with this checklist. Do not start by reading every line of code.

### Phase 1 checklist

0 of 8 complete

Open the GitHub repository and read the README

Understand the features and architecture.

Clone the project and inspect its folders

Identify frontend, backend, database, tests, and deployment files.

Set up the environment and run both servers

Use the project's setup guide and configured environment variables.

Open the application in the browser

Confirm that the UI loads and the backend is reachable.

Ask a simple database question

Try listing tables or counting customers.

Open the FastAPI Swagger page

Visit http\://localhost:8000/docs and inspect the endpoints.

Trace the Send button in the frontend code

Follow the handler to analysisService.ts.

Find the matching FastAPI endpoint

Trace the request to endpoints.py and the agent invocation.

## 6. How I recommend we study this together

Use a one-phase-at-a-time approach. For each phase, we will:

1. Explain the required concepts from beginner level.
2. Open the relevant project files and understand the actual code.
3. Explain important functions and code blocks line by line.
4. Trace how those files interact with other parts of the application.
5. Perform a small hands-on exercise.
6. Review questions you may be asked in a software engineering interview.

We should begin with Phase 1: Project overview and setup, then move to the frontend, backend, SQL, and AI agent in sequence.

One important rule: we will distinguish what the README claims from what the implementation actually does. That matters particularly for security, session isolation, and agent behavior.