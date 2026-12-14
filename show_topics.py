"""
IDEAL KIDS Tamil – episode plan for the long "Gundu Show" videos.

Each episode teaches 6 things. The robot walks through this list in order
(data/history.json remembers where it is). When the list ends, it picks
topics from topics.py automatically, so it never runs out.

Add new episodes at the END of the list (so the order of old ones doesn't change).
Each item = (English picture word, Tamil word).
"""
from topics import learn_sequence

EPISODES = [
    {"id": "farm-animals", "theme_en": "Farm animals", "theme_ta": "பண்ணை விலங்குகள்",
     "items": [("cow", "பசு"), ("goat", "ஆடு"), ("hen", "கோழி"), ("dog", "நாய்"),
               ("cat", "பூனை"), ("horse", "குதிரை")]},
    {"id": "wild-animals", "theme_en": "Wild animals", "theme_ta": "காட்டு விலங்குகள்",
     "items": [("elephant", "யானை"), ("lion", "சிங்கம்"), ("tiger", "புலி"), ("monkey", "குரங்கு"),
               ("deer", "மான்"), ("giraffe", "ஒட்டகச்சிவிங்கி")]},
    {"id": "birds", "theme_en": "Birds", "theme_ta": "பறவைகள்",
     "items": [("parrot", "கிளி"), ("crow", "காகம்"), ("peacock", "மயில்"), ("sparrow", "குருவி"),
               ("owl", "ஆந்தை"), ("duck", "வாத்து")]},
    {"id": "sea-animals", "theme_en": "Sea animals", "theme_ta": "கடல் விலங்குகள்",
     "items": [("fish", "மீன்"), ("turtle", "ஆமை"), ("whale", "திமிங்கலம்"), ("crab", "நண்டு"),
               ("dolphin", "டால்பின்"), ("octopus", "ஆக்டோபஸ்")]},
    {"id": "small-insects", "theme_en": "Small insects", "theme_ta": "சிறு பூச்சிகள்",
     "items": [("butterfly", "வண்ணத்துப்பூச்சி"), ("ant", "எறும்பு"), ("honey bee", "தேனீ"),
               ("dragonfly", "தும்பி"), ("grasshopper", "வெட்டுக்கிளி"), ("caterpillar", "கம்பளிப்புழு")]},
    {"id": "fruits-1", "theme_en": "Fruits", "theme_ta": "பழங்கள்",
     "items": [("mango", "மாம்பழம்"), ("banana", "வாழைப்பழம்"), ("apple", "ஆப்பிள்"),
               ("grapes", "திராட்சை"), ("orange", "ஆரஞ்சு"), ("pineapple", "அன்னாசி")]},
    {"id": "fruits-2", "theme_en": "More fruits", "theme_ta": "இன்னும் சில பழங்கள்",
     "items": [("watermelon", "தர்பூசணி"), ("papaya", "பப்பாளி"), ("guava", "கொய்யா"),
               ("pomegranate", "மாதுளை"), ("lemon", "எலுமிச்சை"), ("coconut", "தேங்காய்")]},
]


def episode(index):
    """Episode number `index` (0,1,2...). After the list ends, topics.py is used."""
    if index < len(EPISODES):
        ep = dict(EPISODES[index])
        ep["items"] = [dict(en=e, ta=t) for e, t in ep["items"]]
        return ep
    seq = learn_sequence()
    cat, topic = seq[(index - len(EPISODES)) % len(seq)]
    return {"id": f"{cat}-{index}", "theme_en": topic, "theme_ta": "", "items": None}
