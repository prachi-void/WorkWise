"""List available models and test MODEL. Run: python -m scripts.check_gemini"""
import sys
import time
from app.config import MODEL
from app.llm import make_client

def main():
    try:
        client = make_client()
        models = []
        for model in client.models.list():
            if "generateContent" in (getattr(model, "supported_actions", None) or []):
                models.append(model.name.removeprefix("models/"))
        print("Models available for generateContent:")
        for name in models:
            print("  ", name)
        if not models:
            print("No compatible models returned; check the key, API and account access.")
        print(f"\nTesting MODEL={MODEL} ...")
        start = time.time()
        response = client.models.generate_content(model=MODEL, contents="Reply with the single word: ready")
        print(f"OK in {time.time()-start:.1f}s: {(response.text or '').strip()}")
        return 0
    except Exception as exc:
        print(f"FAILED: {type(exc).__name__}: {str(exc)[:300]}")
        print("Set MODEL to an actual model listed above, then restart Streamlit.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
