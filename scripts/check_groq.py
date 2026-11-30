"""Check Groq configuration. Run: python -m scripts.check_groq"""
import sys
from app.config import MODEL, PROVIDER

def main():
    if PROVIDER != 'groq':
        print('Set LLM_PROVIDER=groq before running this check.')
        return 1
    try:
        from groq import Groq
        with Groq(timeout=30, max_retries=0) as client:
            print(f'Testing Groq model: {MODEL}')
            response = client.chat.completions.create(model=MODEL, messages=[{'role': 'user', 'content': 'Say hello.'}], max_completion_tokens=256)
            print('OK:', response.choices[0].message.content)
        return 0
    except Exception as exc:
        print(f'FAILED: {type(exc).__name__}: {exc}')
        return 1

if __name__ == '__main__':
    sys.exit(main())
