"""Guide: what you can ask Dost, by category, with examples that work."""

from __future__ import annotations

import ui
from source import CFG
from ui import esc

WAYS = [
    ("touch", "sage", "Touch the pad", "Touch the pad on Dost, wait for the listening face, then speak."),
    ("keyboard", "indigo", "Type it", "Write your question on the Controls page and press Send."),
    ("laptop", "lavender", "Laptop microphone", "On the Controls page, choose the laptop microphone and speak."),
]

# every example here is understood by Dost (checked against its command recogniser)
CATEGORIES = [
    {
        "icon": "chat", "tone": "indigo", "title": "Greetings", "face": "happy",
        "desc": "Say hello and Dost greets you back. In a dark room it looks sleepy and says so.",
        "examples": ["Hello Dost", "Good morning", "Hi there", "Hey, how are you?"],
        "does": "Smiles, beeps once and says hello.",
    },
    {
        "icon": "cloud", "tone": "sky", "title": "Weather", "face": "happy",
        "desc": "Today's weather outside, live from the internet.",
        "examples": ["What's the weather like?", "Is it going to rain today?",
                     "How hot is it outside?", "Do I need an umbrella?"],
        "does": "Its face matches the sky and it tells you the temperature.",
    },
    {
        "icon": "home", "tone": "sage", "title": "Your room", "face": "happy",
        "desc": "Dost reads its own sensors: temperature, humidity and light.",
        "examples": ["How is my room?", "What's the temperature in here?",
                     "Is it humid in my room?", "Is it too dark in here?"],
        "does": "Shows temperature, humidity and light. A hot room gets a hot face.",
    },
    {
        "icon": "math", "tone": "lavender", "title": "Maths", "face": "happy",
        "desc": "Add, subtract, multiply and divide, in words.",
        "examples": ["What is 12 times 7?", "What's 144 divided by 12?",
                     "What is 25 plus 17?", "What is 9 minus 4?"],
        "does": "Shows the answer on its screen, like 12 x 7 = 84.",
    },
    {
        "icon": "face", "tone": "rose", "title": "Faces", "face": "angry",
        "desc": "Ask Dost to make a face: happy, sad, sleepy, confused or angry.",
        "examples": ["Be happy", "Look sad", "Be angry", "Show me a confused face"],
        "does": "Changes its face and light. A dark room keeps it sleepy.",
    },
    {
        "icon": "laugh", "tone": "peach", "title": "Jokes", "face": "laugh",
        "desc": "Dost tells a joke from your list. Reply “what?”, “why?” or “I don't know” "
                "to hear the answer.",
        "examples": ["Tell me a joke", "Make me laugh", "Say something funny", "Do you know any jokes?"],
        "does": "The question fills the screen, then it laughs with the answer.",
    },
    {
        "icon": "music", "tone": "teal", "title": "Music", "face": "music",
        "desc": "Plays songs on your Spotify account. Needs Spotify Premium.",
        "examples": ["Play Robbers", "Play Blinding Lights by The Weeknd", "Pause the music", "Next song"],
        "does": "Its eyes roll and sound bars move while the song plays.",
    },
]


def _automatic() -> list[tuple[str, str, str, str]]:
    idle = CFG["idle"]
    return [
        ("moon", "lavender", "Naps in the dark",
         f"Dark for {idle['light_change_s']} seconds: a sleepy face and “gonna take a nap...”."),
        ("sun", "sand", "Wakes with the light",
         f"Light back for {idle['light_change_s']} seconds: “I AM AWAKE!” for {idle['awake_text_s']} seconds."),
        ("clock", "sage", "Sleeps when quiet",
         f"No commands for {idle['sleep_after_s'] // 60} minutes in a dark room: it falls asleep."),
        ("plug", "rose", "Notices the cable",
         "If the laptop stops talking to it, Dost shows an unplugged face."),
    ]


def _category(c: dict) -> str:
    examples = "".join(f"<div>“{esc(e)}”</div>" for e in c["examples"])
    return f'''
      <div class="g-card">
        <div>
          {ui.badge(c["icon"], c["tone"])}
          <h3>{esc(c["title"])}</h3>
          <p class="desc">{esc(c["desc"])}</p>
          <div class="g-ex">{examples}</div>
        </div>
        <div class="g-side">
          {ui.thumb(c["face"])}
          <div class="g-does"><b>Dost</b>{esc(c["does"])}</div>
        </div>
      </div>'''


def page():
    ui.page_head("Guide", "Everything you can ask Dost, with examples that work.", "Dost")
    ways = "".join(
        f'<div class="way">{ui.badge(ic, tone)}<div><b>{esc(t)}</b><span>{esc(d)}</span></div></div>'
        for ic, tone, t, d in WAYS)
    cards = "".join(_category(c) for c in CATEGORIES)
    auto = "".join(
        f'<div class="auto-item">{ui.badge(ic, tone)}<b>{esc(t)}</b><span>{esc(d)}</span></div>'
        for ic, tone, t, d in _automatic())
    ui.html(f'''
      <div class="section-title">Three ways to ask</div>
      <div class="ways">{ways}</div>
      <div class="section-title">What you can ask</div>
      <div class="guide">{cards}</div>
      <div class="section-title" style="margin-top:30px">What Dost does by itself</div>
      <div class="auto">{auto}</div>
    ''')
