"""Word lists for the offline extractor: common Indian home-cooking ingredients, units and verbs.

Covers English, romanised Hindi and Devanagari (Amazon Transcribe returns hi-IN in Devanagari).
"""

from __future__ import annotations

import re

# canonical name -> aliases (regex fragments, matched on whole words, case-insensitive)
INGREDIENTS: dict[str, tuple[str, ...]] = {
    "Ginger-garlic paste": (r"ginger[\s-]garlic\s+paste", r"adrak[\s-]+(?:lehsun|lahsun)(?:\s+ka)?\s+paste", r"अदरक[\s-]+लहसुन(?:\s+का)?\s+पेस्ट"),
    "Red chilli powder": (r"red\s+chill?i(?:es)?(?:\s+powder)?", r"lal\s+mirch(?:\s+powder)?", r"लाल\s+मिर्च(?:\s+पाउडर)?", r"kashmiri\s+mirch"),
    "Green chilli": (r"green\s+chill?i(?:es|s)?", r"hari\s+mirch(?:ein|e)?", r"हरी\s+मिर्च(?:ें)?"),
    "Black pepper": (r"black\s+pepper", r"kali\s+mirch", r"काली\s+मिर्च"),
    "Coriander powder": (r"coriander\s+powder", r"dhan(?:i|iy)a\s+powder", r"धनिया\s+पाउडर"),
    "Coriander leaves": (r"coriander(?:\s+leaves)?", r"cilantro", r"hara\s+dhan(?:i|iy)a", r"dhan(?:i|iy)a\s+patt(?:a|i|e)", r"हरा\s+धनिया", r"धनिया"),
    "Garam masala": (r"garam\s+masala", r"गरम\s+मसाला"),
    "Kasuri methi": (r"kasuri\s+methi", r"कसूरी\s+मेथी"),
    "Cumin seeds": (r"cumin(?:\s+seeds)?", r"jeera", r"zeera", r"jira", r"जीरा"),
    "Mustard seeds": (r"mustard\s+seeds", r"rai", r"sarson\s+(?:ke\s+)?daane", r"राई"),
    "Turmeric": (r"turmeric(?:\s+powder)?", r"haldi", r"हल्दी"),
    "Asafoetida": (r"asafoetida", r"hing", r"heeng", r"हींग"),
    "Curry leaves": (r"curry\s+leaves", r"ka?dh?i\s+patt(?:a|e)", r"करी\s+पत्त(?:ा|े)"),
    "Bay leaf": (r"bay\s+lea(?:f|ves)", r"tej\s+patt(?:a|e)", r"तेज\s+पत्त(?:ा|े)"),
    "Cardamom": (r"cardamoms?", r"elaichi", r"ilaichi", r"इलायची"),
    "Cloves": (r"cloves(?!\s+of\s+garlic)", r"laung", r"लौंग"),
    "Cinnamon": (r"cinnamon", r"dalchini", r"दालचीनी"),
    "Salt": (r"salt", r"namak", r"नमक"),
    "Sugar": (r"sugar", r"cheeni", r"chini", r"shakkar", r"चीनी", r"शक्कर"),
    "Jaggery": (r"jaggery", r"gur", r"गुड़"),
    "Onion": (r"onions?", r"py(?:aa|a)(?:z|j)", r"kanda", r"प्याज़?"),
    "Tomato": (r"tomato(?:es)?", r"tamatar", r"टमाटर"),
    "Ginger": (r"ginger", r"adrak", r"अदरक"),
    "Garlic": (r"garlic", r"l(?:e|a)hsun", r"लहसुन"),
    "Potato": (r"potato(?:es)?", r"aa?loo?", r"आलू"),
    "Peas": (r"peas", r"matar", r"मटर"),
    "Cauliflower": (r"cauliflower", r"gobh?i", r"गोभी"),
    "Spinach": (r"spinach", r"palak", r"पालक"),
    "Paneer": (r"paneer", r"पनीर"),
    "Chickpeas": (r"chickpeas", r"chh?ole", r"kabuli\s+chana", r"छोले"),
    "Toor dal": (r"(?:toor|tuvar|arhar)\s+da(?:a)?l", r"(?:तुअर|अरहर)\s+दाल"),
    "Moong dal": (r"moong\s+da(?:a)?l", r"मूंग\s+दाल"),
    "Chana dal": (r"chana\s+da(?:a)?l", r"चना\s+दाल"),
    "Rice": (r"rice", r"chawal", r"चावल"),
    "Wheat flour": (r"wheat\s+flour", r"aa?tta", r"आटा"),
    "Gram flour": (r"gram\s+flour", r"besan", r"बेसन"),
    "Semolina": (r"semolina", r"soo?ji", r"rava", r"सूजी"),
    "Ghee": (r"ghee", r"घी"),
    "Butter": (r"butter", r"makkh?an", r"मक्खन"),
    "Oil": (r"(?:mustard\s+|sarson\s+(?:ka\s+)?)?oil", r"tel", r"तेल"),
    "Water": (r"water", r"pa(?:a)?ni", r"पानी"),
    "Milk": (r"milk", r"doo?dh", r"दूध"),
    "Curd": (r"curd", r"yogh?urt", r"dahi", r"दही"),
    "Cream": (r"cream", r"malai", r"मलाई"),
    "Lemon": (r"lemon(?:\s+juice)?", r"nimbu", r"neembu", r"नींबू"),
    "Tamarind": (r"tamarind", r"imli", r"इमली"),
    "Coconut": (r"coconut", r"nariyal", r"नारियल"),
    "Egg": (r"eggs?", r"and(?:a|e)", r"अंड(?:ा|े)"),
    "Chicken": (r"chicken", r"murgh?", r"चिकन"),
    "Cashews": (r"cashews?", r"kaju", r"काजू"),
    "Peanuts": (r"peanuts?", r"moong\s*phali", r"मूंगफली"),
    "Tea leaves": (r"tea\s+leaves", r"chai\s+patt(?:i|ee)", r"चाय\s+पत्ती"),
    "Saffron": (r"saffron", r"kesar", r"केसर"),
    "Baking soda": (r"baking\s+soda", r"meetha\s+soda", r"खाने\s+का\s+सोडा"),
    "Fenugreek seeds": (r"fenugreek\s+seeds", r"methi\s+da(?:a)?na", r"मेथी\s+दाना"),
    # Generic dal last, and never the verb "daal do / daal ke" (to add).
    "Dal": (r"dal(?!\s+(?:do|de|dena|dijiye|ke|kar|dein|di|diya|denge|lo|le|lena|dete))",
            r"दाल(?!\s+(?:दो|दें|के|कर|दिया|दीजिए))"),
}

COUNTABLE = {"Onion", "Tomato", "Green chilli", "Potato", "Egg", "Bay leaf", "Cardamom", "Cloves", "Lemon", "Cauliflower"}

NUMBER_WORDS: dict[str, float] = {
    # multi-word amounts first in meaning; the regex tries longer alternatives first
    "half a": 0.5, "half an": 0.5, "a half": 0.5, "one and a half": 1.5, "a quarter": 0.25, "quarter of a": 0.25,
    "half": 0.5, "quarter": 0.25, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "ten": 10, "a": 1, "an": 1,
    "aadha": 0.5, "adha": 0.5, "aadhi": 0.5, "adhi": 0.5, "pauna": 0.75, "sawa": 1.25, "dedh": 1.5, "derh": 1.5,
    "dhai": 2.5, "dhaai": 2.5, "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "che": 6, "saat": 7, "aath": 8, "das": 10, "dus": 10,
    "आधा": 0.5, "आधी": 0.5, "डेढ़": 1.5, "ढाई": 2.5, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5,
}

# unit regex fragment -> (canonical unit, needs confirmation, assumption)
UNITS: tuple[tuple[str, str, bool, str | None], ...] = (
    (r"(?:chh?ota|chhote|small)\s+(?:chamm?a?ch|spoons?)|tea\s*spoons?|tsp", "tsp", False, None),
    (r"(?:bada|bade|big|large)\s+(?:chamm?a?ch|spoons?)|table\s*spoons?|tbsp", "tbsp", False, None),
    (r"chamm?a?ch|chammuch|spoons?|चम्मच", "tbsp", True, "'Spoon' was read as a tablespoon; it may mean a teaspoon."),
    (r"cups?|कप", "cup", False, None),
    (r"katori(?:yan|yaan)?|कटोरी", "katori", True, "A katori is a small bowl, usually about 3/4 to 1 cup."),
    (r"glass(?:es)?|gilaas|गिलास", "glass", True, "A glass is usually about 200-250 ml."),
    (r"grams?|gms?|grm?s?|gr|g|ग्राम", "g", False, None),
    (r"kilo(?:grams?)?|kgs?|किलो", "kg", False, None),
    (r"ml|millilit(?:re|er)s?", "ml", False, None),
    (r"lit(?:re|er)s?|l", "l", False, None),
    (r"inch(?:es)?(?:\s+ka\s+tukda)?|इंच", "inch", False, None),
    (r"kali(?:yan|yaan)?|कली", "clove", False, None),
    (r"cloves?(?=\s+of\s+garlic)", "clove", False, None),
    (r"pieces?|tukd(?:a|e)|टुकड़े?", "piece", False, None),
    (r"sprigs?|dandi", "sprig", False, None),
)

COOKING_VERBS = re.compile(
    r"(?<!\w)(?:add|put|heat|fry|saute|sauté|roast|temper|chop|cut|slice|dice|grate|boil|cook|simmer|stir|mix|knead|"
    r"roll|pour|cover|serve|garnish|wash|rinse|soak|grind|blend|wait|keep|leave|transfer|remove|drain|mash|squeeze|"
    r"sprinkle|taste|let|turn\s+off|switch\s+off|"
    r"daal(?:o|ein|en|do|dein|ke|na|te|i)?|dalo|dal\s+do|dal\s+ke|garam\s+kar|bhoo?n(?:o|na|te|ein|ke)?|bhun|tadka|"
    r"kaa?t(?:o|na|ke|ein|lo)?|ubaa?l(?:o|na|ke|ne|ein)?|paka(?:o|na|ke|ne|yein)?|pakne|chala(?:o|te|na|ke|ate)?|"
    r"mila(?:o|na|ke|yein|ein|a)?|goondh|gundh|bel(?:o|na)|dhak(?:o|na|ke|kar)?|paro(?:so|sein)|sajao|dho(?:o|na|ke|kar)?|"
    r"bhigo(?:o|na|ke|kar)?|pees(?:o|na|ke|kar)?|rakh(?:o|na|ke|dein|do)?|nikaal(?:o|na|ke|lo)?|chakh(?:o|na|ke|kar)?|"
    r"band\s+kar|"
    r"डाल|गरम\s+कर|भून|काट|उबाल|पका|चला|मिला|ढक|परोस|धो|भिगो|पीस|रख|निकाल|चख|बंद\s+कर)",
    re.IGNORECASE,
)

# Verbs that are common in chatty narration ("keep watching", "let's start") and only mean a cooking step
# when the sentence is also about the food.
WEAK_VERBS = re.compile(
    r"keep|leave|let|wait|remove|transfer|taste|turn\s+off|switch\s+off|rakh(?:o|na|ke|dein|do)?|nikaal(?:o|na|ke|lo)?|band\s+kar|रख|निकाल",
    re.IGNORECASE,
)

UTENSILS = re.compile(
    r"(?<!\w)(?:pan|kadh?ai|kadhai|wok|pressure\s+cooker|cooker|tawa|tava|lid|flame|gas|oven|bowl|plate|ladle|"
    r"spatula|pot|handi|degchi|कड़ाही|कढ़ाई|तवा|कुकर|ढक्कन|आंच)(?!\w)",
    re.IGNORECASE,
)

# Narration that isn't an instruction: options, asides, questions, sign-offs.
NARRATION = re.compile(
    r"(?<!\w)(?:you\s+can(?:\s+also)?|if\s+you\s+(?:like|want)|subscribe|comment|like\s+this\s+video|"
    r"see\s+you|bye|welcome|hello|hi\s+everyone|aap\s+chahe\s+to|agar\s+aap|equipment|cookware|sponsor\w*|"
    r"link\s+in\s+the\s+description|by\s+the\s+way)(?!\w)|\?\s*$",
    re.IGNORECASE,
)

INGREDIENT_LIST_MARKERS = re.compile(
    r"(?<!\w)(?:chahiye|chaahiye|we\s+need|you\s+need|you(?:'ll|\s+will)\s+need|ingredients|चाहिए)(?!\w)", re.IGNORECASE
)

CUE_PATTERNS: dict[str, re.Pattern[str]] = {
    "sound": re.compile(
        r"(?<!\w)(?:crackl\w*|splutter\w*|sizzl\w*|pop(?:s|ping)?|chatak\w*|awaaz|aawaz|whistles?|seeti(?:yan|yaan)?|सीटी|चटक\w*|आवाज़?)",
        re.IGNORECASE),
    "smell": re.compile(
        r"(?<!\w)(?:smell\w*|aroma\w*|fragran\w*|khush?boo|khushbu|mehak\w*|महक|खुशबू)", re.IGNORECASE),
    "look": re.compile(
        r"(?<!\w)(?:golden|brown(?:ish)?|sunehr?a|sunahra|colou?r|rang|transparent|translucent|bubbl\w*|"
        r"oil\s+(?:separates|leaves|comes)|tel\s+(?:chhod|alag|upar)\w*|thick(?:ens)?|gaadh?a|soft\s+and\s+mushy|"
        r"सुनहरा|रंग|गाढ़ा|तेल\s+छोड़\w*)",
        re.IGNORECASE),
    "feel": re.compile(r"(?<!\w)(?:soft|naa?ram|narm|smooth|sticky|firm|mulayam|नरम|मुलायम)", re.IGNORECASE),
    "taste": re.compile(r"(?<!\w)(?:taste\s+(?:and|it|once)|check\s+(?:the\s+)?(?:salt|taste)|chakh\w*|चख\w*)", re.IGNORECASE),
}

CUE_LEAD = re.compile(r"(?<!\w)(?:until|till|jab\s+tak|tab\s+tak|jab|when|जब\s+तक|जब)(?!\w)", re.IGNORECASE)

_DUR_NUM = (r"(?:\d+|one|two|three|four|five|six|seven|eight|ten|twelve|fifteen|twenty|thirty|ek|do|teen|char|chaar|"
            r"paanch|chhe|saat|aath|das|dus|pandrah|bees|aadha|dedh|एक|दो|तीन|चार|पांच|दस)")
DURATION = re.compile(
    rf"(?<!\w){_DUR_NUM}(?:\s*(?:-|to|or|se)\s*{_DUR_NUM})?\s*"
    r"(?:minutes?|mins?|minat|minute|seconds?|secs?|hours?|ghante?|whistles?|seeti(?:yan|yaan)?|मिनट|घंटे?|सीटी)(?!\w)",
    re.IGNORECASE,
)

SENTENCE_CONNECTORS = re.compile(
    r"\s+(?:(?:and\s+)?then|after\s+that|uske\s+baad|iske\s+baad|us\s+ke\s+baad|phir|fir|उसके\s+बाद|फिर)\s+",
    re.IGNORECASE,
)

DISH_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:today|aaj)\s+(?:we|i|hum|ham|main|mai)\s+(?:are\s+|am\s+|will\s+|'re\s+|'m\s+)?(?:going\s+to\s+)?"
               r"(?:make|making|cook|cooking)\s+(?P<dish>[^.,!?।]{2,50})", re.IGNORECASE),
    re.compile(r"(?:aaj|today)\s+(?:hum|ham|main|mai|मैं|हम)?\s*(?P<dish>[^.,!?।]{2,40}?)\s+"
               r"(?:banayenge|banaenge|bana\s+rah[ei]|banane|banate|banaate|banaungi|banaunga|बनाएंगे|बना\s+रह)", re.IGNORECASE),
    re.compile(r"आज\s+(?:हम|मैं)\s+(?P<dish>[^.,!?।]{2,40}?)\s+बना", re.IGNORECASE),
    re.compile(r"(?:recipe\s+(?:for|of)|how\s+to\s+make)\s+(?P<dish>[^.,!?।]{2,50})", re.IGNORECASE),
)

SERVINGS = re.compile(
    r"(?<!\w)(?P<n>\d+|two|three|four|five|six|do|teen|char|chaar|paanch|दो|तीन|चार|पांच)\s+"
    r"(?:logon|log|people|persons|servings|jan|लोगों|लोग)(?!\w)",
    re.IGNORECASE,
)


def alias_pattern(aliases: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)(?:" + "|".join(aliases) + r")(?!\w)", re.IGNORECASE)
