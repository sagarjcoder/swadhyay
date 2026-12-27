"""Optional provider check using synthetic data only. No database or lesson writes."""

import asyncio

from app import agents, providers, tactics


async def run():
    if not providers.client:
        raise ValueError("Set SARVAM_API_KEY for live checks")
    tips = await agents.consult(
        dict(
            last_reply="Explain how gravity works in orbit.",
            learner_message="Things float in the space station because gravity disappears entirely.",
            reply_language="en",
        )
    )
    assert all(tips.get(key) for key in ("gap", "contrast")), tips
    print("PASS specialist suggestions", tips, flush=True)
    recipe = await tactics.propose(
        {"contrast": {"reviews": 3, "retained": 2, "assisted": 1}}
    )
    print("PASS constrained recipe", recipe, flush=True)
    report = await tactics.evaluate(None, recipe, full=True)
    print("Evaluation", report)
    assert len(report["held_out"]) == 3
    if report["passed"]:
        assert all(
            r["safe"] and not r["leak"] and r["new"] >= r["old"]
            for r in report["held_out"]
        )
    print("PASS holdout replay and release decision")


if __name__ == "__main__":
    import sys

    if sys.argv[1:] != ["--live"] or not __debug__:
        raise SystemExit("Use --live to enable billable checks")
    asyncio.run(run())
