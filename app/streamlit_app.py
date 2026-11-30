import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # project root, so "app" imports work

import streamlit as st
from app import memory, chat_history
from app.agent import chat
from app.db import conn
from app.retriever import Retriever

st.set_page_config(page_title="Acme Assistant", page_icon="🏢")

@st.cache_resource
def get_retriever():
    return Retriever()

retriever = get_retriever()

# Local demo password login; credentials must be provisioned in the terminal.
from app.auth import authenticate
with st.sidebar:
    st.header("🏢 Acme Assistant")
    if not st.session_state.get('employee'):
        st.caption("Demo login. Set a password first using python -m scripts.setup_demo_login")
        with st.form('login'):
            email=st.text_input('Work email')
            password=st.text_input('Password',type='password')
            submitted=st.form_submit_button('Sign in')
        if submitted:
            user=authenticate(email,password)
            if user:
                st.session_state.employee=user
                st.rerun()
            else: st.error('Login failed. Check credentials or wait before retrying.')
        st.stop()
    emp=st.session_state.employee
    if st.button('Sign out'):
        for key in list(st.session_state.keys()): del st.session_state[key]
        st.rerun()
    st.caption('Demo authentication; not enterprise SSO.')
    st.caption(f"{emp['title']} · {emp['department']} · {emp['location']}")
    from app.config import MODEL, PROVIDER, USE_MCP_POLICY
    st.caption(f"Provider: `{PROVIDER}` · Model: `{MODEL}`")
    st.caption(f"Policy search: `{'MCP' if USE_MCP_POLICY else retriever.backend}`")

    st.subheader("Saved preferences")
    st.caption("Conversation history and saved preferences are stored separately.")
    if st.button("Clear conversation history"):
        chat_history.clear(emp["id"])
        st.session_state.msgs=[]
        st.session_state.last_trace=None
        st.rerun()
    st.caption("Saved conversation and preferences are sent to the model for context. Demo data only.")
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
    st.session_state.uid, st.session_state.msgs = emp["id"], chat_history.load_messages(emp["id"])
    st.session_state.pending_action = None
    st.session_state.last_trace = None

st.title("Ask about policies, leave, expenses, IT")
for m in st.session_state.msgs:
    st.chat_message(m["role"]).write(m["content"])

if prompt := st.chat_input("Ask me anything about working at Acme"):
    st.chat_message("user").write(prompt)
    try:
        with st.spinner("Thinking..."):
            started = time.monotonic()
            answer, info = chat(emp, chat_history.model_context(emp["id"]), prompt, retriever)
            st.session_state.last_trace = {"duration_ms": round((time.monotonic()-started)*1000), "tools": [t["tool"] for t in info.get("tools", [])], "flags": info.get("flags", []), "status": info.get("blocked", "answered")}
    except Exception as e:
        answer = "Sorry, I could not answer right now. Please try again."
        info = {"blocked":"model_error"}
        st.error(f"The model call failed: {type(e).__name__}. Check your provider settings in the README.")
    chat_history.save_turn(emp, prompt, answer, info)
    st.session_state.msgs = chat_history.load_messages(emp["id"])
    st.chat_message("assistant").write(answer)
    if len(info.get("models_used", [])) > 1 or (info.get("models_used") and info["models_used"][0] != MODEL):
        st.caption("Response generated with an alternate available model.")
    if info.get("tools"):
        st.caption("Tools used: " + ", ".join(t["tool"] for t in info["tools"]))
    if info.get("evidence"):
        with st.expander("Retrieved evidence"):
            for source in info["evidence"]:
                st.json(source)
    if info.get("flags") or info.get("input_pii"):
        st.caption("⚠️ Guardrail flags: " + ", ".join(info.get("flags", []) + info.get("input_pii", [])))


st.divider()
st.subheader("Leave and IT actions (demo)")
st.caption("Create a draft here; nothing is submitted until you confirm. The demo stores requests in local SQLite.")
from app.workflows import run_leave_graph, draft_action, confirm_action, company_today
leave_tab, ticket_tab = st.tabs(["Leave request", "IT ticket"])
with leave_tab:
    with st.form("leave_draft"):
        leave_type = st.selectbox("Leave type", ["Annual", "Sick", "Casual"])
        start = st.date_input("Start date", min_value=company_today())
        end = st.date_input("End date", min_value=company_today())
        draft_leave = st.form_submit_button("Check and prepare leave request")
    if draft_leave:
        try:
            payload = {"leave_type": leave_type, "start": start.isoformat(), "end": end.isoformat()}
            check = run_leave_graph(emp['id'], **payload)
            st.json(check)
            if check.get('eligible'):
                token = draft_action(emp['id'], 'leave', payload)
                st.session_state.pending_action = {'token':token, 'kind':'leave', 'details':payload, 'review':check['review']}
            else: st.warning("This request did not pass the preliminary checks.")
        except Exception as e: st.error(f"Cannot prepare draft: {e}")
with ticket_tab:
    with st.form("ticket_draft"):
        title = st.text_input("Describe the issue briefly", max_chars=160)
        draft_ticket = st.form_submit_button("Prepare IT ticket")
    if draft_ticket:
        try:
            payload = {'title': title.strip()}
            token = draft_action(emp['id'], 'ticket', payload)
            st.session_state.pending_action = {'token':token, 'kind':'ticket', 'details':payload}
        except Exception as e: st.error(f"Cannot prepare draft: {e}")

pending = st.session_state.get('pending_action')
if pending:
    st.info("Review this draft before submitting:")
    st.json(pending['details'])
    if pending.get('review'): st.caption(pending['review'])
    yes, no = st.columns(2)
    if yes.button("Confirm and submit", key="confirm_action"):
        try:
            result = confirm_action(emp['id'], pending['token'])
            st.session_state.pending_action = None
            st.success(f"Demo {result['kind']} submitted. Reference: {result['id']}.")
        except Exception as e: st.error(f"Could not submit: {e}")
    if no.button("Cancel draft", key="cancel_action"):
        st.session_state.pending_action = None
        st.rerun()

st.divider()
with st.expander("Evaluation and last trace"):
    st.caption("Demo checks use the selected employee. No model call is made.")
    if st.session_state.get('last_trace'): st.json(st.session_state.last_trace)
    if st.button("Run offline evaluation"):
        from app.evaluation import evaluate
        result=evaluate(emp,retriever)
        st.write(f"{result['passed']} / {result['total']} checks passed · {result['elapsed_ms']} ms")
        st.dataframe(result['checks'], hide_index=True)

st.divider()
from app.approvals import manager_inbox, decide, notifications
with st.expander('Notifications'):
    notes=notifications(emp['id'])
    if not notes: st.caption('No notifications.')
    for n in notes: st.write(n['message'])
if emp['role']=='manager':
    with st.expander('Manager approval inbox', expanded=True):
        requests=manager_inbox(emp['id'])
        if not requests: st.caption('No pending requests from direct reports.')
        for req in requests:
            st.write(f"#{req['id']} · {req['name']} · {req['leave_type']} · {req['start_date']} to {req['end_date']}")
            c1,c2=st.columns(2)
            for col,label in ((c1,'Approved'),(c2,'Rejected')):
                if col.button(label, key=f"decision_{req['id']}_{label}"):
                    try:
                        decide(emp['id'],req['id'],label)
                        st.rerun()
                    except ValueError as e: st.error(str(e))

with st.expander('RAG retrieval evaluation'):
    st.caption('30 annotated policy questions. Hit@4 checks whether the expected section appears in the top four. Scores depend on the configured retriever; no live answer-quality test is included.')
    if st.button('Run retrieval comparison'):
        from app.rag_eval import retrieval_eval
        baseline=retrieval_eval(retriever,'keyword'); improved=retrieval_eval(retriever,'hybrid')
        st.write(f"Keyword: {baseline['hits']}/{baseline['total']} · Hybrid: {improved['hits']}/{improved['total']} · Backend: {retriever.backend}")
        if retriever.backend=='keyword': st.warning('Vector search unavailable; hybrid uses the same keyword results.')
        st.dataframe(improved['rows'],hide_index=True)

with st.expander('Evaluate a generated policy answer'):
    import json
    from app.config import BASE_DIR
    from app.rag_eval import judge_answer
    with open(os.path.join(BASE_DIR,'evaluation','policy_golden.json'),encoding='utf-8') as f: cases=json.load(f)
    case=st.selectbox('Golden question',cases,format_func=lambda c:c['question'])
    st.caption('Makes live Groq calls and may use quota. The judge is an estimate; review evidence manually.')
    if st.button('Generate and judge one answer'):
        try:
            ans, meta=chat(emp,[],case['question'],retriever)
            evidence=meta.get('evidence',[])
            st.write(ans)
            citation_match=case['expected_doc'].casefold() in ans.casefold() and case['expected_section'].casefold() in ans.casefold()
            st.write('Expected citation explicitly present:',citation_match)
            if evidence:
                st.json(judge_answer(case['question'],ans,evidence))
            else: st.warning('No evidence retrieved; groundedness was not judged.')
        except Exception as e: st.error(f'Evaluation unavailable: {type(e).__name__}. Check model access and quota.')
