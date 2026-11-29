"""Policy search. Uses ChromaDB (vector search) with a keyword fallback."""
import re, glob, os
from .config import POLICY_DIR, CHROMA_DIR

STOP = set("the a an of to in on for and or is are be do does can i my me how what when where who with at by it this that".split())

def load_chunks():
    chunks = []
    for path in sorted(glob.glob(os.path.join(POLICY_DIR, "*.md"))):
        text = open(path, encoding="utf-8").read()
        title = text.splitlines()[0].lstrip("# ").strip()
        m = re.search(r"Last updated:\s*([\d-]+)", text)
        updated = m.group(1) if m else "unknown"
        for i, part in enumerate(re.split(r"\n(?=## )", text)[1:]):
            heading = part.splitlines()[0].lstrip("# ").strip()
            chunks.append({"id": f"{os.path.basename(path)}::{i}", "text": part.strip(),
                           "doc": title, "section": heading, "updated": updated})
    return chunks

def _tok(s):
    return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP]

class Retriever:
    def __init__(self):
        self.chunks = load_chunks()
        self.col, self.backend = None, "keyword"
        if os.getenv("USE_CHROMA", "1") == "1":
            try:
                import chromadb
                client = chromadb.PersistentClient(path=CHROMA_DIR)
                col = client.get_or_create_collection("policies")
                if col.count() != len(self.chunks):          # (re)index when docs change
                    client.delete_collection("policies")
                    col = client.create_collection("policies")
                    col.add(ids=[c["id"] for c in self.chunks],
                            documents=[c["text"] for c in self.chunks],
                            metadatas=[{k: c[k] for k in ("doc", "section", "updated")} for c in self.chunks])
                self.col, self.backend = col, "chroma"
            except Exception as e:
                print(f"[retriever] ChromaDB unavailable ({e}); using keyword search")

    def search(self, query: str, k: int = 4):
        if self.col:
            r = self.col.query(query_texts=[query], n_results=k)
            return [{"doc": m["doc"], "section": m["section"], "updated": m["updated"], "text": d}
                    for d, m in zip(r["documents"][0], r["metadatas"][0])]
        q = set(_tok(query))
        scored = []
        for c in self.chunks:
            words = _tok(c["doc"] + " " + c["section"] + " " + c["text"])
            head = set(_tok(c["doc"] + " " + c["section"]))
            score = sum(1 for w in words if w in q) + 3 * len(q & head)
            if score:
                scored.append((score, c))
        scored.sort(key=lambda x: -x[0])
        return [{k_: c[k_] for k_ in ("doc", "section", "updated", "text")} for _, c in scored[:k]]
