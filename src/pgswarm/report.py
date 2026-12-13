"""Deterministic report assembly: only verified claims appear as facts, no LLM involved."""

from pgswarm.roles import CodeResult, VerifiedClaim
from pgswarm.tools import SourceBook


def build_report(
    question: str, verified: list[VerifiedClaim], code: CodeResult | None, book: SourceBook
) -> str:
    ok = [v for v in verified if v.verdict == "supported"]
    rest = [v for v in verified if v.verdict != "supported"]
    out = [f"# {question}", "", "## Answer"]
    if ok:
        out += [f"- {v.claim.text} [{', '.join(v.claim.sources)}]" for v in ok]
    else:
        out.append("Insufficient verified evidence in the documentation.")
    if rest:
        out += ["", "## Not verified"]
        out += [f"- {v.claim.text} ({v.verdict}: {v.reason})" for v in rest]
    if code:
        status = "executed successfully" if code.result.ok else "FAILED in the sandbox"
        out += ["", f"## Code ({status})", "```sql", code.sql, "```"]
        if code.notes and code.result.ok:  # notes of a failing script are not trustworthy
            out.append(code.notes)
        out += ["", "Sandbox output:", "```", code.result.render(), "```"]
    cited = {s for v in ok for s in v.claim.sources}
    if cited:
        out += ["", "## Sources"]
        for sid, hit in book.items():
            if sid in cited:
                out.append(f"- [{sid}] {hit.citation}")
    return "\n".join(out)
