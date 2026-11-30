"""Groq function-calling backend; authorization stays in the existing tools."""
import json
import time
import re
from . import guardrails
from .config import MODEL, LLM_TIMEOUT_S, TOTAL_DEADLINE_S, ENABLE_WEB_SEARCH
from .db import audit
from .tools import TOOL_SCHEMAS, run_tool
from .model_fallback import create_with_fallback, ModelsUnavailable, model_list


def run_groq(employee, history, verdict, retriever, prompt):
    from groq import Groq, APIError, APIConnectionError, APITimeoutError
    eid = employee['id']
    ctx = {'employee': employee, 'retriever': retriever, 'used_sources': False, 'web_calls': 0}
    schemas = [{'type': 'function', 'function': {'name': t['name'], 'description': t['description'],
                'parameters': t['input_schema']}} for t in TOOL_SCHEMAS if t['name'] != 'search_web' or ENABLE_WEB_SEARCH]
    allowed = {t['function']['name'] for t in schemas}
    messages = [{'role': 'system', 'content': prompt}]
    messages += [{'role': 'assistant' if m['role'] == 'assistant' else 'user',
                  'content': m['content']} for m in history]
    messages.append({'role': 'user', 'content': verdict.text})
    tool_log = []
    models = model_list()
    models_used = []
    deadline = time.monotonic() + TOTAL_DEADLINE_S
    try:
        with Groq(timeout=LLM_TIMEOUT_S, max_retries=0) as client:
            for step in range(6):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return 'The request took too long. Please try again.', {'blocked': 'timeout'}
                options = {'model': MODEL, 'messages': messages, 'max_completion_tokens': 2048,
                           'timeout': min(LLM_TIMEOUT_S, remaining)}
                if step < 5:
                    options['tools'] = schemas
                    options['tool_choice'] = 'auto'
                response, selected_model, attempted = create_with_fallback(client, options, deadline, models)
                models = [selected_model] + [m for m in models if m != selected_model and m not in attempted]
                if selected_model not in models_used: models_used.append(selected_model)
                message = response.choices[0].message
                calls = message.tool_calls or []
                if not calls:
                    answer = (message.content or '').strip() or "Sorry, I couldn't produce an answer. Please rephrase."
                    answer, flags = guardrails.check_output(answer, ctx['used_sources'])
                    audit(eid, 'answer', {'q': verdict.text, 'tools': tool_log, 'flags': flags + verdict.pii})
                    return answer, {'tools': tool_log, 'flags': flags, 'input_pii': verdict.pii, 'evidence': ctx.get('evidence', []), 'models_used': models_used}
                messages.append(message.model_dump(exclude_none=True))
                for call in calls:
                    name = call.function.name
                    args = {}
                    try:
                        args = json.loads(call.function.arguments or '{}')
                        if not isinstance(args, dict) or name not in allowed:
                            raise ValueError('Invalid tool call')
                        if name == 'search_policies':
                            from .retriever import rewrite_followup
                            args['query'] = rewrite_followup(args.get('query',''), history)
                        out = run_tool(name, args, ctx)
                    except (ValueError, TypeError):
                        out = json.dumps({'error': 'Invalid tool call.'})
                    tool_log.append({'tool': name, 'args': args if isinstance(args, dict) else {}})
                    messages.append({'role': 'tool', 'tool_call_id': call.id,
                                     'content': '<tool_data>' + str(out) + '</tool_data>'})
    except ModelsUnavailable as exc:
        # Narrow, evidence-only fallback for the user's hotel-points scenario.
        if re.search(r'\b(hotel|hotels|stay)\b', verdict.text, re.I) and re.search(r'\b(points|rewards|loyalty)\b', verdict.text, re.I):
            try:
                hits=retriever.search('Business Travel Policy Hotels Booking', k=10)
                relevant=[h for h in hits if h.get('doc')=='Business Travel Policy' and h.get('section') in ('Hotels','Booking')]
                sections={h['section'] for h in relevant}
                if sections=={'Hotels','Booking'}:
                    evidence='\n\n'.join(f"**{h['section']}**: {h['text']} (version {h.get('version','unknown')})" for h in relevant)
                    answer=("The assistant is temporarily busy, so I can only show the company policy I found. "
                            "I cannot verify a company points program, your balance, approved hotels, or live availability. "
                            "Please contact the travel desk and share your travel dates and points-program details.\n\n"+evidence)
                    audit(eid,'answer',{'tools':[{'tool':'search_policies'}],'flags':['model_unavailable']})
                    return answer, {'tools':[{'tool':'search_policies','args':{}}], 'evidence':relevant, 'flags':['model_unavailable'], 'input_pii':verdict.pii}
            except Exception:
                pass
        audit(eid, 'model_unavailable', {'provider':'groq','reason':'quota_or_service','attempted_models':exc.attempted})
        hint = f' Please try again in about {exc.retry_after} seconds.' if exc.retry_after else ' Please try again later.'
        return ("I'm sorry, the assistant is temporarily busy and couldn't answer." + hint + " You can also contact HR or the travel desk for help.",
                {'blocked':'rate_limit','attempted_models':exc.attempted})
    except (APIConnectionError, APITimeoutError, TimeoutError):
        return 'Could not reach Groq in time. Check the connection and try again.', {'blocked': 'timeout'}
    except APIError as exc:
        status = getattr(exc, 'status_code', None)
        audit(eid, 'model_unavailable', {'provider': 'groq', 'status': status})
        if status == 429:
            return 'Groq rate limit reached. Wait and try again, or choose a model with available quota.', {'blocked': 'rate_limit'}
        if status in (401, 403):
            return 'Groq rejected the API key or access. Check GROQ_API_KEY and model access.', {'blocked': 'auth'}
        return f'Groq request failed (HTTP {status}). Check the model and account access.', {'blocked': 'model_error'}
    return 'The assistant reached its tool-call limit. Please rephrase.', {'blocked': 'tool_limit'}
