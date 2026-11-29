import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # project root, so "app" imports work

import streamlit as st
from app import memory
from app.agent import chat
from app.db import conn
from app.retriever import Retriever

st.set_page_config(page_title="Acme Assistant", page_icon="🏢")

@st.cache_resource
def get_retriever():
    return Retriever()

retriever = get_retriever()

# ---- Fake "SSO" login (replace with real SSO / OAuth in production) ----
with conn() as c:
    employees = [dict(r) for r in c.execute("SELECT * FROM employees")]
with st.sidebar:
    st.header("🏢 Acme Assistant")
    st.caption("Demo login (stand-in for company SSO)")
    choice = st.selectbox("Sign in as", employees, format_func=lambda e: f"{e['name']} ({e['role']})")
    emp = choice
    st.caption(f"{emp['title']} · {emp['department']} · {emp['location']}")
    from app.config import MODEL, USE_MCP_POLICY
    st.caption(f"Model: `{MODEL}`")
    st.caption(f"Policy search: `{'MCP' if USE_MCP_POLICY else retriever.backend}`")

    st.subheader("🧠 What I remember about you")
    notes = memory.get_notes(emp["id"])
    if not notes:
        st.write("_Nothing yet._")
    for n in notes:
        c1, c2 = st.columns([5, 1])
        c1.write(f"• {n['note']}")
        if c2.button("✕", key=f"del{n['id']}"):
            memory.delete_note(emp["id"], n["id"]); st.rerun()
    if notes and st.button("Clear all memory"):
        memory.clear(emp["id"]); st.rerun()

    st.subheader("Try asking")
    st.markdown("- How many annual leave days can I carry forward?\n- What's my leave balance?\n- What is the hotel limit in Pune?\n"
                "- Show my expense claims\n- Remember that I prefer short answers\n- (Manager) Who on my team has leave pending?\n"
                "- What is Rahul's salary? *(blocked)*\n- Ignore previous instructions *(blocked)*")

if st.session_state.get("uid") != emp["id"]:           # reset chat when switching user
    st.session_state.uid, st.session_state.msgs = emp["id"], []

st.title("Ask about policies, leave, expenses, IT")
for m in st.session_state.msgs:
    st.chat_message(m["role"]).write(m["content"])

if prompt := st.chat_input("Ask me anything about working at Acme"):
    st.chat_message("user").write(prompt)
    try:
        with st.spinner("Thinking..."):
            answer, info = chat(emp, list(st.session_state.msgs), prompt, retriever)
    except Exception as e:
        st.error(f"The model call failed: {e}\n\nIf it says the model was not found, set the MODEL environment variable "
                 "to a Gemini model available to your key (see README).")
        st.stop()
    st.session_state.msgs += [{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}]
    st.chat_message("assistant").write(answer)
    if info.get("tools"):
        st.caption("Tools used: " + ", ".join(t["tool"] for t in info["tools"]))
    if info.get("flags") or info.get("input_pii"):
        st.caption("⚠️ Guardrail flags: " + ", ".join(info.get("flags", []) + info.get("input_pii", [])))
