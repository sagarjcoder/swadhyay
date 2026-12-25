"""Lesson language, writing system and speech support are separate choices."""

from typing import Literal, NamedTuple

Language = Literal[
    "en", "hi", "mix", "bn", "gu", "kn", "ml", "mr", "or", "pa", "ta", "te", "as"
]


class Locale(NamedTuple):
    name: str
    script: str
    letters: str
    greeting: str
    speech: str | None


LOCALES: dict[Language, Locale] = {
    "en": Locale(
        "English", "Latin", "[A-Za-z]", "What would you like to learn today?", "en-IN"
    ),
    "hi": Locale("Hindi", "Devanagari", "[अ-ह]", "आज आप क्या सीखना चाहते हैं?", "hi-IN"),
    "mix": Locale(
        "Hinglish", "Latin", "[A-Za-z]", "Aaj aap kya seekhna chahte hain?", "hi-IN"
    ),
    "bn": Locale("Bengali", "Bengali", "[অ-হ]", "আজ আপনি কী শিখতে চান?", "bn-IN"),
    "gu": Locale("Gujarati", "Gujarati", "[અ-હ]", "આજે તમે શું શીખવા માંગો છો?", "gu-IN"),
    "kn": Locale("Kannada", "Kannada", "[ಅ-ಹ]", "ಇಂದು ನೀವು ಏನು ಕಲಿಯಲು ಬಯಸುತ್ತೀರಿ?", "kn-IN"),
    "ml": Locale(
        "Malayalam", "Malayalam", "[അ-ഹ]", "ഇന്ന് നിങ്ങൾ എന്താണ് പഠിക്കാൻ ആഗ്രഹിക്കുന്നത്?", "ml-IN"
    ),
    "mr": Locale(
        "Marathi", "Devanagari", "[अ-हळ]", "आज तुम्हाला काय शिकायचं आहे?", "mr-IN"
    ),
    # Saaras and browsers use or-IN. Bulbul uses od-IN.
    "or": Locale("Odia", "Odia", "[ଅ-ହ]", "ଆଜି ଆପଣ କ’ଣ ଶିଖିବାକୁ ଚାହୁଁଛନ୍ତି?", "od-IN"),
    "pa": Locale("Punjabi", "Gurmukhi", "[ਅ-ਹ]", "ਅੱਜ ਤੁਸੀਂ ਕੀ ਸਿੱਖਣਾ ਚਾਹੁੰਦੇ ਹੋ?", "pa-IN"),
    "ta": Locale(
        "Tamil", "Tamil", "[அ-ஹ]", "இன்று நீங்கள் என்ன கற்றுக்கொள்ள விரும்புகிறீர்கள்?", "ta-IN"
    ),
    "te": Locale(
        "Telugu", "Telugu", "[అ-హ]", "ఈ రోజు మీరు ఏమి నేర్చుకోవాలనుకుంటున్నారు?", "te-IN"
    ),
    "as": Locale("Assamese", "Assamese", "[অ-হৰৱ]", "আজি আপুনি কি শিকিব বিচাৰে?", None),
}
LANG = {key: item.name for key, item in LOCALES.items()}
BY_NAME = {item.name: item for item in LOCALES.values()}

# Native labels when switching an existing authored lesson or opening during a model outage.
LESSON_TEXT = {
    "bn": {
        "Go to the questions": "প্রশ্নগুলোতে যান",
        "Skip": "বাদ দিন",
        "Hint": "ইঙ্গিত",
        "Show answer": "উত্তর দেখান",
        "Newton’s third law": "নিউটন-এর তৃতীয় সূত্র",
        "Force size": "ফোর্স সাইজ",
        "Interacting objects": "পারস্পরিক ক্রিয়াশীল বস্তু",
        "Force direction": "ফোর্স-এর দিক",
        "Mass and acceleration": "ভর এবং ত্বরণ",
        "Instructions vs skills": "নির্দেশনা বনাম স্কিল",
        "Discovery": "আবিষ্কার",
        "Tools and permissions": "টুলস এবং পারমিশন",
        "Choosing a workflow": "কখন একটি স্কিল ব্যবহার করবেন",
        "SKILL.md and direct prompts": "SKILL.md এবং সরাসরি প্রম্পট",
        "What do you already know about this topic?": "এই বিষয় সম্পর্কে আপনি আগে থেকেই কী জানেন?",
        "Let's start with what you know.": "আপনার যা জানা আছে তা দিয়েই শুরু করা যাক।",
    },
    "gu": {
        "Go to the questions": "પ્રશ્નો પર જાઓ",
        "Skip": "સ્કીપ કરો",
        "Hint": "હિન્ટ",
        "Show answer": "જવાબ બતાવો",
        "Newton’s third law": "ન્યૂટનની ત્રીજી ગતિનો નિયમ",
        "Force size": "ફોર્સ સાઇઝ",
        "Interacting objects": "પરસ્પર ક્રિયા કરતી વસ્તુઓ",
        "Force direction": "ફોર્સની દિશા",
        "Mass and acceleration": "દળ અને પ્રવેગ",
        "Instructions vs skills": "સૂચનાઓ વિરુદ્ધ SKILLs",
        "Discovery": "ડિસ્કવરી",
        "Tools and permissions": "ટૂલ્સ અને પરમિશન્સ",
        "Choosing a workflow": "SKILL નો ઉપયોગ ક્યારે કરવો",
        "SKILL.md and direct prompts": "SKILL.md અને ડાયરેક્ટ પ્રોમ્પ્ટ્સ",
        "What do you already know about this topic?": "તમે આ વિષય વિશે પહેલેથી શું જાણો છો?",
        "Let's start with what you know.": "ચાલો તમને જે ખબર છે તેનાથી શરૂઆત કરીએ.",
    },
    "kn": {
        "Go to the questions": "ಪ್ರಶ್ನೆಗಳಿಗೆ ಹೋಗಿ",
        "Skip": "ಬಿಟ್ಟುಬಿಡಿ",
        "Hint": "ಸುಳಿವು",
        "Show answer": "ಉತ್ತರವನ್ನು ತೋರಿಸಿ",
        "Newton’s third law": "ನ್ಯೂಟನ್‌ನ ಮೂರನೇ ನಿಯಮ",
        "Force size": "ಬಲದ ಗಾತ್ರ",
        "Interacting objects": "ಸಂವಹನ ನಡೆಸುವ ವಸ್ತುಗಳು",
        "Force direction": "ಬಲದ ದಿಕ್ಕು",
        "Mass and acceleration": "ದ್ರವ್ಯರಾಶಿ ಮತ್ತು ವೇಗೋತ್ಕರ್ಷ",
        "Instructions vs skills": "ಸೂಚನೆಗಳು vs ಕೌಶಲ್ಯಗಳು",
        "Discovery": "ಶೋಧನೆ",
        "Tools and permissions": "ಉಪಕರಣಗಳು ಮತ್ತು ಅನುಮತಿಗಳು",
        "Choosing a workflow": "ಕೌಶಲ್ಯವನ್ನು ಯಾವಾಗ ಬಳಸಬೇಕು",
        "SKILL.md and direct prompts": "SKILL.md ಮತ್ತು ನೇರ ಪ್ರಾಂಪ್ಟ್‌ಗಳು",
        "What do you already know about this topic?": "ಈ ವಿಷಯದ ಬಗ್ಗೆ ನಿಮಗೆ ಈಗಾಗಲೇ ಏನು ತಿಳಿದಿದೆ?",
        "Let's start with what you know.": "ನಿಮಗೆ ತಿಳಿದಿರುವುದರಿಂದ ಪ್ರಾರಂಭಿಸೋಣ.",
    },
    "ml": {
        "Go to the questions": "ചോദ്യങ്ങളിലേക്ക് പോകുക",
        "Skip": "ഒഴിവാക്കുക",
        "Hint": "സൂചന",
        "Show answer": "ഉത്തരം കാണിക്കുക",
        "Newton’s third law": "ന്യൂട്ടണന്റെ മൂന്നാം നിയമം",
        "Force size": "ബലത്തിന്റെ വലുപ്പം",
        "Interacting objects": "ഇടപഴകുന്ന വസ്തുക്കൾ",
        "Force direction": "ബലത്തിന്റെ ദിശ",
        "Mass and acceleration": "പിണ്ഡവും ത്വരനവും",
        "Instructions vs skills": "നിർദ്ദേശങ്ങളും സ്കില്ലുകളും",
        "Discovery": "കണ്ടെത്തൽ",
        "Tools and permissions": "ടൂളുകളും പെർമിഷനുകളും",
        "Choosing a workflow": "എപ്പോൾ ഒരു സ്കിൽ ഉപയോഗിക്കണം",
        "SKILL.md and direct prompts": "SKILL.md-ഉം നേരിട്ടുള്ള പ്രോംപ്റ്റുകളും",
        "What do you already know about this topic?": "ഈ വിഷയത്തെക്കുറിച്ച് നിങ്ങൾക്ക് ഇതിനകം എന്തറിയാം?",
        "Let's start with what you know.": "നിങ്ങൾക്ക് അറിയാവുന്ന കാര്യങ്ങളിൽ നിന്ന് തുടങ്ങാം.",
    },
    "mr": {
        "Go to the questions": "प्रश्नांकडे जा",
        "Skip": "टाळा",
        "Hint": "इशारा",
        "Show answer": "उत्तर दाखवा",
        "Newton’s third law": "न्यूटनचा तिसरा नियम",
        "Force size": "फोर्स आकार",
        "Interacting objects": "परस्परसंवाद साधणाऱ्या वस्तू",
        "Force direction": "फोर्सची दिशा",
        "Mass and acceleration": "वस्तुमान आणि प्रवेग",
        "Instructions vs skills": "सूचना विरुद्ध स्किल्स",
        "Discovery": "शोध",
        "Tools and permissions": "टूल्स आणि परवानग्या",
        "Choosing a workflow": "स्किल कधी वापरावी",
        "SKILL.md and direct prompts": "SKILL.md आणि थेट प्रॉम्प्ट्स",
        "What do you already know about this topic?": "या विषयाबद्दल तुम्हाला आधीपासून काय माहिती आहे?",
        "Let's start with what you know.": "तुम्हाला जे माहित आहे त्यापासून सुरुवात करूया.",
    },
    "or": {
        "Go to the questions": "ପ୍ରଶ୍ନଗୁଡ଼ିକୁ ଯାଆନ୍ତୁ",
        "Skip": "ଛାଡ଼ନ୍ତୁ",
        "Hint": "ସୂଚନା",
        "Show answer": "ଉତ୍ତର ଦେଖାନ୍ତୁ",
        "Newton’s third law": "ନ୍ୟୁଟନ୍‌ଙ୍କ ତୃତୀୟ ନିୟମ",
        "Force size": "ଫୋର୍ସ ସାଇଜ୍",
        "Interacting objects": "ପାରସ୍ପରିକ କ୍ରିୟା କରୁଥିବା ବସ୍ତୁ",
        "Force direction": "ଫୋର୍ସ ଦିଗ",
        "Mass and acceleration": "ବସ୍ତୁତ୍ୱ ଏବଂ ତ୍ୱରଣ",
        "Instructions vs skills": "ନିର୍ଦ୍ଦେଶ ବନାମ ଦକ୍ଷତା",
        "Discovery": "ଆବିଷ୍କାର",
        "Tools and permissions": "ଟୁଲ୍ ଏବଂ ଅନୁମତି",
        "Choosing a workflow": "କେବେ ଏକ SKILL ବ୍ୟବହାର କରିବେ",
        "SKILL.md and direct prompts": "SKILL.md ଏବଂ ସିଧାସଳଖ ପ୍ରମ୍ପ୍ଟ",
        "What do you already know about this topic?": "ଏହି ବିଷୟ ବିଷୟରେ ଆପଣ ପୂର୍ବରୁ କ'ଣ ଜାଣନ୍ତି?",
        "Let's start with what you know.": "ଆପଣ ଯାହା ଜାଣନ୍ତି ସେଥିରୁ ଆରମ୍ଭ କରିବା।",
    },
    "pa": {
        "Go to the questions": "ਸਵਾਲਾਂ 'ਤੇ ਜਾਓ",
        "Skip": "ਛੱਡੋ",
        "Hint": "ਇਸ਼ਾਰਾ",
        "Show answer": "ਜਵਾਬ ਦਿਖਾਓ",
        "Newton’s third law": "ਨਿਊਟਨ ਦਾ ਤੀਜਾ ਨਿਯਮ",
        "Force size": "ਫੋਰਸ ਸਾਈਜ਼",
        "Interacting objects": "ਇੰਟਰਐਕਟਿੰਗ ਆਬਜੈਕਟਸ",
        "Force direction": "ਫੋਰਸ ਦਿਸ਼ਾ",
        "Mass and acceleration": "ਮਾਸ ਅਤੇ ਐਕਸਲਰੇਸ਼ਨ",
        "Instructions vs skills": "ਹਦਾਇਤਾਂ ਬਨਾਮ ਸਕਿੱਲਜ਼",
        "Discovery": "ਡਿਸਕਵਰੀ",
        "Tools and permissions": "ਟੂਲਜ਼ ਅਤੇ ਪਰਮਿਸ਼ਨਜ਼",
        "Choosing a workflow": "ਸਕਿੱਲ ਕਦੋਂ ਵਰਤਣੀ ਹੈ",
        "SKILL.md and direct prompts": "SKILL.md ਅਤੇ ਸਿੱਧੀਆਂ ਪ੍ਰੌਮਪਟਸ",
        "What do you already know about this topic?": "ਤੁਸੀਂ ਇਸ ਵਿਸ਼ੇ ਬਾਰੇ ਪਹਿਲਾਂ ਤੋਂ ਕੀ ਜਾਣਦੇ ਹੋ?",
        "Let's start with what you know.": "ਆਓ ਉਸ ਤੋਂ ਸ਼ੁਰੂ ਕਰੀਏ ਜੋ ਤੁਸੀਂ ਜਾਣਦੇ ਹੋ।",
    },
    "ta": {
        "Go to the questions": "கேள்விகளுக்குச் செல்லவும்",
        "Skip": "தவிர்க்கவும்",
        "Hint": "குறிப்பு",
        "Show answer": "பதிலைக் காட்டு",
        "Newton’s third law": "நியூட்டனின் மூன்றாம் விதி",
        "Force size": "விசை அளவு",
        "Interacting objects": "தொடர்பு கொள்ளும் பொருட்கள்",
        "Force direction": "விசையின் திசை",
        "Mass and acceleration": "நிறை மற்றும் முடுக்கம்",
        "Instructions vs skills": "வழிமுறைகள் vs SKILL.md",
        "Discovery": "கண்டுபிடிப்பு",
        "Tools and permissions": "கருவிகள் மற்றும் அனுமதிகள்",
        "Choosing a workflow": "எப்போது SKILL.md-ஐப் பயன்படுத்த வேண்டும்",
        "SKILL.md and direct prompts": "SKILL.md மற்றும் நேரடி தூண்டுதல்கள்",
        "What do you already know about this topic?": "இந்தத் தலைப்பைப் பற்றி உங்களுக்கு ஏற்கனவே என்ன தெரியும்?",
        "Let's start with what you know.": "உங்களுக்குத் தெரிந்தவற்றில் இருந்து தொடங்குவோம்.",
    },
    "te": {
        "Go to the questions": "ప్రశ్నలకు వెళ్లండి",
        "Skip": "వదిలేయండి",
        "Hint": "హింట్",
        "Show answer": "సమాధానాన్ని చూపించు",
        "Newton’s third law": "న్యూటన్ మూడవ నియమం",
        "Force size": "బలం పరిమాణం",
        "Interacting objects": "పరస్పర చర్య జరిపే వస్తువులు",
        "Force direction": "బలం దిశ",
        "Mass and acceleration": "ద్రవ్యరాశి మరియు త్వరణం",
        "Instructions vs skills": "సూచనలు vs నైపుణ్యాలు",
        "Discovery": "డిస్కవరీ",
        "Tools and permissions": "టూల్స్ మరియు అనుమతులు",
        "Choosing a workflow": "నైపుణ్యాన్ని ఎప్పుడు ఉపయోగించాలి",
        "SKILL.md and direct prompts": "SKILL.md మరియు డైరెక్ట్ ప్రాంప్ట్‌లు",
        "What do you already know about this topic?": "ఈ అంశం గురించి మీకు ఇప్పటికే ఏమి తెలుసు?",
        "Let's start with what you know.": "మీకు తెలిసిన దానితో ప్రారంభిద్దాం.",
    },
    "as": {
        "Go to the questions": "প্ৰশ্নবোৰলৈ যাওক",
        "Skip": "বাদ দিয়ক",
        "Hint": "ইংগিত",
        "Show answer": "উত্তৰ দেখুৱাওক",
        "Newton’s third law": "নিউটনৰ তৃতীয় সূত্ৰ",
        "Force size": "বলৰ আকাৰ",
        "Interacting objects": "পাৰস্পৰিক ক্ৰিয়াশীল বস্তু",
        "Force direction": "বলৰ দিশ",
        "Mass and acceleration": "ভৰ আৰু ত্বৰণ",
        "Instructions vs skills": "নিৰ্দেশনা বনাম SKILL",
        "Discovery": "আৱিষ্কাৰ",
        "Tools and permissions": "সঁজুলি আৰু অনুমতি",
        "Choosing a workflow": "কেতিয়া SKILL ব্যৱহাৰ কৰিব",
        "SKILL.md and direct prompts": "SKILL.md আৰু প্ৰত্যক্ষ প্ৰম্পট",
        "What do you already know about this topic?": "এই বিষয়টোৰ বিষয়ে আপুনি ইতিমধ্যে কি জানে?",
        "Let's start with what you know.": "আপুনি যি জানে তাৰ পৰাই আৰম্ভ কৰোঁ আহক।",
    },
}
