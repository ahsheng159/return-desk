"""小型客服檢索練習。preview 是記憶體預演，chroma 才會使用向量庫。"""
from pathlib import Path
from collections import Counter
import hashlib
import json
import math
import os
import re

ROOT = Path(__file__).resolve().parent
POLICY = ROOT / "data/policies.json"
CASES = ROOT / "eval/cases.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def tokens(text):
    clean = re.sub(r"[^\w]", "", text.lower())
    return Counter(clean[i:i+2] for i in range(len(clean)-1))


def expand(text, version):
    if version == "after" and any(t in text for t in ("退刷", "刷退")):
        return text + " 信用卡退款入帳時間"
    return text


class Search:
    def __init__(self, backend):
        self.docs = read(POLICY)
        self.backend = backend
        counts = [tokens(d["title"]+" "+d["body"]) for d in self.docs]
        df = Counter(t for c in counts for t in c)
        self.idf = {t: 1+math.log((1+len(counts))/(1+df[t])) for t in sorted(df)}
        self.vectors = [self.vector(c) for c in counts]
        if backend == "chroma":
            import chromadb
            db = chromadb.PersistentClient(path=os.getenv("RETURNDESK_CHROMA") or str(ROOT/".chroma"))
            self.db = db.get_or_create_collection(
                name="policy_"+hashlib.sha256(POLICY.read_bytes()).hexdigest()[:12],
                embedding_function=None, metadata={"hnsw:space":"cosine"})
            self.db.upsert(ids=[d["id"] for d in self.docs],
                           documents=[d["body"] for d in self.docs],
                           embeddings=self.vectors)
        elif backend != "preview":
            raise ValueError("backend must be preview or chroma")

    def vector(self, counts):
        raw = [counts[t]*idf for t, idf in self.idf.items()]
        norm = math.sqrt(sum(x*x for x in raw)) or 1
        return [x/norm for x in raw]

    def answer(self, question, version):
        query = expand(question, version)
        v = self.vector(tokens(query))
        if not any(v):
            return {"answer":"查無適用條款，請轉人工。","source":None,"query":query}
        if self.backend == "chroma":
            result = self.db.query(query_embeddings=[v], n_results=1,
                                   include=["documents","distances"])
            source = result["ids"][0][0]
            body = result["documents"][0][0]
            score = 1-result["distances"][0][0]
        else:
            scores = [sum(x*y for x,y in zip(v,row)) for row in self.vectors]
            score = max(scores)
            doc = self.docs[scores.index(score)]
            source, body = doc["id"], doc["body"]
        return {"answer":body, "source":source, "query":query, "score":round(score,4)}


def evaluate(search, version):
    rows = []
    for case in read(CASES):
        result = search.answer(case["question"], version)
        ok = result["source"] == case["source"] and all(
            word in result["answer"] for word in case["must"])
        rows.append({"id":case["id"], "question":case["question"],
                     "expected_source":case["source"], **result, "pass":ok})
    hits = sum(row["pass"] for row in rows)
    return {"backend":search.backend,"version":version,
            "method":"extractive FAQ, top-1 source + all required phrases",
            "data_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in (POLICY,CASES)},
            "correct":hits,"total":len(rows),"accuracy":hits/len(rows),"rows":rows}


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--backend", choices=["preview","chroma"], default="preview")
    p.add_argument("--version", choices=["before","after"], default="before")
    p.add_argument("--question")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    search = Search(args.backend)
    if args.question:
        print(json.dumps(search.answer(args.question,args.version),ensure_ascii=False,indent=2))
    else:
        report = evaluate(search,args.version)
        for row in report["rows"]:
            print(row["id"],"OK" if row["pass"] else "FAIL",row["source"],"expected",row["expected_source"])
        print(args.backend,args.version,report["correct"],"/",report["total"],f"{report['accuracy']:.0%}")
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
