#!/usr/bin/env python3
"""Project S-EVOLVE: Verified Knowledge Bank（検証済み補題・反例バンク）。

検証を通過した補題（verified_lemmas.jsonl）と、Python/Lean で棄却された偽の主張・反例
（counterexamples.jsonl）を永続化し、次回以降の探索プロンプトへ関連度順に自動注入する。
"""
import hashlib
import json
import re
import time
from pathlib import Path

DEFAULT_BANK_DIR = Path(__file__).resolve().parent / "bank"


def _tokens(text):
    """日本語・英語・数式記号をゆるくトークン化（2-gram + 単語）。"""
    s = re.sub(r"\s+", " ", (text or "").lower()).strip()
    words = set(re.findall(r"[a-z0-9_]+|[一-龥ぁ-んァ-ヶー]{2,}", s))
    compact = re.sub(r"\s+", "", s)
    bigrams = {compact[i : i + 2] for i in range(max(0, len(compact) - 1))}
    return words | bigrams


def _fingerprint(text):
    norm = re.sub(r"\s+", " ", (text or "").strip().lower())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]


KNOWN_DOMAINS = {"math", "finance", "general"}


def _match_domain(row, domain):
    if not domain or domain == "all":
        return True
    d = domain.lower()
    tags = {str(t).lower() for t in (row.get("tags") or [])}
    if d in tags:
        return True
    if d == "math" and not (tags & (KNOWN_DOMAINS - {"math"})):
        return True
    return False


class KnowledgeBank:
    def __init__(self, bank_dir=None):
        self.dir = Path(bank_dir) if bank_dir else DEFAULT_BANK_DIR
        self.dir.mkdir(parents=True, exist_ok=True)
        self.lemmas_path = self.dir / "verified_lemmas.jsonl"
        self.ce_path = self.dir / "counterexamples.jsonl"

    def _load(self, path):
        if not path.exists():
            return []
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return rows

    def _append_unique(self, path, rec, key_text):
        fp = _fingerprint(key_text)
        existing = self._load(path)
        if any(r.get("fp") == fp for r in existing):
            return False, fp
        rec = dict(rec, fp=fp, time=time.strftime("%F %T"))
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return True, fp

    def add_lemma(self, problem, claim, proof_summary, verifier="python", tags=None, condition=""):
        return self._append_unique(
            self.lemmas_path,
            {
                "problem": problem,
                "claim": claim.strip(),
                "proof_summary": proof_summary.strip()[:2000],
                "verifier": verifier,
                "condition": (condition or "").strip()[:400],
                "tags": tags or [],
            },
            f"{problem}::{claim}",
        )

    def add_counterexample(self, problem, false_claim, detail, tags=None, condition=""):
        return self._append_unique(
            self.ce_path,
            {
                "problem": problem,
                "false_claim": false_claim.strip()[:800],
                "detail": detail.strip()[:1200],
                "condition": (condition or "").strip()[:400],
                "tags": tags or [],
            },
            f"{problem}::{detail[:200]}",
        )

    def _rank(self, rows, query, fields, top_k):
        if not rows or top_k <= 0:
            return []
        qt = _tokens(query)
        scored = []
        for r in rows:
            blob = " ".join(str(r.get(f, "")) for f in fields)
            rt = _tokens(blob)
            overlap = len(qt & rt)
            if overlap > 0:
                score = overlap / (len(qt) ** 0.5 + 1.0)
                scored.append((score, r))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [r for _, r in scored[:top_k]]

    def retrieve(self, query, top_lemmas=3, top_counterexamples=4, domain=None):
        lemma_rows = [r for r in self._load(self.lemmas_path) if _match_domain(r, domain)]
        ce_rows = [r for r in self._load(self.ce_path) if _match_domain(r, domain)]
        lemmas = self._rank(
            lemma_rows,
            query,
            ("problem", "claim", "proof_summary", "tags"),
            top_lemmas,
        )
        ces = self._rank(
            ce_rows,
            query,
            ("problem", "false_claim", "detail", "tags"),
            top_counterexamples,
        )
        return lemmas, ces

    def format_prompt_context(self, query, top_lemmas=3, top_counterexamples=4, domain=None):
        lemmas, ces = self.retrieve(query, top_lemmas, top_counterexamples, domain=domain)
        if not lemmas and not ces:
            return ""
        parts = ["【過去の検証済み知見（自動想起・同じ失敗を繰り返さないこと）】"]
        if lemmas:
            parts.append("■ 検証済みの正しい補題・事実:")
            for i, r in enumerate(lemmas, 1):
                parts.append(f"  {i}. [{r.get('problem')}] {r.get('claim')}")
        if ces:
            parts.append("■ 過去の反例・棄却記録（前提条件が一致する場合のみ棄却し、条件を外した変形案は誤棄却しないこと）:")
            for i, r in enumerate(ces, 1):
                parts.append(f"  {i}. [{r.get('problem')}] {r.get('false_claim')} -> 反例: {r.get('detail')[:600]}")
        return "\n".join(parts)

    def add_verified_artifact(
        self,
        problem: str,
        claim: str,
        evidence_type: str,
        source_path: str,
        artifact_hash: str,
        condition: str = "",
        version: str = "v1",
        supersedes: str = "",
        replay_cmd: str = "",
        is_counterexample: bool = False,
        tags=None,
    ):
        """Option C deterministic external index entry with provenance & conflict tracking."""
        rec = {
            "problem": problem,
            "claim" if not is_counterexample else "false_claim": claim.strip()[:1200],
            "condition": (condition or "").strip()[:400],
            "version": version,
            "supersedes": supersedes,
            "evidence_type": evidence_type,
            "source_path": source_path,
            "artifact_hash": artifact_hash,
            "replay_cmd": replay_cmd,
            "tags": tags or [],
        }
        target = self.ce_path if is_counterexample else self.lemmas_path
        return self._append_unique(target, rec, f"{problem}::{version}::{artifact_hash}::{claim[:120]}")

