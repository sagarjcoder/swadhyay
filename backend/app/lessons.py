"""Reviewed content. Stable identifiers keep evidence independent of language."""

from .languages import LESSON_TEXT


def tr(language, text):
    parts = text.split("|")
    if len(parts) != 3:
        return text
    if language in LESSON_TEXT:
        return LESSON_TEXT[language].get(parts[0], parts[0])
    return parts[{"hi": 1, "mix": 2}.get(language, 0)]


# Checked horizontal acceleration magnitudes for an isolated pair of skaters.
SKATER_EXAMPLE = (
    "On smooth ice, two skaters push on each other with 60 N each. "
    "Using a = F / m, the 30 kg skater accelerates at 2 m/s² and the 60 kg skater at 1 m/s². "
    "The forces are equal in size even though the accelerations differ.|"
    "चिकनी बर्फ़ पर दो स्केटर एक दूसरे पर 60 न्यूटन का बल लगाते हैं। "
    "a = F / m से 30 किलो वाले का त्वरण 2 मीटर प्रति सेकंड वर्ग और 60 किलो वाले का 1 मीटर प्रति सेकंड वर्ग है। "
    "त्वरण अलग हैं लेकिन बल का परिमाण बराबर है।|"
    "Smooth ice par do skaters ek doosre ko 60 N se push karte hain. "
    "a = F / m se 30 kg waale ka acceleration 2 m/s² aur 60 kg waale ka 1 m/s² hai. "
    "Acceleration alag hai lekin force ka magnitude same hai."
)


# Each scenario has a matched question and answer for each skill.
SKILLS = {
    "force": {
        "title": "Force size|बल का परिमाण|Force ka size",
        "rubric": "The two contact forces are equal in magnitude. Neither body exerts a greater force.",
        "hint": "Think of two spring scales hooked together. Could one pull harder without the other feeling it?|दो स्प्रिंग तराज़ू एक दूसरे से जुड़े हैं। क्या एक पर खिंचाव ज़्यादा हो सकता है?|Do spring scales jude hain. Kya ek par pull zyada ho sakta hai?",
        "answer": "Both feel equal force. Each pushes the other just as hard.|दोनों पर बराबर बल लगता है। हर एक दूसरे को उतने ही बल से धकेलता है।|Dono par equal force lagta hai. Dono ek doosre ko utna hi push karte hain.",
        "options": [
            "A truck and a bicycle collide. Which feels the greater force?|ट्रक और साइकिल की टक्कर में किस पर ज़्यादा बल लगता है?|Truck aur cycle ki takkar mein kis par zyada force lagta hai?",
            "Two skaters push apart. Does the heavier skater exert more force?|दो स्केटर एक दूसरे को धक्का देते हैं। क्या भारी स्केटर ज़्यादा बल लगाता है?|Do skaters push karte hain. Kya heavy skater zyada force lagata hai?",
            "Two boats push apart. One pushes the other east with 45 N. What force would a sensor on the first boat measure, and why?|दो नावें एक दूसरे को धकेलती हैं। पहली नाव दूसरी को पूर्व की ओर 45 न्यूटन के बल से धकेलती है। पहली नाव का सेंसर कितना बल मापेगा और क्यों?|Do boats alag hoti hain. Pehli boat doosri ko east ki taraf 45 N se push karti hai. Pehli boat ka sensor kitna force dikhayega aur kyun?",
            "A crash simulation reports 80 N on one cart and 50 N on the other at the same instant. Can both contact readings be right?|टक्कर में एक ही क्षण पर एक गाड़ी पर 80 N और दूसरी पर 50 N संपर्क बल दिखता है। क्या दोनों माप सही हैं?|Collision mein same instant par 80 N aur 50 N contact force dikhe. Kya dono readings sahi hain?",
        ],
    },
    "objects": {
        "title": "Interacting objects|दोनों वस्तुएँ|Dono objects",
        "rubric": "Each member of the pair acts on a different object, so they do not cancel on one object.",
        "hint": "Draw a separate circle around each object. Where does each push land?|हर वस्तु के चारों ओर अलग घेरा बनाओ। कौन सा धक्का किस पर लगा?|Har object ko alag circle karo. Kaunsa push kis par laga?",
        "answer": "The forces act on different objects, so they cannot cancel on either one.|दोनों बल अलग-अलग वस्तुओं पर लगते हैं इसलिए किसी एक पर रद्द नहीं होते।|Forces alag objects par hain, isliye ek object par cancel nahi hote.",
        "options": [
            "Why don’t the two pushes in the collision cancel on the bicycle?|टक्कर में दोनों धक्के साइकिल पर एक दूसरे को रद्द क्यों नहीं करते?|Cycle par dono pushes cancel kyun nahi hote?",
            "A skater pushes a friend. Which body feels each of the two pushes?|एक स्केटर दोस्त को धक्का देता है। दोनों धक्के किस-किस पर लगते हैं?|Ek skater dost ko push karta hai. Dono pushes kis par lagte hain?",
            "Two boats push each other. Why can each boat still move?|दो नावें एक दूसरे को धकेलती हैं। फिर भी हर नाव क्यों चल सकती है?|Boats ke pushes cancel kyun nahi hote?",
            "Why would plotting both contact forces on a single cart’s free-body diagram be an error?|एक गाड़ी के बल आरेख में दोनों संपर्क बल दिखाना गलत क्यों होगा?|Ek cart ke free-body diagram mein dono contact forces kyun nahi aate?",
        ],
    },
    "direction": {
        "title": "Force direction|बल की दिशा|Force direction",
        "rubric": "The other force points in the opposite direction (left for a rightward push).",
        "hint": "Imagine the motion of your hand when you press against a wall.|दीवार पर हाथ दबाने पर हाथ पर लगे धक्के के बारे में सोचो।|Wall ko push karte waqt haath par push socho.",
        "answer": "The other force points the opposite way. A rightward push pairs with a leftward push.|दूसरा बल उल्टी दिशा में है। दाईं ओर के धक्के के साथ बाईं ओर का धक्का लगता है।|Doosra force opposite direction mein hai. Right ka pair left hai.",
        "options": [
            "The truck pushes the bicycle to the right. Which way does the bicycle push back?|ट्रक साइकिल को दाईं ओर धकेलता है। साइकिल ट्रक को किस ओर धकेलेगी?|Truck cycle ko right push karta hai. Cycle truck ko kis taraf push karegi?",
            "You push a skater right. Which way do they push you?|तुम स्केटर को दाईं ओर धकेलते हो। वह तुम्हें किस ओर धकेलता है?|Skater ko right push kiya. Tumhe kis taraf push milega?",
            "One boat pushes the other to the right. Which way is the reaction?|एक नाव दूसरी को दाईं ओर धकेलती है। प्रतिक्रिया की दिशा क्या है?|Boat right push karti hai. Reaction kis taraf hai?",
            "One sensor measures a contact force along +x. What direction should the paired sensor measure in the same frame?|एक सेंसर +x में बल दिखाता है। उसी संदर्भ में दूसरा किस दिशा में बल दिखाएगा?|Ek sensor +x dikhata hai. Same frame mein pair ki direction kya hai?",
        ],
    },
    "mass": {
        "title": "Mass and acceleration|द्रव्यमान और त्वरण|Mass aur acceleration",
        "rubric": "For equal force magnitudes a=F/m. Less mass means greater acceleration. With half the mass the acceleration doubles.",
        "hint": "Hold force fixed in a = F / m. What changes as mass falls?|a = F / m में बल स्थिर है। द्रव्यमान कम हो तो क्या बदलेगा?|a = F / m mein force same hai. Mass kam ho toh kya badlega?",
        "answer": "With the same force, less mass means greater acceleration. Half the mass gives twice the acceleration.|समान बल पर कम द्रव्यमान का मतलब अधिक त्वरण है। आधे द्रव्यमान पर दोगुना त्वरण होगा।|Same force par kam mass ka matlab zyada acceleration. Half mass par double acceleration.",
        "options": [
            "Why does the bicycle change speed more quickly under the same force?|समान बल लगने पर साइकिल की चाल ज़्यादा तेज़ी से क्यों बदलती है?|Same force par cycle ki speed jaldi kyun badalti hai?",
            "One skater has half the mass of the other. How do their accelerations compare during the push?|एक स्केटर का द्रव्यमान दूसरे से आधा है। धक्के के दौरान दोनों के त्वरण की तुलना कैसे करोगे?|Ek skater ka mass half hai. Push ke waqt accelerations kaise compare honge?",
            "Two boats push apart in still water. Why does the lighter one accelerate more?|शांत पानी में दो नावें अलग होती हैं। हल्की नाव का त्वरण ज़्यादा क्यों है?|Do boats push karti hain. Light boat ka acceleration zyada kyun hai?",
            "Two isolated carts have a 2:1 mass ratio. How do their acceleration magnitudes compare during contact, and why?|दो गाड़ियों के द्रव्यमान 2:1 हैं। संपर्क में उनके त्वरण का अनुपात क्या है और क्यों?|Do carts ka mass ratio 2:1 hai. Contact mein acceleration ratio kya hoga aur kyun?",
        ],
    },
}
CASES = ["collision", "skaters", "boats", "simulation"]

CHOICES = {
    "force": [
        "The bicycle|साइकिल|Cycle",
        "The truck|ट्रक|Truck",
        "Both feel equal force|दोनों पर बराबर बल|Dono par same force",
    ],
    "objects": [
        "They act on one object|एक ही वस्तु पर|Ek hi object par",
        "They act on different objects|अलग-अलग वस्तुओं पर|Alag objects par",
    ],
    "direction": [
        "Left (−x)|बाईं ओर (−x)|Left (−x)",
        "Right (+x)|दाईं ओर (+x)|Right (+x)",
    ],
    "mass": [
        "Less mass, greater acceleration|कम द्रव्यमान, अधिक त्वरण|Kam mass, zyada acceleration",
        "Less mass, less acceleration|कम द्रव्यमान, कम त्वरण|Kam mass, kam acceleration",
    ],
}


def choices(skill, case, language):
    labels = CHOICES[skill]
    if skill == "force" and case:
        labels = [
            "One force is larger|एक बल ज़्यादा है|Ek force zyada hai",
            "Both are zero|दोनों शून्य हैं|Dono zero hain",
            "The forces must be equal|दोनों बराबर होने चाहिए|Dono equal honge",
        ]
    if skill == "mass" and case in (1, 3):
        labels = [
            "Half the mass, twice the acceleration|आधा द्रव्यमान, दोगुना त्वरण|Half mass, double acceleration",
            "Both accelerate equally|दोनों का त्वरण समान है|Same acceleration",
        ]
    return [tr(language, x) for x in labels]


CORRECT = {"force": 2, "objects": 1, "direction": 0, "mass": 0}
