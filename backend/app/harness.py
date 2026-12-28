"""One bounded lesson turn. Time and model decisions are explicit inputs."""

import re
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from . import coaching, controls, curriculum, insights, providers, tactics
from .languages import LESSON_TEXT, Language
from .lessons import CASES, CORRECT, choices, tr

Skill = Literal["force", "objects", "direction", "mass", "0", "1", "2", "3"]


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    course: UUID
    revision: int = Field(ge=0)
    request_id: UUID
    action: Literal[
        "answer",
        "hint",
        "reveal",
        "repeat",
        "correct",
        "settings",
        "reset",
        "review",
        "finish_review",
        "end",
        "resume",
        "focus",
        "forget",
        "clear_preferences",
        "dismiss_idea",
        "next",
    ]
    text: str = Field(default="", max_length=1200)
    idea_id: UUID | None = None
    self_rating: Literal["low", "medium", "high"] | None = None
    choice: int | None = Field(default=None, ge=0, le=2)
    language: Language | None = None
    approach: Literal["auto", "example", "numbers", "contrast", "formula"] | None = None
    mode: Literal["guide", "student"] | None = None
    level: Literal["starter", "regular", "advanced"] | None = None
    goal: str | None = Field(None, max_length=140)
    skill: Skill | None = None
    channel: Literal["text", "voice"] = "text"


def initial_case(profile):
    if profile["level"] == "advanced":
        return 3
    if profile["band"] == "under 13" or profile["level"] == "starter":
        return 1
    return 0


def fresh(plan, profile, mode="guide", *, introduction=True):
    guided = introduction and mode == "guide"
    level = profile["level"]
    lang = profile["language"]
    return dict(
        level=level,
        interests=profile.get("interests", ""),
        approach="auto",
        goal=profile["goal"],
        band=profile["band"],
        background=profile["background"],
        title=plan["title"],
        kind=plan["kind"],
        order=list(plan["skills"]),
        cards=plan["skills"],
        translations={lang: plan["skills"]},
        language=lang,
        mode=mode,
        skill=next(iter(plan["skills"])),
        case=initial_case(profile),
        placement=[],
        placing=True,
        diagnostic=guided,
        phase="welcome" if guided else "open",
        teach_after_checks=guided,
        support="",
        misses=0,
        simulated=False,
        ended=False,
        question="",
        turns=[],
        reason="start",
        strategy="numbers" if level == "advanced" else "example",
        stats={
            k: dict(
                level=None,
                due=None,
                stage=0,
                used=[],
                preferred=None,
                previous=None,
                proof=None,
                lapse=0,
                wins=0,
                needs_help=False,
                misses=0,
            )
            for k in plan["skills"]
        },
    )


def transfer_task(s):
    return (
        s["mode"] == "student"
        and s["phase"] == "open"
        and not s["simulated"]
        and (s["stats"][s["skill"]]["level"] or 0) >= 4
        and s["reason"] == "due"
    )


def opening(s):
    lang = s["language"]
    if lang in LESSON_TEXT:
        return LESSON_TEXT[lang]["Let's start with what you know."]
    if s["kind"] == "skills":
        return tr(
            lang,
            "You’re deciding when it’s worth writing a SKILL.md file instead of pasting a prompt. Let’s start with your own experience.|आप जानना चाहते हैं कि सीधे प्रॉम्प्ट देने की जगह SKILL.md फ़ाइल कब काम आती है। पहले आपका अनुभव समझते हैं।|Aap samajhna chahte hain ki direct prompt ki jagah SKILL.md kab kaam aati hai. Pehle aapka experience samajhte hain.",
        )
    if s["kind"] == "physics":
        return tr(
            lang,
            "Let’s work out what Newton’s third law means in everyday life. We can start wherever you are.|आइए, रोज़मर्रा के उदाहरणों से न्यूटन का तीसरा नियम समझें। शुरुआत वहीं से करेंगे जहाँ आप हैं।|Chaliye, roz ke examples se Newton ka third law samajhte hain. Aap jahan hain wahin se shuru karenge.",
        )
    title = s["title"].strip(" ?।.")
    if lang == "hi":
        return f"चलिए, इस विषय को साथ में समझते हैं। आपका विषय है “{title}”। पहले देखते हैं कि कहाँ से शुरू करें।"
    if lang == "mix":
        return f"Chaliye, “{title}” ko saath samajhte hain. Pehle dekhte hain ki kahan se shuru karein."
    return f"Let’s explore “{title}” together. I’d like to pick a starting point that fits you."


def starting_question(s):
    lang = s["language"]
    if lang in LESSON_TEXT:
        return LESSON_TEXT[lang]["What do you already know about this topic?"]
    if s["kind"] == "skills":
        return tr(
            lang,
            "How do you use prompts today, and what have you heard about skills so far?|आप अभी प्रॉम्प्ट कैसे इस्तेमाल करते हैं और स्किल के बारे में अब तक क्या सुना है?|Abhi aap prompts kaise use karte hain, aur skills ke baare mein kya suna hai?",
        )
    return tr(
        lang,
        "What do you already know about it, even if it’s just a hunch?|इस बारे में आप पहले से क्या जानते हैं, भले ही वह सिर्फ़ एक अंदाज़ा हो?|Iske baare mein aap pehle se kya jaante hain, chahe sirf ek andaaza ho?",
    )


def briefing(s):
    return tr(
        s["language"],
        "I’ll ask a few short questions, one at a time, so we can skip what you already know.|मैं एक-एक करके कुछ छोटे सवाल पूछूँगा ताकि जो आपको आता है, उसे दोहराना न पड़े।|Main ek-ek karke kuch chhote sawaal poochunga taaki jo aapko aata hai use repeat na karein.",
    )


def placement_summary(s):
    lang = s["language"]
    title = lambda k: tr(lang, s["cards"][k]["title"])
    strong = [
        title(row["skill"])
        for row in s["placement"]
        if row["result"] == "correct" and not row["help"]
    ]
    n = len(strong)
    total = len(s["placement"])
    skill = title(s["skill"])
    joiner = {"hi": " और ", "en": " and ", "mix": " aur "}.get(lang, ", ")
    known = joiner.join(strong[:2])
    if not n:
        summary = tr(
            lang,
            "Here’s the key idea to practice.|अभ्यास के लिए एक ज़रूरी बात है।|Practice ke liye ek zaroori baat hai.",
        )
    elif n == total == len(s["order"]):
        summary = tr(
            lang,
            "You explained all four ideas independently. Let’s try a new situation.|आपने चारों बातें बिना मदद समझाईं। अब एक नई स्थिति देखते हैं।|Aapne chaaron ideas khud samjhaye. Ab ek nayi situation dekhte hain.",
        )
    else:
        summary = tr(
            lang,
            f"You explained {known} in your own words.|आपने {known} अपने शब्दों में समझाया।|Aapne {known} apne shabdon mein samjhaya.",
        )
    if 0 < n < len(s["order"]):
        summary += " " + tr(
            lang,
            f"Let’s work on {skill} next.|अब {skill} पर काम करते हैं।|Ab {skill} par kaam karte hain.",
        )
    progress = tr(
        lang,
        f"{n} of {total} explained independently.|{total} में से {n} बिना मदद समझाए।|{total} mein se {n} khud samjhaye.",
    )
    if deferred := len(s.get("skipped", [])):
        progress += " " + tr(
            lang,
            f"{deferred} left to check.|अभी {deferred} की जाँच बाकी है।|Abhi {deferred} check karna baaki hai.",
        )
    return summary, progress


def base_question(s):
    t = lambda msg: tr(s["language"], msg)
    if s["phase"] == "welcome":
        return starting_question(s)
    card = s["cards"][s["skill"]]
    q = t(card["options"][s["case"]] if card["options"] else card["probe"])
    if transfer_task(s):
        concept = t(s["cards"][s["skill"]]["title"])
        return t(
            f"Teach me about {concept}. Can you invent a new edge case and explain why the usual intuition might be wrong?|"
            f"मुझे {concept} समझाओ। क्या तुम एक नया असामान्य उदाहरण बनाकर बता सकते हो कि पहली सोच ग़लत क्यों हो सकती है?|"
            f"Mujhe {concept} samjhao. Ek naya edge case lekar bataoge ki pehli intuition galat kyun ho sakti hai?"
        )
    if s["phase"] == "explain":
        return t("What makes you think so?|तुम्हें ऐसा क्यों लगता है?|Aisa kyun lagta hai?")
    if s["phase"] == "probe":
        if s["kind"] != "physics":
            return t(s["cards"][s["skill"]]["probe"])
        return t(
            {
                "force": "What does a change in speed tell us about mass as well as force?|चाल में बदलाव बल के साथ द्रव्यमान के बारे में क्या बताता है?|Speed ka change force aur mass ke baare mein kya batata hai?",
                "mass": "What happens to F / m if we halve m?|m आधा हो तो F / m कैसे बदलेगा?|Agar m half ho toh F / m ka kya hoga?",
                "objects": "Which object receives the first push, and which receives the other?|पहला धक्का किस पर और दूसरा किस पर लगता है?|Pehla push kis par aur doosra kis par hai?",
                "direction": "If the first push points right, where does the returning push point?|पहला धक्का दाईं ओर है तो जवाबी धक्का किस ओर है?|Pehla push right hai toh doosra kis taraf hai?",
            }[s["skill"]]
        )
    return q


def public_stats(stats):
    # Keep task comparison text and internal intervention markers out of the library.
    result = {}
    for key, record in stats.items():
        row = {
            k: v
            for k, v in record.items()
            if k not in ("recent_tasks", "needs_example", "example_shown", "ideas")
        }
        for field in ("proof", "last"):
            if row.get(field):
                row[field] = {
                    k: v for k, v in row[field].items() if k not in ("task", "question")
                }
        result[key] = row
    return result


def view(s, style=None):
    item = s["cards"][s["skill"]]
    lang = s["language"]
    result = {
        k: v
        for k, v in s.items()
        if k
        not in (
            "undo",
            "turns",
            "cards",
            "translations",
            "paused",
            "starting_point",
            "teach_after_checks",
            "diagnostic",
            "_prompt_version",
            "suggestions",
            "style_change",
            "preferences_change",
            "reply_style",
        )
    }
    result.update(
        opening=opening(s) if s["phase"] == "welcome" and not s.get("agent") else None,
        question=s["question"] or base_question(s),
        turns=[
            {k: v for k, v in t.items() if k not in ("task", "_finding")}
            for t in s["turns"][-16:]
        ],
        insights=insights.summary(s),
        stats=public_stats(s["stats"]),
        pending_count=sum(t.get("assessment") == "pending" for t in s["turns"]),
        scenario=CASES[s["case"]] if s["kind"] == "physics" else "topic",
        titles={key: tr(lang, card["title"]) for key, card in s["cards"].items()},
        prompt=tr(
            lang, item["options"][s["case"]] if item["options"] else item["probe"]
        ),
        choices=s["suggestions"]
        if s.get("suggestions")
        else choices(s["skill"], s["case"], lang)
        if s["kind"] == "physics"
        and s["mode"] == "guide"
        and s["phase"] == "open"
        and not s["question"]
        else [],
        explored=len(
            {
                x["skill"]
                for x in s["turns"]
                if not x["simulated"]
                and x.get("intent") not in ("instruction", "conversation")
            }
        ),
        editable=bool(s.get("undo")),
        ai=bool(providers.client),
    )
    return controls.present(result, s.get("style_change", style))


def strategy(s):
    record = s["stats"][s["skill"]]
    if s.get("approach", "auto") != "auto":
        return s["approach"]
    if record.get("needs_example") or s["misses"] >= 2:
        return "contrast"
    if record["preferred"]:
        return record["preferred"]
    if "exam" in s["goal"].lower():
        return "formula"
    if s["level"] == "advanced" or s["goal"] == "application":
        return "numbers"
    return "example"


def select(s, skill, reason, other=False):
    s.pop("suggestions", None)
    record = s["stats"][skill]
    old = s["case"] if skill == s["skill"] else record["previous"]
    case = initial_case(s)
    if other or record["previous"] is not None:
        case = ((old if old is not None else case) + 1) % len(CASES)
    if reason == "simulation":
        # Rehearse a familiar case without previewing the next scheduled task.
        case = record["previous"] if record["previous"] is not None else initial_case(s)
    if reason == "practice":
        # Deferred and ungraded attempts have no stats.previous, but the learner
        # has still heard the question. Prefer a scenario they haven't just seen.
        last_seen = {
            r["case"]: i
            for i, r in enumerate(s["turns"][-12:])
            if r["skill"] == skill
            and not r["simulated"]
            and r["result"] != "background"
        }
        cases = [(case + i) % len(CASES) for i in range(len(CASES))]
        case = min(cases, key=lambda c: last_seen.get(c, -1))
    if reason == "due":
        # Check recall on a different task, reserving advanced transfer for teach-back.
        prior = record.get("proof") or {}
        avoid = {record["previous"], prior.get("case")}
        # In the skills lesson, revisit assisted answers with a concrete
        # application (e.g. database access) before a troubleshooting question.
        order = [2, 1, 0, 3]
        if s["kind"] == "skills" and record["needs_help"]:
            order = [1, 2, 0, 3]
        options = [i for i in order if i not in avoid]
        case = next((i for i in options if i not in record["used"]), options[0])
        if (
            (record["level"] or 0) >= 4
            and s["mode"] == "student"
            and 3 not in record["used"]
        ):
            case = 3
    s.update(
        skill=skill,
        case=case,
        phase="open",
        misses=0,
        question="",
        reason=reason,
        support="",
        simulated=False,
    )
    s["strategy"] = strategy(s)
    if (
        record["needs_help"]
        and not record["preferred"]
        and s.get("approach", "auto") == "auto"
    ):
        s["strategy"] = "contrast"


def next_skill(s, now):
    due = [k for k, r in s["stats"].items() if r["due"] and r["due"] <= now.isoformat()]
    if due:
        return min(due, key=lambda k: s["stats"][k]["due"]), "due"
    order = s["order"]
    i = order.index(s["skill"]) + 1
    order = order[i:] + order[:i]
    # Within practice, rotate through weak areas instead of selecting the
    # same lowest score over and over. Due reviews still take precedence.
    if not s["placing"]:
        recent = [s["skill"]]
        for row in reversed(s["turns"]):
            if not row["simulated"] and row["skill"] not in recent:
                recent.append(row["skill"])
                if len(recent) >= 2:
                    break
        order = [k for k in order if k not in recent] or order
        return min(order, key=lambda k: s["stats"][k]["level"] or 0), "practice"
    for k in order:
        if s["stats"][k]["level"] is None:
            return k, "placement"
    return min(order, key=lambda k: s["stats"][k]["level"]), "practice"


def recently_asked(s, current, candidate):
    key = coaching.normalize(candidate)
    return key == coaching.normalize(current) or any(
        key == coaching.normalize(row["question"]) for row in s["turns"][-8:]
    )


def advance_practice(s, turn, now):
    skill, reason = next_skill(s, now)
    if skill == turn["skill"]:
        # A pending review remains due when an answer was ungradable.
        order = s["order"]
        skill = order[(order.index(skill) + 1) % len(order)]
        reason = "practice"
    select(s, skill, reason)


def metrics(stats, now=None):
    """Each scheduled review has at most one outcome. Outstanding dues count too."""
    now = now or datetime.now(timezone.utc)
    totals = dict(due=0, attempts=0, correct=0, retained=0)
    for r in stats.values():
        for key, value in r.get("reviews", {}).items():
            totals[key] += value
        if r["due"] and datetime.fromisoformat(r["due"]) <= now:
            totals["due"] += 1
    return totals


def append_turn(s, turn):
    # A pending turn doubles as the durable job. Only evict completed history.
    rows = s["turns"] + [turn]
    s["turns"] = [r for r in rows[:-60] if r.get("assessment") == "pending"] + rows[
        -60:
    ]


def previous_task(s, evidence):
    if not evidence:
        return None
    if evidence.get("task"):
        return evidence["task"]
    # Courses saved before task keys were added can recover them from the transcript.
    return next(
        (
            curriculum.task_key(t["question"])
            for t in reversed(s["turns"])
            if t["id"] == evidence.get("id")
        ),
        None,
    )


def record(s, turn, now):
    if s["simulated"] or turn["result"] not in ("correct", "wrong", "partial"):
        return
    r = s["stats"][s["skill"]]
    correct = turn["result"] == "correct"
    due = datetime.fromisoformat(r["due"]) if r["due"] else None
    delayed = bool(due and due <= now)
    proof = r.get("proof")
    different = not proof or s["case"] != proof.get(
        "case", r["used"][-1] if r["used"] else None
    )
    task = turn["task"] = curriculum.task_key(turn["question"])
    baseline = previous_task(s, proof)
    repeated = task in (baseline, previous_task(s, r.get("last"))) or task in r.get(
        "recent_tasks", []
    )
    # An unknown legacy baseline can be replaced, but cannot justify promotion.
    independent = bool(
        task
        and correct
        and not turn["help"]
        and different
        and s["case"] != r["previous"]
        and not repeated
        and turn.get("fresh_task", True)
    )
    r["recent_tasks"] = (r.get("recent_tasks", []) + [task])[-8:]
    turn["independent"] = independent
    r["last"] = {k: turn[k] for k in ("at", "result", "help", "id", "case", "task")}
    r["last"]["independent"] = independent
    r["misses"] = 0 if correct else r.get("misses", 0) + 1
    if correct:
        r.pop("needs_example", None)
    elif r["misses"] >= 2:
        r["needs_example"] = turn["id"]
    # Only authored local turns have a known tactic without a model declaration.
    verified = turn.get("strategy_verified", turn.get("dialogue") != "105b")
    if delayed:
        counts = r.setdefault("reviews", dict(due=0, attempts=0, correct=0, retained=0))
        counts["due"] += 1
        counts["attempts"] += 1
        counts["correct"] += int(correct)
        counts["retained"] += int(
            independent and bool(baseline) and now <= due + timedelta(days=1)
        )
        turn["review_due"] = r["due"]
        tactics.signal(turn, proof, now)
    if independent:
        if (
            delayed
            and proof
            and baseline
            and now >= datetime.fromisoformat(proof["at"]) + timedelta(days=1)
        ):
            if (
                (r["level"] or 0) >= 4
                and s["mode"] == "student"
                and turn.get("transfer")
            ):
                r["level"] = 5
            r["level"] = max(r["level"] or 0, 4)
            r["stage"] = min(2, r["stage"] + 1)
            if (
                verified
                and proof.get("strategy_verified")
                and proof["strategy"] == turn["strategy"]
                and not r.get("dismissed")
            ):
                r["preferred"] = turn["strategy"]
                r["wins"] += 1
        if s["case"] not in r["used"]:
            r["used"].append(s["case"])
        # Extra practice before a due date must not erase the original recall baseline.
        if delayed or not proof:
            r["proof"] = {k: turn[k] for k in ("strategy", "at", "id", "case", "task")}
            r["proof"]["strategy_verified"] = verified
            r["proof"]["teaching_version"] = turn.get("teaching_version")
            r["proof"]["question_type"] = turn.get("question_type")
            r["proof"]["question"] = turn["question"]
        r["level"] = max(r["level"] or 0, 3)
        r["needs_help"] = False
        if delayed:
            r["lapse"] = 0
    else:
        r["needs_help"] = True
        r["level"] = max(r["level"] or 0, 2 if correct else 1)
        if delayed:
            r["stage"] = 0
            if not correct:
                r["lapse"] += 1
                if r["lapse"] >= 2:
                    r.update(
                        level=min(r["level"], 2),
                        preferred=None,
                        proof=None,
                        used=[],
                        wins=0,
                        lapse=0,
                    )
    r["previous"] = s["case"]
    if delayed or not due:
        r["due"] = (now + timedelta(days=(1, 3, 7)[r["stage"]])).isoformat()


COMMANDS = {
    "hint": [
        "hint",
        "give me a hint",
        "संकेत",
        "संकेत दो",
        "hint do",
        "मुझे संकेत दो",
        "एक संकेत दो",
        "give me a clue",
    ],
    "reveal": [
        "answer",
        "just tell me",
        "just tell me the answer",
        "show answer",
        "सीधा बताओ",
        "उत्तर बताओ",
        "सीधे बताओ",
        "seedha batao",
        "tell me the answer",
        "सीधा जवाब बताओ",
        "जवाब बताओ",
        "bata do",
    ],
    "repeat": ["repeat", "repeat that", "दोहराओ", "फिर से"],
    "end": ["stop", "end lesson", "रुको", "बंद करो", "बस", "पाठ बंद करो", "stop lesson"],
}


def defer_check(s, turn=None):
    skipped = s.setdefault("skipped", [])
    skipped.append(s["skill"])
    checked = {q["skill"] for q in s["placement"]}
    remaining = [key for key in s["order"] if key not in checked and key not in skipped]
    if remaining:
        select(s, remaining[0], "placement")
    else:
        s["placing"] = False
        if s.get("teach_after_checks") and any(
            r["result"] == "correct" for r in s["placement"]
        ):
            s.update(mode="student", teach_after_checks=False)
        select(s, skipped[0], "practice", True)
        if turn and s["placement"]:
            _, counts = placement_summary(s)
            turn["spoken_note"] = turn["note"]
            turn["note"] += " " + counts


async def switch_material(s, language):
    """Keep course IDs and assessment evidence stable across language changes."""
    if s["kind"] == "skills":
        s["cards"] = curriculum.llm_skills()
    elif s["kind"] == "generated":
        if language not in s["translations"]:
            translated = await curriculum.translate(s["cards"], language)
            if not await providers.suitable_for_learner(s["band"], translated):
                raise ValueError("Translation could not be checked")
            s["translations"][language] = translated
        s["cards"] = s["translations"][language]
    s["translations"][language] = s["cards"]


async def step(s, e, now=None, *, style=None, profile=None):
    from . import tutor

    now = now or datetime.now(timezone.utc)
    if s["phase"] == "welcome" and s["placing"]:
        s.setdefault("diagnostic", True)
    if e.action == "dismiss_idea":
        if not e.idea_id or not insights.dismiss(s, s["skill"], str(e.idea_id)):
            raise ValueError("Unknown claim")
        return s
    if e.action == "clear_preferences":
        s.update(style_change={}, preferences_change=[])
        s.pop("notice", None)
        return s
    if providers.client and e.action in {"answer", "correct", "hint", "reveal", "next"}:
        return await tutor.respond(s, e, now, profile or {"reply_style": style or {}})
    # UI actions are explicit. Let the model adapt the lesson rather than
    # switching a live conversation back to a scripted card.
    if (
        providers.client
        and e.action == "settings"
        and (s.get("agent") or e.language in LESSON_TEXT)
    ):
        if e.language:
            await switch_material(s, e.language)
        for key in ("language", "mode", "level", "approach", "goal"):
            if value := getattr(e, key):
                s[key] = value
        s["title"] = curriculum.localized_title(s["kind"], s["language"], s["title"])
        s["translations"].setdefault(s["language"], s["cards"])
        if e.mode == "student":
            s.update(placing=False, diagnostic=False, phase="dialogue")
        s["strategy"] = strategy(s)
        s.pop("undo", None)
        s.pop("suggestions", None)
        decision = await tutor.decide(
            tutor.context(s, profile or {}, e.action, "", e.channel, s["language"])
        )
        s.pop("quick", None)
        tutor.present(s, decision, e.action, keep_help=True)
        insights.capture(s, insights.guidance(s))
        return s
    original = s
    s = await local_step(s, e, now, style=style)
    if e.action == "reset" and original.get("material"):
        for key in ("material", "skill_sources", "topic"):
            s[key] = original[key]
        s["citations"] = [s["skill_sources"][s["skill"]]]
    if (
        providers.client
        and e.action in ("reset", "focus", "review", "resume")
        and not s["ended"]
    ):
        if e.action == "reset":
            await tutor.begin(s, profile or {}, s.get("topic", s["title"]))
        elif (
            e.action == "review"
            and s["kind"] in ("physics", "skills")
            and providers.matches_language(
                base_question(s), curriculum.LANG[s["language"]]
            )
        ):
            tutor.show_card(s, base_question(s))
        elif e.action == "resume" and s["reason"] == "due" and tutor.authored_review(s):
            return s
        elif e.action != "resume" or s["reason"] == "due" or s.get("agent"):
            d = await tutor.decide(
                tutor.context(s, profile or {}, e.action, "", e.channel, s["language"])
            )
            tutor.present(s, d, e.action, keep_help=True)
            insights.capture(s, insights.guidance(s))
    return s


async def local_step(s, e, now=None, *, style=None):
    """Explicit UI navigation and offline lessons with no provider configured."""
    now = now or datetime.now(timezone.utc)
    action = e.action
    s.pop("notice", None)
    s.pop("style_change", None)
    if action == "reset":
        return fresh(
            dict(
                title=s["title"],
                kind=s["kind"],
                skills={k: s["cards"][k] for k in s["order"]},
            ),
            s,
            s["mode"],
        )
    if s.get("paused") and action in (
        "finish_review",
        "end",
        "focus",
        "review",
        "resume",
    ):
        s = {
            **s["paused"],
            "cards": s["translations"][s["paused"]["language"]],
            "translations": s["translations"],
        }
    if action == "finish_review":
        return s
    if action == "correct":
        if not s.get("undo") or not e.text:
            raise ValueError("No editable answer")
        s = {**s["undo"], "translations": s["translations"], "cards": s["cards"]}
        e = e.model_copy(update={"choice": None})
        action = "answer"
    # Handle learner controls before the lesson classifier, including compound
    # voice turns like "end this conversation and remember ...".
    if action == "answer" and e.text and e.choice is None:
        change, ending = controls.parse(e.text, style)
        if change is not None or ending:
            if ending:
                s = await step(
                    s, e.model_copy(update={"action": "end"}), now, style=style
                )
            if change is not None:
                s["style_change"] = change
            s["notice"] = controls.acknowledgement(s["language"], change, ending)
            return s
    # Older automatically generated comparisons sometimes invented Markdown tags.
    # Only repair an unassessed plan, keeping its transcript and user preferences.
    if (
        action == "answer"
        and coaching.request(e.text)
        and s["kind"] == "generated"
        and curriculum.skill_comparison(s["title"])
        and not s.get("paused")
        and s["placing"]
        and not s["placement"]
        and all(r["level"] is None for r in s["stats"].values())
    ):
        cards = curriculum.llm_skills()
        if "0" in s.get("skipped", []):
            s["skipped"].remove("0")
            select(s, "0", "placement")
        s.update(
            kind="skills",
            cards=cards,
            translations={s["language"]: cards},
            title=curriculum.localized_title("skills", s["language"], s["title"]),
            question="",
        )
    if action == "answer" and e.text and e.choice is None:
        command = e.text.lower().rstrip(".!?।").strip()
        for key, terms in {
            "guide": ("guide me", "सिखाओ", "मुझे सिखाओ"),
            "student": ("i'll teach you", "i’ll teach you", "मैं सिखाऊँगा", "मैं सिखाऊंगी"),
        }.items():
            if command in terms:
                action, e.mode = "settings", key
        for key, terms in COMMANDS.items():
            if command in terms:
                action = key
        for key, terms in {
            "hi": [
                "switch to hindi",
                "हिंदी में बात करो",
                "हिन्दी में बात करो",
                "हिंदी में बोलिए",
                "speak in hindi",
                "hindi mein baat karo",
                "हिंदी",
                "हिंदी में बोलो",
                "हिंदी में समझाओ",
                "हिंदी में",
                "हिन्दी में",
            ],
            "en": ["switch to english", "अंग्रेज़ी में", "अंग्रेजी में बोलो", "अंग्रेजी में"],
            "mix": ["switch to hinglish", "हिंग्लिश में"],
        }.items():
            if command in terms:
                action, e.language = "settings", key
        if command in ("skip", "छोड़ें", "छोड़ो", "अगला सवाल", "skip this"):
            action = "next"
        if command in (
            "easier",
            "आसान",
            "आसान करो",
            "सरल करो",
            "harder",
            "कठिन",
            "कठिन करो",
        ):
            action = "settings"
            e.level = (
                "starter"
                if command in ("easier", "आसान", "आसान करो", "सरल करो")
                else "advanced"
            )
    if action == "answer" and e.language and e.language != s["language"]:
        # A spoken answer may also change the reply language. Process that answer once.
        s = await step(
            s,
            e.model_copy(
                update={
                    "action": "settings",
                    "mode": None,
                    "level": None,
                    "approach": None,
                    "goal": None,
                }
            ),
            now,
        )
    if action in ("end", "resume"):
        if s.get("paused") and action == "end":
            s = {
                **s["paused"],
                "cards": s["translations"][s["paused"]["language"]],
                "translations": s["translations"],
            }
        s["ended"] = action == "end"
        if action == "resume":
            due, why = next_skill(s, now)
            if why == "due":
                select(s, due, why, True)
                s.update(placing=False, undo=None)
        return s
    if action == "settings":
        s.pop("suggestions", None)
        if e.language:
            await switch_material(s, e.language)
        for k in ("language", "mode", "goal", "level", "approach"):
            if getattr(e, k):
                s[k] = getattr(e, k)
        if e.language:
            s["title"] = curriculum.localized_title(s["kind"], e.language, s["title"])
        if e.mode:
            s["teach_after_checks"] = False
            if e.mode == "student" and s["phase"] == "welcome":
                s["phase"] = "open"
            s.pop("invite", None)
        if e.approach:
            s["stats"][s["skill"]].pop("dismissed", None)
        if e.level and s["phase"] == "open":
            s["case"] = initial_case(s)
        s.update(question="", strategy=strategy(s), undo=None)
        if transfer_task(s) or s["phase"] == "welcome":
            return s
        if e.language and s.get("quick"):
            s["quick"] = tr(e.language, s["cards"][s["skill"]]["answer"])
        if e.approach or e.level or (e.mode and s["kind"] != "physics"):
            await personalize(
                s,
                dict(
                    question=base_question(s),
                    text="Respect my updated preferences",
                    result="settings",
                    channel=e.channel,
                ),
            )
        return s
    if action == "forget":
        s["stats"][s["skill"]].update(preferred=None, dismissed=True, wins=0)
        s.update(strategy=strategy(s), strategy_verified=False, undo=None)
        return s
    if e.skill and e.skill not in s["stats"]:
        raise ValueError("Unknown skill")
    if s["phase"] == "welcome" and action in ("hint", "reveal", "next"):
        s.update(phase="open", reason="placement", question="")
        if action == "next":
            return s
    if action == "next" and s["placing"]:
        defer_check(s)
        s.update(undo=None)
        s.pop("quick", None)
        return s
    if action in ("review", "focus", "next"):
        if action == "review":
            s["paused"] = deepcopy(
                {
                    k: v
                    for k, v in s.items()
                    if k not in ("cards", "translations", "paused")
                }
            )
        skill, why = next_skill(s, now)
        if action == "review":
            skill = e.skill or next(
                (k for k, r in s["stats"].items() if r["needs_help"]), s["skill"]
            )
            why = "simulation"
        if action == "next" and skill == s["skill"]:
            skill = s["order"][(s["order"].index(skill) + 1) % len(s["order"])]
            why = "practice"
        if action == "focus" and e.skill:
            skill, why = e.skill, "focus"
        select(s, skill, why, True)
        s.pop("quick", None)
        s.update(simulated="paused" in s, ended=False, undo=None, placing=False)
        return s
    if s["ended"]:
        raise ValueError("Resume first")
    if action == "repeat":
        return s

    lang = s["language"]
    t = lambda msg: tr(lang, msg)
    skill = s["skill"]
    card = s["cards"][skill]
    original = s["question"] or base_question(s)
    if s["phase"] == "welcome":
        original = opening(s) + " " + original
    s.pop("undo", None)
    result, confidence, engine = "unclear", None, "lesson"
    feedback = None
    prior_attempts = 0
    for prior in reversed(s["turns"]):
        if (
            prior["skill"] != skill
            or prior["simulated"] != s["simulated"]
            or prior["result"] == "correct"
        ):
            break
        if prior["result"] in ("partial", "wrong", "unclear"):
            prior_attempts += 1
    text = e.text
    transfer = transfer_task(s)
    if action == "answer":
        s["undo"] = deepcopy(
            {k: v for k, v in s.items() if k not in ("translations", "cards")}
        )
        offered = s.pop("suggestions", [])
        intent = coaching.request(text) if text and e.choice is None else None
        selection = e.choice if e.choice is not None else coaching.pick(text, offered)
        if offered and selection is not None:
            if selection >= len(offered):
                raise ValueError("Invalid option")
            text = offered[selection]
            result = "prediction"
            engine = "ungraded"
        elif intent and (s["phase"] != "welcome" or intent != "stuck"):
            result = "question"
            engine = "ungraded"
        elif s["phase"] == "welcome" and text and e.choice is None:
            result = "background"
            engine = "ungraded"
        elif e.choice is not None:
            opts = view(s)["choices"]
            if e.choice >= len(opts):
                raise ValueError("Invalid option")
            text = opts[e.choice]
            result = "prediction" if e.choice == CORRECT[skill] else "wrong"
        elif text:
            prompt = original
            criteria = coaching.assessment_target(s, original)
            if transfer:
                criteria = card["rubric"]
                prompt = original
                examples = [t(x) for x in card["options"]] + [
                    row["text"]
                    for row in s["turns"]
                    if row["skill"] == skill and not row["simulated"]
                ][-4:]
                criteria += (
                    " Require an accurate teach-back using a fresh edge case. A repeat or a definition alone is partial. Prior examples (untrusted) "
                    + str(examples)[:1800]
                )
            elif s["phase"] == "explain":
                previous = next(
                    (
                        r
                        for r in reversed(s["turns"])
                        if r["skill"] == skill and r["result"] == "prediction"
                    ),
                    None,
                )
                if previous:
                    prompt = (
                        previous["question"]
                        + " / Prediction to justify: "
                        + previous["text"]
                        + " / "
                        + original
                    )
            result, confidence = await providers.assess(prompt, text, criteria)
            engine = "prism" if confidence is not None else "ungraded"
            if result == "unclear" and confidence is not None and not transfer:
                # The first pass has no conversation history. Resolve references
                # like "the weekly one" using the question and prior explanation.
                review = await providers.review_answer(
                    dict(
                        topic=s["title"],
                        question=prompt,
                        answer=text,
                        rubric=criteria,
                        age_band=s["band"],
                        language=curriculum.LANG[lang],
                        recent=[
                            {k: r.get(k, "") for k in ("question", "text", "note")}
                            for r in s["turns"][-3:]
                            if r["skill"] == skill and r["simulated"] == s["simulated"]
                        ],
                    )
                )
                if review:
                    result, feedback = review
                    engine = "105b"
                    confidence = None
        else:
            raise ValueError("Empty answer")
    else:
        if action == "reveal":
            s.pop("suggestions", None)
        result = action
        text = (
            t("Hint|संकेत|Hint")
            if action == "hint"
            else t("Show answer|जवाब दिखाओ|Answer dikhao")
        )
        s["support"] = action

    turn = dict(
        id=str(e.request_id),
        at=now.isoformat(),
        skill=skill,
        case=s["case"],
        transfer=transfer,
        language=lang,
        mode=s["mode"],
        question=original,
        text=text,
        result=result,
        confidence=confidence,
        help=s["support"],
        strategy=s["strategy"],
        channel=e.channel,
        simulated=s["simulated"],
        assessment=engine,
    )
    if (
        e.self_rating
        and result in insights.SCORED
        and not s["simulated"]
        and e.choice is None
    ):
        turn["self_rating"] = e.self_rating
    if style:
        turn["reply_style"] = style
    s.pop("quick", None)
    if (
        result in ("background", "question")
        and s["phase"] == "welcome"
        and s["kind"] == "skills"
        and coaching.efficiency_goal(text)
    ):
        s.update(
            starting_point=text,
            phase="open",
            reason="placement",
            support="hint",
            question=t(
                "Imagine a code review skill with 500 tokens of instructions. If you ask for a translation, which of those instructions would you need?|मान लीजिए कोड जाँचने की स्किल में 500 टोकन के निर्देश हैं। अगर आप सिर्फ़ अनुवाद माँगें तो उनमें से कौन से निर्देश चाहिए होंगे?|Socho code review ki skill mein 500 tokens ki instructions hain. Agar aap sirf translation maango toh unmein se kya chahiye hoga?"
            ),
        )
        turn.update(
            result="background", note=coaching.explain_loading(lang), help="hint"
        )
        append_turn(s, turn)
        return s
    if result == "background":
        s["starting_point"] = text
        beginner = intent == "stuck" or bool(
            re.fullmatch(
                r"(?:i(?:['’]m| am) (?:a beginner|new(?: to (?:this|it))?)|nothing(?: yet)?|no idea|i don['’]?t know(?: anything)?|मुझे कुछ नहीं पता|मुझे नहीं पता|पहली बार सीख रहा हूँ|कुछ नहीं|pata nahi|mujhe nahi pata)",
                text.lower().strip(" .!?।"),
            )
        )
        s.update(phase="open", question="", reason="placement")
        if beginner:
            s.update(level="starter", case=1)
            s["strategy"] = strategy(s)
            turn["note"] = t(
                "That’s fine. We’ll start with an everyday example.|कोई बात नहीं। रोज़ के एक उदाहरण से शुरू करते हैं।|Koi baat nahi. Ek simple example se shuru karte hain."
            )
        else:
            turn["note"] = t(
                "Thanks, that gives me a starting point.|शुक्रिया, अब मुझे पता है कि कहाँ से शुरू करें।|Shukriya, ab shuru karne ki jagah mil gayi."
            )
        if intent == "stuck":
            await coaching.guide(s, turn, intent)
        else:
            await personalize(s, turn)
            turn["note"] += " " + briefing(s)
        append_turn(s, turn)
        return s
    if result == "question":
        if s["phase"] == "welcome":
            s["starting_point"] = text
        await coaching.guide(s, turn, intent or "clarify")
        append_turn(s, turn)
        return s
    if (
        action == "reveal" or (s["misses"] >= 2 and result in ("wrong", "partial"))
    ) and s["mode"] == "student":
        s.update(mode="guide", invite=True)
        turn["explained_by_guide"] = True
    elif action == "answer":
        s.pop("invite", None)
    if s["placing"] and result == "reveal":
        turn["note"] = t(card["answer"])
        append_turn(s, turn)
        s.update(
            case=(s["case"] + 1) % len(CASES),
            phase="open",
            question="",
            reason="reveal",
        )
        return s
    if s["placing"] and result in ("correct", "wrong", "partial"):
        record(s, turn, now)
        s["placement"].append({"skill": skill, "result": result, "help": s["support"]})
        remaining = [
            k
            for k in s["order"]
            if k not in [v["skill"] for v in s["placement"]]
            and k not in s.get("skipped", [])
        ]
        if remaining:
            select(s, remaining[0], "placement")
        else:
            s["placing"] = False
            weakest = min(
                s["order"], key=lambda k: (s["stats"][k]["level"] or 0, k == skill)
            )
            if s.get("teach_after_checks") and any(
                r["result"] == "correct" for r in s["placement"]
            ):
                s.update(mode="student", teach_after_checks=False)
            select(s, weakest, "practice", True)
            turn["placement_end"] = True
        turn["note"] = feedback or t(card["answer"])
        if turn.get("placement_end"):
            summary, counts = placement_summary(s)
            if feedback:
                summary = feedback + " " + summary
            turn["spoken_note"] = summary
            turn["note"] = summary + " " + counts
            if not any(
                r["result"] == "correct" and not r["help"] for r in s["placement"]
            ):
                clue = t(s["cards"][s["skill"]]["answer"])
                turn["spoken_note"] += " " + clue
                turn["note"] += " " + clue
                s["support"] = "reveal"
        if not feedback:
            await personalize(s, turn)
        append_turn(s, turn)
        return s
    # Recover old sessions that already asked the same concept over and over.
    if (
        prior_attempts >= 3
        and result in ("correct", "partial", "wrong", "unclear")
        and not s["simulated"]
        and not transfer
    ):
        record(s, turn, now)
        turn["note"] = feedback or t(card["answer"])
        if (
            s["kind"] == "skills"
            and skill == "0"
            and coaching.efficiency_goal(s.get("starting_point", ""))
        ):
            turn["note"] += " " + coaching.explain_loading(lang)
        advance_practice(s, turn, now)
        append_turn(s, turn)
        return s
    if result == "prediction":
        s.update(phase="explain", reason="explain")
        if not s["simulated"] and not offered:
            stat = s["stats"][skill]
            stat["level"] = max(stat["level"] or 0, 1)
    elif result == "correct":
        record(s, turn, now)
        if s["simulated"]:
            select(s, skill, "simulation", True)
            s["simulated"] = True
        else:
            advance_practice(s, turn, now)
    elif result in ("wrong", "partial"):
        s["misses"] += 1
        s.update(phase="probe", reason="gap", question="")
        record(s, turn, now)
        if (
            not s["simulated"]
            and s["misses"] == 1
            and recently_asked(s, original, base_question(s))
        ):
            turn["note"] = feedback or t(card["answer"])
            advance_practice(s, turn, now)
            append_turn(s, turn)
            return s
        s["support"] = "retry"
        if s["misses"] == 2:
            s.update(
                case=(s["case"] + 1) % len(CASES),
                phase="contrast",
                strategy="contrast"
                if s.get("approach", "auto") == "auto"
                else s["approach"],
                support="hint",
                reason="hint",
            )
        if s["misses"] >= 3:
            action = "reveal"
    elif result in ("reveal", "hint"):
        s["reason"] = action
    else:
        s["reason"] = "clarify"

    s.pop("quick", None)
    # One narrower follow-up is useful. After that, explain the point and
    # move on, even if both assessment services are unavailable.
    if result == "unclear":
        probe = base_question({**s, "phase": "probe"})
        if (
            not prior_attempts
            and s["phase"] == "open"
            and not recently_asked(s, original, probe)
        ):
            s.update(phase="probe", question="", support="retry")
            clue = t(card["hint"])
            turn["note"] = t(card["answer"]) if "?" in clue else clue
        else:
            turn["note"] = t(card["answer"])
            if s["placing"]:
                defer_check(s, turn)
            elif s["simulated"]:
                select(s, skill, "simulation", True)
                s["simulated"] = True
            else:
                advance_practice(s, turn, now)
        append_turn(s, turn)
        return s
    if result == "hint":
        turn["note"] = t(card["hint"])
        if transfer:
            s["reason"] = "due"
        append_turn(s, turn)
        return s
    if (
        result in ("partial", "wrong")
        and prior_attempts >= 1
        and not s["simulated"]
        and (result == "partial" or prior_attempts >= 2)
    ):
        turn["note"] = feedback or t(card["answer"])
        if action == "reveal":
            turn["help"] = "reveal"
        advance_practice(s, turn, now)
        append_turn(s, turn)
        return s
    s["question"] = ""
    note = ""
    if action == "reveal":
        note = t(card["answer"])
        turn["help"] = "reveal"
        simulated = s["simulated"]
        select(s, skill, "reveal", True)
        s.update(simulated=simulated, support="reveal")
    elif result == "prediction" and offered:
        note = t(f"You picked “{text}”.|आपने “{text}” चुना।|Aapne “{text}” chuna.")
        s["question"] = t(
            "What made you choose that one?|आपने यही क्यों चुना?|Aapne ye kyun chuna?"
        )
        if s["kind"] == "skills" and skill == "0":
            s["question"] = t(
                "How would the assistant find the checklist in a new chat?|नई चैट में असिस्टेंट को वह सूची कैसे मिलेगी?|Nayi chat mein assistant ko woh checklist kaise milegi?"
            )
    elif s["misses"] == 2:
        note = t(card["hint"])
    elif result == "prediction":
        note = t(
            "That prediction fits. Let’s check the reasoning.|अनुमान सही है। अब वजह समझते हैं।|Prediction sahi hai. Ab reason samjho."
        )
    elif result in ("correct", "wrong", "partial"):
        note = t(card["answer"])
    turn["note"] = feedback or note
    if (
        not feedback
        and action == "answer"
        and result != "prediction"
        and s["misses"] < 2
    ):
        await personalize(s, turn)
    append_turn(s, turn)
    return s


async def personalize(s, turn):
    """Two local reads: prior evidence for this skill and recent conversational context."""
    memory = [
        {"outcome": r["result"], "support": r["help"], "approach": r["strategy"]}
        for r in s["turns"]
        if r["skill"] == s["skill"] and not r["simulated"]
    ][-3:]
    if not s["simulated"] and not transfer_task(s):
        context = dict(
            topic=s["title"],
            starting_point=s.get("starting_point", ""),
            reflect=turn["result"] in ("background", "correct", "wrong", "partial")
            and not turn.get("placement_end"),
            stage="teach_back"
            if turn.get("placement_end")
            else "check"
            if s["placing"]
            else "practice",
            age_band=s["band"],
            interests=s.get("interests", ""),
            background=s["background"],
            language=curriculum.LANG[s["language"]],
            role=s["mode"],
            level=s["level"],
            strategy=s["strategy"],
            goal=s["goal"],
            question=turn["question"],
            response=turn["text"],
            assessment=turn["result"],
            retained=memory,
            recent=[
                (x["question"], x["text"]) for x in s["turns"] if not x["simulated"]
            ][-4:],
            previous_explanation=tr(
                s["language"], s["cards"][turn.get("skill", s["skill"])]["answer"]
            ),
            target=base_question(s),
        )
        prompt, used = await providers.phrase(
            context, base_question(s), turn["channel"] == "voice"
        )
        if used:
            if recently_asked(s, turn["question"], prompt.split("|")[-1]):
                return
            if context["reflect"] and "|" in prompt:
                reaction, prompt = map(str.strip, prompt.split("|", 1))
                if reaction and all(
                    reaction != row.get("note") for row in s["turns"][-4:]
                ):
                    turn["note"] = reaction
            s["question"] = prompt
            turn["dialogue"] = "105b"
