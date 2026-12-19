"""ScoutMinion coordinator.

For each source, the coordinator delegates one bounded extractor subagent
(delegation). Extractors may only call `fetch_listing`, and the approval
callback enforces the fetch allowlist (permissions). Extracted facts are
typed (structured output), scored deterministically against the saved
criteria profile, classified against the persistent seen-store (memory),
and written up as a ranked Markdown brief with run diagnostics.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any

from openminion import Agent, AgentOutputValidationError, subagent

from .anchors import apply_anchors
from .repair import repair_entry
from .schema import ListingEntry
from .scoring import SeenStore, load_criteria, score_entry
from .tools import fetch_listing, fetch_listing_text, is_allowed_source

PROJECT_ROOT = Path(__file__).resolve().parent.parent

EXTRACTOR_INSTRUCTIONS = (
    "You extract hackathon listing facts. Call fetch_listing exactly once with "
    "the source you are given, read the page text, and return the structured "
    "entry as a bare JSON object — no Markdown fences, no commentary — using "
    "exactly these keys: name, platform, url, deadline_iso, deadline_text, "
    "prize_usd, prize_text, entry_fee_usd, format, solo_allowed, "
    "live_presentation_required, judging_notes, summary. "
    "deadline_iso must be YYYY-MM-DD using the date printed on the page "
    "(convert the event's stated timezone date as-is; do not shift days). "
    "prize_usd is the TOTAL prize pool in USD as a plain number, or null when "
    "the prize is not stated in USD terms. entry_fee_usd is 0 when entry is "
    "free. live_presentation_required is true only when participants or "
    "finalists must present live, e.g. a demo day video call. If a fact is not "
    "on the page, leave it empty/unknown instead of guessing."
)


def approval_decision(tool_name: str, args: dict[str, Any], approval_id: str) -> bool:
    """Permissions: only allowlisted fetches may run; everything else denied."""
    if tool_name == "fetch_listing":
        return is_allowed_source(str(args.get("source", "")))
    return False


def write_brief(path: Path, today: date, criteria: dict, rows: list[dict]) -> None:
    lines = [
        f"# ScoutMinion brief — {today.isoformat()}",
        "",
        "Criteria profile: free entry, online, solo allowed, "
        f">= {criteria['min_days_to_deadline']} days to deadline; "
        "live presentation and traction-judging penalised.",
        "",
        "| # | Status | Event | Platform | Score | Verdict | Deadline | Prize |",
        "|---|--------|-------|----------|-------|---------|----------|-------|",
    ]
    for i, row in enumerate(rows, 1):
        e: ListingEntry = row["entry"]
        prize = f"${e.prize_usd:,.0f}" if e.prize_usd is not None else (e.prize_text or "—")
        lines.append(
            f"| {i} | {row['status'].upper()} | {e.name} | {e.platform} | "
            f"{row['scored']['score']} | {row['scored']['verdict']} | "
            f"{e.deadline_iso or e.deadline_text or '—'} | {prize} |"
        )
    for row in rows:
        e = row["entry"]
        lines += ["", f"## {e.name} ({row['status'].upper()}, score {row['scored']['score']})"]
        if e.summary:
            lines.append(f"\n{e.summary}")
        lines.append("\nReasons:")
        lines += [f"- {r}" for r in row["scored"]["reasons"]]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", help="Fixture names or allowlisted URLs")
    parser.add_argument("--criteria", default=str(PROJECT_ROOT / "data" / "criteria.json"))
    parser.add_argument("--state", default=str(PROJECT_ROOT / "data" / "state" / "seen.json"))
    parser.add_argument("--out", default=str(PROJECT_ROOT / "out"))
    parser.add_argument("--today", default="", help="Override today's date (YYYY-MM-DD)")
    args = parser.parse_args()

    today = date.fromisoformat(args.today) if args.today else date.today()
    criteria = load_criteria(Path(args.criteria))
    store = SeenStore(Path(args.state))

    rows: list[dict] = []
    failures: list[str] = []
    for source in args.sources:
        # A FRESH coordinator per source: reusing one parent across subagent
        # runs makes later runs deflect into the runtime's "task conditions"
        # refusal (see README findings). Delegation still happens per source.
        with Agent(name="coordinator", agent_id=None) as coordinator:
            extractor = subagent(
                coordinator,
                name="extractor",
                instructions=EXTRACTOR_INSTRUCTIONS,
                tools=[fetch_listing],
                output_type=ListingEntry,
                timeout_seconds=240,
            )
            extraction = "strict"
            entry = None
            # Bounded retry: the runtime intermittently deflects a subagent
            # run into a "task conditions" refusal (a validation error whose
            # raw text is prose, not JSON). One retry in a FRESH session —
            # plus the repair layer — absorbs it; anything beyond is reported.
            for attempt in (1, 2):
                try:
                    result = extractor.run(
                        f"Extract the listing facts from this source: {source}",
                        approval_callback=approval_decision,
                        session_id=f"extract-{Path(source).stem}-{attempt}",
                    )
                    entry = result.output
                    extraction = "strict" if attempt == 1 else "strict-retry"
                    break
                except AgentOutputValidationError as exc:
                    repaired = repair_entry(exc.raw_text or "")
                    if repaired is not None:
                        entry = repaired
                        extraction = "repaired" if attempt == 1 else "repaired-retry"
                        break
                    if attempt == 2:
                        failures.append(
                            f"{source}: AgentOutputValidationError (repair+retry failed)"
                        )
                        dump = Path(args.out) / "failures" / f"{Path(source).stem}.raw.txt"
                        dump.parent.mkdir(parents=True, exist_ok=True)
                        dump.write_text(exc.raw_text or "", encoding="utf-8")
                except Exception as exc:  # diagnostics: record and continue
                    failures.append(f"{source}: {type(exc).__name__}: {exc}")
                    break
            if entry is None:
                continue
            # Fact anchors: fill deadline/prize from the raw page when the
            # model left them empty or gateway-anonymised (see anchors.py).
            patched: list[str] = []
            try:
                patched = apply_anchors(entry, fetch_listing_text(source))
            except Exception:
                patched = []
            if patched:
                extraction += "+anchored:" + ",".join(patched)
            status = store.classify(entry)
            scored = score_entry(entry, criteria, today)
            rows.append(
                {"entry": entry, "status": status, "scored": scored, "extraction": extraction}
            )
            store.remember(entry, today)
            print(f"[scout] {status:7s} score={scored['score']:3d} verdict={scored['verdict']:5s} via={extraction:8s} {entry.name}")

    rows.sort(key=lambda r: r["scored"]["score"], reverse=True)
    store.save()
    brief_path = Path(args.out) / f"brief-{today.isoformat()}.md"
    write_brief(brief_path, today, criteria, rows)

    diagnostics = {
        "date": today.isoformat(),
        "sources": args.sources,
        "extracted": len(rows),
        "failures": failures,
        "strict": sum(1 for r in rows if r["extraction"].startswith("strict")),
        "repaired": sum(1 for r in rows if r["extraction"].startswith("repaired")),
        "retried": sum(1 for r in rows if "retry" in r["extraction"]),
        "anchored": sum(1 for r in rows if "+anchored" in r["extraction"]),
        "new": sum(1 for r in rows if r["status"] == "new"),
        "changed": sum(1 for r in rows if r["status"] == "changed"),
        "seen": sum(1 for r in rows if r["status"] == "seen"),
        "brief": str(brief_path),
        "building_blocks": [
            "execution", "models (custom OpenAI-compatible)", "tools (fetch_listing)",
            "permissions (allowlist approval callback)", "delegation (subagent extractors)",
            "structured output (ListingEntry)", "memory (seen-store)", "diagnostics (this report)",
        ],
    }
    print(json.dumps(diagnostics, indent=1, ensure_ascii=False))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
