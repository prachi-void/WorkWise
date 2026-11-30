# WorkWise Assistant

An employee helpdesk prototype for policy questions, leave, expenses, and IT support. It combines Groq tool calling, versioned policy retrieval, MCP tools, and a LangGraph leave-check workflow. Company policies and employee records are synthetic.

## Workflow

```mermaid
flowchart TD
    A[Employee signs in] --> B[Streamlit chat]
    B --> C[Input and access checks]
    C --> D[Groq tool-calling agent]
    D --> E[Policy search]
    D --> F[Employee data]
    D --> G[Leave eligibility]
    D --> H[Public web search]
    E --> I[Policy MCP or direct retriever]
    I --> J[ChromaDB and keyword search]
    F --> K[HR MCP or direct database tools]
    K --> L[SQLite]
    G --> M[LangGraph checks]
    M --> L
    J --> N[Tool results and evidence]
    K --> N
    M --> N
    H --> N
    N --> D
    D --> O[Response and sources]
    O --> B
```

Conversation history and saved preferences are stored in SQLite. The assistant sends recent eligible conversation turns and preference notes to the configured model for context. Leave requests and IT tickets are drafted and confirmed through separate interface forms; manager approvals update the demo database.

## Tech stack

| Component | Technology |
|---|---|
| Language and interface | Python, Streamlit |
| Model and orchestration | Groq API, tool calling, LangGraph |
| Tool integration | MCP over local stdio |
| Policy retrieval | ChromaDB, keyword search |
| Employee data and memory | SQLite |
| Testing and packaging | unittest, Docker, GitHub Actions |

## Run on Windows

1. Extract the project and open Command Prompt in the `acme-assistant` folder.
2. Set up the environment:

   ```cmd
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. For a new setup, create and edit the configuration file:

   ```cmd
   copy .env.example .env
   notepad .env
   ```

   Set `GROQ_API_KEY` to your Groq key. To use the optional MCP servers, set `USE_MCP_POLICY=1` and `USE_MCP_HR=1`. 

4. Create a password for a demo employee and start the app:

   ```cmd
   python -m scripts.setup_demo_login
   streamlit run app/streamlit_app.py
   ```

The login script displays the demo employee emails. Repeat it to set up other employees. The app uses a local demo database; `python -m scripts.seed_db` deletes and recreates that database, so back it up before running that command. For details, see `PROJECT_GUIDE.md`.
