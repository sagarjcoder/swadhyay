"""Recognise conversational requests before grading, for spoken and typed turns."""

import re

from . import curriculum, providers
from .lessons import choices, tr


def normalize(text):
    return " ".join(re.sub(r"[.,!?।:;…]+", " ", text.lower().replace("’", "'")).split())


def request(text):
    msg = normalize(text)
    # A request for choices wins over "I didn't understand" in the same sentence.
    option = r"(?:options?|choices?|mcqs?|विकल्पों?|विकल्प|[ऑआओ]प्शन(?:्स)?|चॉइस|चॉइसेस)"
    if re.fullmatch(rf"(?:any |two |दो |कुछ |कोई )?{option}(?: please| प्लीज़)?", msg) or (
        re.search(option, msg)
        and re.search(
            r"\b(?:give|show|offer|suggest|provide|can i|could i|what are|please|batao|dikhao|milega|mil sak|do|de|dedo|dena|dijiye|dejiye)\b|मिल|दे(?:[नं ]|$)|(?:^| )दो(?: |$)|बता|दिखा|दीजि|बताइ|हैं क्या",
            msg,
        )
    ):
        return "options"
    # Qualifying an actual explanation shouldn't discard the attempt.
    if re.search(
        r" (?:but|लेकिन|पर|मगर|lekin|magar) (?:i think|i believe|my guess|मुझे लगता|मेरे हिसाब|mujhe lagta|mere hisab)",
        msg,
    ):
        return None
    if re.search(
        r"\b(?:i (?:don'?t|do not|didn'?t|did not|can'?t|cannot) (?:really |quite )?(?:know|understand|follow|get it|get that|tell)|no idea|no clue|idk|i'?m (?:lost|stuck|confused)|i have no idea|i give up)\b"
        r"|(?:नहीं|नही|नइ|ना) (?:पता|मालूम|जानत|समझ|आता|आती)|(?:पता|मालूम|समझ)(?: में| ही| भी| तो)* (?:नहीं|नही|ना)"
        r"|\b(?:(?:pata|pta|malum|maalum|samajh|samaj|smjh)(?: mein| me| hi| bhi| toh?)? (?:nahi+n?|nhi|nai|ni)|(?:nahi+n?|nhi|nai|ni) (?:pata|pta|malum|maalum|samajh|samaj|smjh|jaanta|aata))\b",
        msg,
    ) or msg in {
        "not sure",
        "i'm not sure",
        "i am not sure",
        "i dunno",
        "dunno",
        "कुछ नहीं",
        "पता नहीं",
        "नहीं आता",
        "i don't get it",
    }:
        return "stuck"
    if re.search(
        r"\b(?:can you explain|could you explain|please explain|what do you mean|can you simplify|give me an example|samjhao|samjha do|example do|aasaan bhasha)\b|समझा[ओइई]|समझा दो|आसान (?:भाषा|शब्द)|उदाहरण (?:दो|दे|से)|मतलब क्या|फ़र्क क्या|फर्क क्या|क्या फ़र्क|क्या फर्क|क्या अंतर|अंतर क्या|fark kya|farak kya",
        msg,
    ):
        return "clarify"
    return None


def pick(text, options):
    msg = normalize(text)
    for i, label in enumerate(options):
        if msg == normalize(label):
            return i
    for i, ordinal in enumerate(
        (
            "a|one|first|1|१|ए|एक|पहला|पहली|पहले|pehla|pahla|first one|फर्स्ट",
            "b|two|second|2|२|बी|दो|दूसरा|दूसरी|दूसरे|dusra|doosra|second one|सेकंड|सेकेंड",
            "c|three|third|3|३|सी|तीन|तीसरा|तीसरी|teesra|third one|थर्ड",
        )[: len(options)]
    ):
        if re.fullmatch(
            rf"(?:(?:option|choice|number|ऑप्शन|विकल्प|नंबर) )?(?:{ordinal})(?: (?:वाला|वाली|वाले|विकल्प|ऑप्शन|wala|wali|one|option|है|होगा|लगता है|hai))*",
            msg,
        ):
            return i
    return None


# Short worked examples for the reviewed lesson. The final pair are alternatives
# to reason about, never a score key.
SKILLS = [
    (
        "SKILL.md is a Markdown file too. A compatible assistant can load its instructions when the task fits. Imagine a checklist for every code review.|SKILL.md भी एक मार्कडाउन फ़ाइल है। ज़रूरत पड़ने पर असिस्टेंट उससे निर्देश पढ़ सकता है। मान लीजिए आप हर बार कोड जाँचने के लिए एक ही सूची इस्तेमाल करते हैं।|SKILL.md bhi ek Markdown file hai. Jab task match ho, assistant usse instructions padh sakta hai. Maan lo aap har code review mein wahi checklist use karte ho.",
        "Where would you keep the checklist so you could reuse it next week?|अगले हफ़्ते फिर से इस्तेमाल करने के लिए आप वह सूची कहाँ रखेंगे?|Agli baar bhi use karne ke liye aap checklist kahan rakhoge?",
        "Only in today’s chat|सिर्फ़ आज की चैट में|Sirf aaj ki chat mein",
        "In a reusable SKILL.md file|SKILL.md फ़ाइल में|SKILL.md file mein",
    ),
    (
        "Think of a skill description as a label on a drawer. It tells the assistant what’s inside before opening it.|स्किल का विवरण किसी डिब्बे पर लगे नाम की तरह है। उसे पढ़कर असिस्टेंट अंदाज़ा लगा सकता है कि अंदर क्या है।|Skill ka description ek dabbe ke label jaisa hai. Bina khole bhi idea milta hai ki andar kya hai.",
        "Which label would help the assistant find a code review checklist?|कोड जाँचने की सूची ढूँढने में कौन सा नाम ज़्यादा मदद करेगा?|Code review ki checklist dhoondhne mein kaunsa label madad karega?",
        "Check code for bugs|कोड में गलतियाँ खोजें|Code mein bugs dhoondho",
        "Useful things|काम की बातें|Useful cheezein",
    ),
    (
        "A skill can describe how to open a locked room. You still need the key.|स्किल बता सकती है कि ताला कैसे खोलें। खोलने के लिए चाबी भी चाहिए।|Skill bata sakti hai ki taala kaise khulta hai. Kholne ke liye chaabi bhi chahiye.",
        "What acts as the key for a private repository?|निजी कोड तक पहुँचने के लिए चाबी का काम कौन करता है?|Private repo ke liye chaabi ka kaam kya karega?",
        "Permission to read the code|कोड पढ़ने की अनुमति|Code padhne ki permission",
        "A longer set of instructions|और लंबे निर्देश|Aur lambi instructions",
    ),
    (
        "Imagine you prepare the same report every Friday. Saving the steps once could save you time.|मान लीजिए आप हर शुक्रवार एक जैसी रिपोर्ट बनाते हैं। उसके चरण सहेज लेने से बार-बार लिखने की मेहनत बचती है।|Socho aap har Friday wahi report banate ho. Steps save karne se baar baar likhne ka time bachta hai.",
        "Which task would you save as a skill first?|किस काम के लिए आप पहले स्किल बनाएँगे?|Aap pehle kis kaam ke liye skill banaoge?",
        "Rewording a single message|एक संदेश को एक बार बदलना|Ek message ko ek baar rewrite karna",
        "The weekly report|हर हफ़्ते की रिपोर्ट|Weekly report",
    ),
]


async def guide(s, turn, intent):
    lang, skill = s["language"], s["skill"]
    t = lambda text: tr(lang, text)
    card = s["cards"][skill]
    previous = s["turns"][-1] if s["turns"] else {}
    again = (
        previous.get("skill") == skill
        and previous.get("result") in ("question", "background")
        and previous.get("help") == "hint"
    )
    offer = intent == "options" or again
    lead = (
        t(
            "Let’s try it this way.|चलिए, इसे दूसरे तरीके से देखते हैं।|Chalo, doosre tareeke se dekhte hain."
        )
        if again
        else t("That’s okay.|कोई बात नहीं।|Koi baat nahi.")
    )
    options = []
    if s["kind"] == "skills" and skill == "0" and loading_question(turn["question"]):
        note = t(
            "A translator can skip the code review checklist entirely. That saves the 500 tokens it would take to include it.|अनुवाद के लिए कोड जाँचने की सूची का कोई काम नहीं है। उसे छोड़ने से उस कॉल में पूरे 500 टोकन बच सकते हैं।|Translation ke liye code review checklist ki zaroorat nahi hai. Use skip karne se us call mein 500 tokens bach sakte hain."
        )
        question = t(
            "When would the assistant need that checklist?|वह सूची किस काम के लिए चाहिए होगी?|Woh checklist kis kaam ke liye chahiye hogi?"
        )
        options = [
            t(
                "Reviewing a code change|कोड में बदलाव जाँचने के लिए|Code change review karne ke liye"
            ),
            t(
                "Translating a greeting|नमस्ते का अनुवाद करने के लिए|Greeting translate karne ke liye"
            ),
        ]
    elif (
        s["kind"] == "skills"
        and not (again and previous.get("offered"))
        and (
            intent != "clarify"
            or (
                skill == "0"
                and re.search(
                    r"prompt|skill|प्रॉम्प|स्किल|markdown|मार्कडाउन", turn["text"].lower()
                )
            )
        )
    ):
        explanation, question, *options = [t(x) for x in SKILLS[int(skill)]]
        if skill == "0" and again and intent != "options":
            explanation = t(
                "You can paste a checklist into one chat or keep it where the assistant can find it again.|एक बार आप सूची चैट में लिख सकते हैं। दूसरा तरीका है उसे ऐसी जगह रखना जहाँ असिस्टेंट उसे दोबारा ढूँढ सके।|Ek baar checklist chat mein paste kar sakte ho. Ya phir use aisi jagah rakh sakte ho jahan assistant use dobara dhoondh sake."
            )
        if skill == "0" and intent == "options" and again:
            lead = t("Of course.|हाँ, बिल्कुल।|Haan, bilkul.")
            explanation = t(
                "Imagine you open a new chat tomorrow.|मान लीजिए कल आप नई चैट खोलते हैं।|Socho kal aap ek nayi chat kholte ho."
            )
            question = t(
                "Where would you save your checklist for that chat?|उस चैट में भी काम आए, इसके लिए सूची कहाँ रखेंगे?|Us chat mein bhi use karne ke liye checklist kahan rakhoge?"
            )
        if intent == "clarify" and skill == "0":
            lead = t(
                "You’re asking when those instructions get used.|आप जानना चाहते हैं कि ये निर्देश कब काम आते हैं।|Aap pooch rahe ho ki ye instructions kab use hoti hain."
            )
            explanation = t(
                "A direct prompt goes into this chat. A compatible assistant can load a SKILL.md file for a matching task. It doesn’t have to include the full file in every prompt.|सीधा प्रॉम्प्ट इसी चैट में जाता है। काम से मेल खाने पर असिस्टेंट SKILL.md के निर्देश पढ़ सकता है। पूरी फ़ाइल हर प्रॉम्प्ट में जोड़ना ज़रूरी नहीं है।|Direct prompt isi chat mein jaata hai. Task match hone par assistant SKILL.md padh sakta hai. Poori file har prompt mein judna zaroori nahi hai."
            )
            question = t(
                "Where would you keep a checklist you use every week?|हर हफ़्ते काम आने वाली सूची आप कहाँ रखेंगे?|Har hafte kaam aane wali checklist kahan rakhoge?"
            )
        note = lead + " " + explanation
    elif s["kind"] == "physics":
        note = lead + " " + t(card["answer"])
        case = (s["case"] + 1) % 4 if again else s["case"]
        question = t(card["options"][case])
        options = choices(skill, case, lang)
    else:
        reply = await providers.coach(
            dict(
                language=curriculum.LANG[lang],
                topic=s["title"],
                age_band=s["band"],
                background=s["background"],
                interests=s.get("interests", ""),
                starting_point=s.get("starting_point", ""),
                concept=t(card["title"]),
                explanation=t(card["answer"]),
                question=turn["question"],
                learner=turn["text"],
                previous_help=previous.get("note", ""),
                intent=intent,
                choices=offer,
            )
        )
        if reply:
            note, question, options = reply
        else:
            note = lead + " " + t(card["answer"])
            question = t(card["probe"])
            if offer:
                question = t(
                    "Which idea does this example illustrate?|यह उदाहरण किस विचार को समझाता है?|Ye example kis idea ko samjhata hai?"
                )
                options = [
                    t(card["title"]),
                    t(
                        s["cards"][
                            s["order"][(s["order"].index(skill) + 1) % len(s["order"])]
                        ]["title"]
                    ),
                ]
    if offer:
        labels = {
            "en": ["One", "Two", "Three"],
            "hi": ["एक", "दो", "तीन"],
            "mix": ["Ek", "Do", "Teen"],
        }.get(lang, ["1", "2", "3"])
        stop = "।" if lang == "hi" else "."
        options = [x.strip().rstrip(".।") for x in options]
        question += " " + " ".join(
            f"{label}, {option}{stop}" for label, option in zip(labels, options)
        )
        s["suggestions"] = options
        turn["offered"] = True
    turn.update(note=note, help="hint")
    s.update(phase="probe", question=question, support="hint", reason="hint")


def efficiency_goal(text):
    return bool(
        re.search(
            r"efficien|optimi[sz]|tokens?|every (?:llm )?(?:call|prompt|request)|each (?:llm )?call|हर .{0,22}(?:कॉल|प्रॉम्प्ट)|टोकन|एफिश|ऑप्टिम|हर बार|har (?:baar|call|prompt)",
            text,
            re.I,
        )
    )


def explain_loading(lang):
    return tr(
        lang,
        "A skill doesn’t have to travel with every call. An app can send a short description first and load the full instructions only for matching tasks. That saves input tokens on other calls. The instructions still cost tokens when included.|हर कॉल में पूरी स्किल भेजना ज़रूरी नहीं है। ऐप पहले छोटा सा विवरण भेज सकता है और काम से मेल खाने पर ही पूरी फ़ाइल पढ़ सकता है। बाकी कॉल में टोकन बचते हैं। जब पूरे निर्देश भेजे जाते हैं, तब उनके टोकन लगते हैं।|Har call mein poori skill bhejna zaroori nahi hai. App pehle chhota sa description bhej sakta hai aur task match hone par hi poori file load kar sakta hai. Baaki calls mein tokens bachte hain. Jab poori instructions bhejte hain, unke tokens lagte hain.",
    )


def loading_question(question):
    return "500" in question and efficiency_goal(question)


def assessment_target(s, question):
    """Use a narrower answer key for the specific task when one is available."""
    card = s["cards"][s["skill"]]
    if s["kind"] != "skills":
        return card["rubric"]
    if s["skill"] == "0":
        if loading_question(question):
            return "Translation alone needs none of the code review instructions. Selective loading can save input tokens."
        if question == tr(s["language"], card["probe"]):
            return (
                "This is a storage question only. A file, the skill or saved instructions are sufficient. "
                "The prompt of the previous chat alone is not persistent storage. Distinguish the stored source from run-time context."
            )
        if s["phase"] in ("open", "contrast"):
            return [
                "Reusability across tasks is sufficient. A one-off prompt applies to the current context.",
                "One benefit is enough, such as invoking the skill again or avoiding retyping.",
                "Sharing the same skill or file is sufficient. No extra steps required.",
                "Moving instructions to a file does not update weights. They are provided as context at runtime, not training.",
            ][s["case"]]
    return card["rubric"]
