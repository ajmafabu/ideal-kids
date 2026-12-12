"""
IDEAL KIDS Tamil – topic bank.
The robot walks through these lists in order, so lessons are planned, not random.
Add new lessons at the END of a list (so the order of old ones doesn't change).
"""

# ---- Morning "learn" Shorts: each item = one Short ----
LEARN = {
    "letters": [
        "Tamil uyir letters அ, ஆ, இ – one simple word and picture for each",
        "Tamil uyir letters ஈ, உ, ஊ – one simple word and picture for each",
        "Tamil uyir letters எ, ஏ, ஐ – one simple word and picture for each",
        "Tamil uyir letters ஒ, ஓ, ஔ – one simple word and picture for each",
        "Revision: all 12 Tamil uyir letters அ to ஔ in a fun quick song-like order",
    ],
    "numbers": [
        "Numbers 1, 2, 3 in Tamil (ஒன்று, இரண்டு, மூன்று) – counting fruits",
        "Numbers 4, 5, 6 in Tamil (நான்கு, ஐந்து, ஆறு) – counting toys",
        "Numbers 7, 8, 9, 10 in Tamil (ஏழு, எட்டு, ஒன்பது, பத்து) – counting stars and balloons",
        "Count 1 to 10 in Tamil with animals",
    ],
    "colours": [
        "Colours in Tamil: red (சிவப்பு), blue (நீலம்), yellow (மஞ்சள்) with everyday things",
        "Colours in Tamil: green (பச்சை), orange (ஆரஞ்சு), purple (ஊதா) with everyday things",
        "Colours in Tamil: pink (இளஞ்சிவப்பு), brown (பழுப்பு), black (கருப்பு), white (வெள்ளை)",
    ],
    "shapes": [
        "Shapes in Tamil: circle (வட்டம்), square (சதுரம்), triangle (முக்கோணம்) with things around us",
        "Shapes in Tamil: rectangle (செவ்வகம்), star (நட்சத்திரம்), heart (இதயம்)",
    ],
    "animals": [
        "Farm animals in Tamil: cow, goat, hen, dog – name and sound",
        "Wild animals in Tamil: elephant, lion, tiger, monkey – name and one simple fact",
        "Sea animals in Tamil: fish, turtle, whale, crab – name and one simple fact",
        "Birds in Tamil: parrot, crow, peacock, sparrow – name and one simple fact",
        "Small friendly insects in Tamil: butterfly, ant, honey bee, ladybird",
    ],
    "fruits": [
        "Fruits in Tamil: mango, banana, apple, grapes – name and colour",
        "Fruits in Tamil: orange, watermelon, papaya, guava – name and colour",
    ],
    "vegetables": [
        "Vegetables in Tamil: tomato, carrot, potato, onion",
        "Vegetables in Tamil: brinjal, ladies finger, cabbage, beans",
    ],
    "vehicles": [
        "Vehicles in Tamil: bus, car, bicycle, auto rickshaw – name and sound",
        "Vehicles in Tamil: train, aeroplane, ship, bike",
    ],
    "body": [
        "Body parts in Tamil: eyes, ears, nose, mouth, hands, legs – and what each does",
    ],
}

# round-robin order so the same category doesn't repeat two days in a row
LEARN_ORDER = ["letters", "numbers", "animals", "colours", "fruits", "shapes",
               "vehicles", "vegetables", "body"]


def learn_sequence():
    """Flatten LEARN into one long list in round-robin order."""
    seq, i = [], 0
    pools = {k: list(v) for k, v in LEARN.items()}
    while any(pools.values()):
        cat = LEARN_ORDER[i % len(LEARN_ORDER)]
        if pools.get(cat):
            seq.append((cat, pools[cat].pop(0)))
        i += 1
    return seq


# ---- Evening "story" Shorts: one value or good habit each ----
STORY_VALUES = [
    "sharing toys with friends",
    "telling the truth even when it is hard",
    "saying thank you (நன்றி)",
    "saying sorry when we make a mistake",
    "washing hands before eating",
    "brushing teeth morning and night",
    "helping amma and appa at home",
    "being kind to animals",
    "not wasting food",
    "waiting for your turn",
    "listening to teachers",
    "keeping your room clean",
    "drinking water and eating vegetables",
    "sleeping early",
    "being brave at the doctor (simple, not scary)",
    "helping a friend who fell down",
    "respecting grandparents (thatha, paati)",
    "being patient when planting a seed",
    "saving water – closing the tap",
    "throwing rubbish in the dustbin",
    "being happy for a friend who wins",
    "trying again when something is difficult",
    "asking before taking something",
    "holding a grown-up's hand when crossing the road",
    "being gentle with younger children",
    "taking care of plants and trees",
    "not shouting – using a soft voice",
    "keeping promises",
    "including a new friend in play",
    "being thankful for food",
]
