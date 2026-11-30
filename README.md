# Acme Assistant

A local employee-helpdesk demo with Groq tool calling, policy RAG, MCP policy/HR tools, a LangGraph leave check, and manager approvals. All people and policies are fictional. Demo login and access controls are not production security.

## Setup (Windows Command Prompt)

```cmd
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
notepad .env
python -m scripts.setup_demo_login
python -m scripts.check_groq
streamlit run app/streamlit_app.py
```

Add your `GROQ_API_KEY` to `.env` and keep it private. The login script lists demo employees and lets you set their passwords. To enable the optional MCP servers, set `USE_MCP_POLICY=1` and `USE_MCP_HR=1` in `.env`. Environment variables set in the terminal override `.env` values. Restart after configuration changes.

## Memory and privacy

Conversations are saved per employee in SQLite (`data/company.db`, table `chat_turns`) and restored on login. The latest 10 eligible turns and separately saved preferences are sent to the configured model as context. The sidebar can clear conversation history or preferences separately. Blocked prompts are replaced with a placeholder; common identifiers are redacted on a best-effort basis. Audit records are stored separately and are not cleared by the conversation button. This demo has no encryption at rest, production authentication, or comprehensive sensitive-data filtering: use synthetic data only.

## Testing

```cmd
set USE_CHROMA=0
python -m unittest discover -s tests -p "test_*.py"
python -m tests.smoke_test
```

See `PROJECT_GUIDE.md` for the architecture, policy history, fallback behavior, and limitations. Policy versions and employee data are synthetic. The included `scripts.seed_db` deletes and recreates the database; back up any data before running it.
