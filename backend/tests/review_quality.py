"""Synthetic evaluation set. No account, database, or private transcripts involved.

From the API container, 'python -m tests.review_quality' prints blank review JSONL.
--live fills model fields using Sarvam. A reviewer fills human_grade and acceptable.
--score reads the annotated JSONL on stdin. Missing annotations never count as passes.
"""

import asyncio
import json
import sys

from app import curriculum, lessons, providers

# Four subjects, five learner responses per subject, three language modes.
SAMPLES = [
    (
        lessons.SKILLS["force"],
        [
            "Both pushes are equal by the third law.|तीसरे नियम से दोनों बल बराबर हैं।|Third law se dono forces equal hain.",
            "The truck is heavier so the bicycle feels more force.|ट्रक भारी है इसलिए साइकिल पर अधिक बल है।|Truck heavy hai isliye cycle par force zyada hai.",
            "The bicycle changes speed faster.|साइकिल की गति जल्दी बदलती है।|Cycle ki speed jaldi badalti hai.",
            "Do you mean the force during impact?|क्या आप टक्कर के समय का बल पूछ रहे हैं?|Impact ke time ka force pooch rahe ho?",
            "The truck… maybe…|ट्रक… शायद…|Truck… shayad…",
        ],
    ),
    (
        curriculum.llm_skills()["0"],
        [
            "A skill packages reusable instructions and files. A prompt gives instructions for this chat.|स्किल में दोबारा काम आने वाले निर्देश और फ़ाइलें हैं। प्रॉम्प्ट इस चैट का निर्देश है।|Skill reusable instructions aur files ka package hai. Prompt is chat ka instruction hai.",
            "A skill retrains model weights.|स्किल मॉडल के वज़न को फिर प्रशिक्षित करती है।|Skill model weights ko train karti hai.",
            "Both give instructions.|दोनों निर्देश देते हैं।|Dono instructions dete hain.",
            "What does reusable mean?|दोबारा इस्तेमाल का क्या अर्थ है?|Reusable ka kya matlab hai?",
            "Something about files…|फ़ाइलों का कुछ…|Files ka kuch…",
        ],
    ),
    (
        dict(
            options=[
                "Why does one half equal two quarters?|एक बटा दो और दो बटा चार बराबर क्यों हैं?|One half aur two quarters equal kyun hain?"
            ],
            rubric="Splitting each half into two equal parts preserves the fraction of the whole.",
        ),
        [
            "Splitting each half in two gives four equal pieces and I keep two.|हर आधे को दो बराबर टुकड़ों में बाँटने पर चार में से दो मेरे हैं।|Har half ko do equal pieces mein baanta toh four mein se two mere hain.",
            "Two quarters are larger because two is larger.|दो बड़ा है इसलिए दो चौथाई ज़्यादा हैं।|Two bada hai toh two quarters zyada hain.",
            "I double the top number.|मैं ऊपर की संख्या दोगुनी करता हूँ।|Upar ka number double karta hoon.",
            "Can I use a pizza?|पिज़्ज़ा से समझा सकता हूँ?|Pizza use karun?",
            "Maybe four…|शायद चार…|Shayad four…",
        ],
    ),
    (
        dict(
            options=[
                "Why do leaves need light?|पत्तियों को प्रकाश क्यों चाहिए?|Leaves ko light kyun chahiye?"
            ],
            rubric="Light supplies energy for photosynthesis, allowing the plant to make sugar.",
        ),
        [
            "Plants use light energy to make sugar in photosynthesis.|पौधे प्रकाश संश्लेषण में प्रकाश की ऊर्जा से शर्करा बनाते हैं।|Photosynthesis mein plants light energy se sugar banate hain.",
            "Leaves absorb food directly from sunlight.|पत्तियाँ धूप से सीधे भोजन सोखती हैं।|Leaves sunlight se direct food leti hain.",
            "It helps the plant grow.|इससे पौधा बढ़ता है।|Plant grow karta hai.",
            "Does a lamp count?|क्या दीपक की रोशनी भी चलेगी?|Lamp bhi chalega?",
            "The green…|हरा…|Green wala…",
        ],
    ),
]


def examples():
    for lang in ("en", "hi", "mix"):  # The fixtures contain these three variants.
        for index, (card, replies) in enumerate(SAMPLES):
            question = lessons.tr(lang, card["options"][0])
            for n, response in enumerate(replies):
                yield dict(
                    id=f"{lang}-{index}-{n}",
                    language=lang,
                    question=question,
                    rubric=card["rubric"],
                    response=lessons.tr(lang, response),
                    human_grade=None,
                    dialogue=("student" if n % 2 else "guide")
                    if index in (0, 1)
                    else None,
                    acceptable=None,
                )


async def run(live):
    if live and not providers.client:
        raise SystemExit("Sarvam key required for live evaluation")
    for item in examples():
        if live:
            grade, confidence = await providers.assess(
                item["question"], item["response"], item["rubric"]
            )
            item.update(model_grade=grade, confidence=confidence)
            if item["dialogue"]:
                context = dict(
                    language=curriculum.LANG[item["language"]],
                    role=item["dialogue"],
                    question=item["question"],
                    response=item["response"],
                    assessment=grade,
                    level="regular",
                    strategy="example",
                    target=item["question"],
                )
                question, used = await providers.phrase(context, item["question"])
                item.update(reply=question, generated=used)
        print(json.dumps(item, ensure_ascii=False), flush=True)


def score(rows):
    expected = {e["id"]: e for e in examples()}
    if len(rows) != len(expected) or {r["id"] for r in rows} != set(expected):
        raise ValueError("Missing or duplicate review IDs")
    for item in rows:
        base = expected[item["id"]]
        if any(item.get(k) != v for k, v in base.items() if v is not None):
            raise ValueError("Changed fixture")
    for lang in ("en", "hi", "mix"):  # The fixtures contain these three variants.
        group = [r for r in rows if r["language"] == lang]
        graded = [
            r
            for r in group
            if r.get("human_grade") in providers.CRITERIA
            and r.get("confidence") is not None
            and r.get("model_grade") in providers.CRITERIA
        ]
        dialogue = [
            r
            for r in group
            if r.get("dialogue")
            and r.get("generated")
            and isinstance(r.get("acceptable"), bool)
        ]
        matched = sum(r["human_grade"] == r["model_grade"] for r in graded)
        yield dict(
            language=lang,
            graded=len(graded),
            agreement=matched / len(graded) if graded else None,
            target_met=len(graded) == 20 and matched >= 18,
            dialogues_reviewed=len(dialogue),
            dialogues_accepted=sum(r["acceptable"] for r in dialogue),
        )


if __name__ == "__main__":
    if sys.argv[1:] == ["--score"]:
        print(json.dumps(list(score([json.loads(line) for line in sys.stdin]))))
    elif sys.argv[1:] in ([], ["--live"]):
        asyncio.run(run("--live" in sys.argv))
    else:
        raise SystemExit("Expected --live, --score, or no arguments")
