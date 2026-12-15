"""
IDEAL KIDS Tamil – themes for the FOOTAGE show (real moving stock clips, no mascot).

Each item:
  main   – English words that must be in the first 4 tags of the Pixabay clip (any one of them)
  search – 2-3 English search texts to try, best first
  ta     – Tamil name (shown BIG on screen and spoken). Gemini never changes this.
  sound  – Tamil sound word the child can say ("பீப் பீப்")
  sfx    – code-made sound effect to play: horn / horn_low / engine / bell / siren / "" (none)
  fire   – True only for the fire engine (the word "fire" is normal in its tags)

To add a new theme: copy one list below, give it a name in THEMES. Nothing else to change.
"""
import os

PER_EPISODE = 8

VEHICLES = {
    "theme_ta": "வண்டிகள்",
    "theme_en": "Vehicles",
    "items": [
        {"id": "bus", "main": ["bus"], "search": ["bus driving road", "city bus", "bus"],
         "ta": "பஸ்", "sound": "பீப் பீப்", "sfx": "horn"},
        {"id": "car", "main": ["car"], "search": ["car driving road", "car", "red car"],
         "ta": "கார்", "sound": "பாம் பாம்", "sfx": "horn"},
        {"id": "train", "main": ["train"], "search": ["train moving", "passenger train", "train"],
         "ta": "ரயில்", "sound": "சூக் சூக்", "sfx": "horn_low"},
        {"id": "aeroplane", "main": ["airplane", "aeroplane", "plane", "aircraft"],
         "search": ["airplane flying", "airplane takeoff", "aeroplane"],
         "ta": "விமானம்", "sound": "வ்ரூம்", "sfx": "engine"},
        {"id": "ship", "main": ["ship"], "search": ["ship sailing sea", "ship", "cargo ship"],
         "ta": "கப்பல்", "sound": "பூ பூ", "sfx": "horn_low"},
        {"id": "bicycle", "main": ["bicycle", "cycling"],
         "search": ["bicycle riding", "bicycle", "cycling"],
         "ta": "சைக்கிள்", "sound": "டிரிங் டிரிங்", "sfx": "bell"},
        {"id": "motorbike", "main": ["motorcycle", "motorbike", "scooter"],
         "search": ["motorcycle riding", "motorbike", "scooter"],
         "ta": "பைக்", "sound": "ட்ர்ர் ட்ர்ர்", "sfx": "engine"},
        {"id": "auto", "main": ["rickshaw", "tuk", "tuk-tuk", "tuktuk"],
         "search": ["auto rickshaw", "tuk tuk", "rickshaw"],
         "ta": "ஆட்டோ", "sound": "பிப் பிப்", "sfx": "horn"},
        {"id": "tractor", "main": ["tractor"], "search": ["tractor field", "tractor", "farm tractor"],
         "ta": "டிராக்டர்", "sound": "டுட் டுட்", "sfx": "engine"},
        {"id": "jcb", "main": ["excavator", "digger", "backhoe", "jcb"],
         "search": ["excavator digging", "excavator", "digger"],
         "ta": "ஜேசிபி", "sound": "டம் டம்", "sfx": "engine"},
        {"id": "fireengine", "main": ["fire truck", "fire engine", "firetruck", "fire-truck"],
         "search": ["fire truck", "fire engine", "firetruck"],
         "ta": "தீயணைப்பு வண்டி", "sound": "வூ வூ", "sfx": "siren", "fire": True},
        {"id": "lorry", "main": ["truck", "lorry"], "search": ["truck driving road", "lorry", "truck"],
         "ta": "லாரி", "sound": "பாப் பாப்", "sfx": "horn_low"},
    ],
}

# Second theme: only a new list (no sound effects are made for animals, sfx stays "")
ANIMALS = {
    "theme_ta": "விலங்குகள்",
    "theme_en": "Farm and wild animals",
    "items": [
        {"id": "cow", "main": ["cow", "cattle"], "search": ["cow field", "cow", "cattle"],
         "ta": "பசு", "sound": "அம்மா", "sfx": ""},
        {"id": "dog", "main": ["dog", "puppy"], "search": ["dog running", "dog", "puppy"],
         "ta": "நாய்", "sound": "லொள் லொள்", "sfx": ""},
        {"id": "cat", "main": ["cat", "kitten"], "search": ["cat", "kitten", "cat playing"],
         "ta": "பூனை", "sound": "மியாவ்", "sfx": ""},
        {"id": "horse", "main": ["horse"], "search": ["horse running", "horse", "horse field"],
         "ta": "குதிரை", "sound": "கிடு கிடு", "sfx": ""},
        {"id": "elephant", "main": ["elephant"], "search": ["elephant walking", "elephant"],
         "ta": "யானை", "sound": "பாஆ", "sfx": ""},
        {"id": "lion", "main": ["lion"], "search": ["lion", "lion walking"],
         "ta": "சிங்கம்", "sound": "கர்ர்", "sfx": ""},
        {"id": "monkey", "main": ["monkey"], "search": ["monkey", "monkey eating"],
         "ta": "குரங்கு", "sound": "ஊ ஊ ஆ ஆ", "sfx": ""},
        {"id": "goat", "main": ["goat"], "search": ["goat", "goat field"],
         "ta": "ஆடு", "sound": "மே மே", "sfx": ""},
        {"id": "duck", "main": ["duck"], "search": ["duck swimming", "duck"],
         "ta": "வாத்து", "sound": "குவாக் குவாக்", "sfx": ""},
        {"id": "hen", "main": ["hen", "chicken"], "search": ["hen", "chicken", "chicken farm"],
         "ta": "கோழி", "sound": "கொக் கொக்", "sfx": ""},
        {"id": "parrot", "main": ["parrot"], "search": ["parrot", "parrot bird"],
         "ta": "கிளி", "sound": "கீ கீ", "sfx": ""},
        {"id": "sheep", "main": ["sheep"], "search": ["sheep", "sheep field"],
         "ta": "செம்மறி ஆடு", "sound": "மே மே", "sfx": ""},
    ],
}

THEMES = {"vehicles": VEHICLES, "animals": ANIMALS}


def theme_name():
    name = os.environ.get("FOOTAGE_THEME", "vehicles").strip().lower()
    return name if name in THEMES else "vehicles"


def episode(index, per=PER_EPISODE):
    """8 items for episode number `index` (0,1,2…). Rotates through the list, wraps around."""
    theme = THEMES[theme_name()]
    items = theme["items"]
    start = (index * per) % len(items)
    chosen = [items[(start + k) % len(items)] for k in range(min(per, len(items)))]
    return {"theme": theme_name(), "theme_ta": theme["theme_ta"], "theme_en": theme["theme_en"],
            "items": [dict(i) for i in chosen]}
