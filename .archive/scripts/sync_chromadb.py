#!/usr/bin/env python3
import os, glob, hashlib
from chromadb import PersistentClient

CHROMA_DIR = os.getenv("CHROMA_DIR", os.path.expanduser("~/.jarvis/memoria"))
KB_DIRS = [
    os.getenv("KB_DIR_1", os.path.expanduser("~/.openclaw/workspace/shared-memory")),
    os.getenv("KB_DIR_2", os.path.expanduser("~/.openclaw/workspace/data")),
]
LAUDOS_DIR = os.getenv("LAUDOS_DIR", os.path.expanduser("~/.openclaw/workspace/laudos"))


def md_files(root):
    if not os.path.isdir(root):
        return []
    return glob.glob(os.path.join(root, "**", "*.md"), recursive=True)


def file_id(path):
    return hashlib.sha1(path.encode()).hexdigest()


def upsert_collection(col, files):
    docs, ids, metas = [], [], []
    for f in files:
        try:
            txt = open(f, "r", encoding="utf-8").read()
        except Exception:
            continue
        if not txt.strip():
            continue
        ids.append(file_id(f))
        docs.append(txt[:20000])
        metas.append({"path": f})
    if ids:
        col.upsert(ids=ids, documents=docs, metadatas=metas)


def main():
    client = PersistentClient(path=CHROMA_DIR)
    kb = client.get_or_create_collection("knowledge_base")
    la = client.get_or_create_collection("health_laudos")

    kb_files = []
    for d in KB_DIRS:
        kb_files.extend(md_files(d))
    la_files = md_files(LAUDOS_DIR)

    upsert_collection(kb, sorted(set(kb_files)))
    upsert_collection(la, sorted(set(la_files)))

    print(f"CHROMA_DIR={CHROMA_DIR}")
    print(f"knowledge_base_files={len(set(kb_files))}")
    print(f"health_laudos_files={len(set(la_files))}")


if __name__ == "__main__":
    main()
