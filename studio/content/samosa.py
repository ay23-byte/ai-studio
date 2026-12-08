"""A four-beat demonstration of the same budget buying fewer samosas."""


def samosa_pilot(language):
    english = language.lower() in {"english", "en"}
    price = {"id": "price", "kind": "tag", "slot": 1, "label": "Rs 10"}
    new_price = {**price, "label": "Rs 20"}
    budget = {"id": "budget", "kind": "note", "slot": 3, "label": "Rs 20"}
    item = {"id": "first", "kind": "samosa", "slot": 5}
    another = {**item, "id": "second", "slot": 8}
    beats = [
        [price, item],
        [price, budget, {**item, "slot": 4}, {**another, "slot": 7}],
        [new_price, budget, item],
        [new_price, budget, {**item, "slot": 4}],
    ]
    en = (
        "Last year one samosa cost ten rupees. With twenty rupees you could buy two samosas. "
        "Today one samosa costs twenty rupees. With the same money you now get just one."
    )
    hi = (
        "पिछले साल एक समोसा दस रुपये का था। बीस रुपये में दो समोसे मिलते थे। "
        "आज एक समोसा बीस रुपये का है। वही बीस रुपये हैं, पर अब सिर्फ़ एक समोसा मिलता है।"
    )
    caption = (
        "Pichhle saal ek samosa 10 rupaye ka tha. 20 rupaye mein do samose milte the. "
        "Aaj ek samosa 20 rupaye ka hai. Wahi 20 rupaye hain, par ab sirf ek samosa milta hai."
    )
    return {
        "title": "Same Rs 20, fewer samosas",
        "category": "education",
        "language": language,
        "hook": "Same Rs 20",
        "scenes": [
            {
                "spoken_text": en if english else hi,
                "caption": en if english else caption,
                "storyboard": beats,
            }
        ],
    }
