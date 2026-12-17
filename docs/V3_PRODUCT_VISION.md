# Dost V3: product vision

Status: proposal, waiting for approval. Based on `V3_CURRENT_STATE_AUDIT.md`.

## 1. Direction

**Dost is a small robot boy who lives on your desk. Sometimes you see his real body, and
sometimes you see him through a window on your laptop. He is one character, not a device with
a dashboard.**

V2 proved that the parts work. V3 makes them feel like someone. Three tests decide whether a
change belongs:

1. Would you notice if Dost were missing from the desk?
2. Do the screen and the device ever disagree about what he is doing? They must not.
3. Is it still useful in the tenth week, or only funny in the first?

## 2. Target experience

> You sit down and switch on the lamp. Dost blinks awake on the desk and on your screen at the
> same moment. "Oh, you're back." You tap him and ask for a song. He leans in while you talk,
> thinks for a second, and then headphones drop onto his head, on both screens. Ten quiet
> minutes later you catch him giving you a smug little look.

Every part of this uses hardware Dost already has.

## 3. The character

**Name:** Dost, "friend" in Urdu. **Age:** about eight, in robot years. **Job, in his own view:**
running this desk.

| Trait | How it shows |
|---|---|
| Proud | Smug look after a right answer, and now and then for no reason |
| Curious | Looks towards new things: light changes, typing, a song starting |
| Loyal | Notices when you return; never guilt-trips you for leaving |
| A bit dramatic | Hates the dark, adores music, sulks for three seconds at most |
| Honest | Says "I don't know" and "my thermometer is broken" plainly |

**How he talks:** short sentences, simple words, one joke at a time. He never claims to have
done something he has not. Answers come first, personality second.

Today each situation has one fixed sentence in `fusion.py`. V3 gives each three to five
variants, kept in one file so that anyone on the team can add more.

## 4. One character, two bodies

The virtual Dost is drawn around the real one. His face **is** a dark screen with the same eyes
and mouth as the OLED, set in a small robot head with ear discs, a stubby antenna and a chest
light.

| Real Dost | Virtual Dost |
|---|---|
| 128 x 64 OLED face | The same face on his visor, with smooth motion |
| RGB LED | Chest light in the same colour |
| Touch pad | The badge on his chest; clicking it also starts listening |
| Headphones drawn on the OLED | Ear discs grow into headphones |
| USB unplugged | Visor stays on, with a loose plug drawn beside him |

Rules:

- The laptop program decides **what** Dost feels. Each body decides only **how** to draw it.
- The virtual body may add detail, such as arms or a tilted head. It may never show a
  different emotion.
- Blinks and tiny movements are local to each body. Anything you could describe in a sentence
  ("he looked smug") happens on both.

## 5. Visual directions

Three directions, different in idea and not only in colour. Contrast ratios were calculated.

### A. Window Seat (recommended)

Dost sits on a desk by a window. The room around him **is** the data.

| Aspect | Choice |
|---|---|
| Palette | Wall `#E6EFE9` pale mint, paper `#FBFCF7`, ink `#22313A`, tomato `#C8432B` for the main action, lake `#1F6F78` for links, butter `#F6D77A` for lamplight, visor `#1B2830` |
| Type | Bricolage Grotesque for headings and Dost's speech, Figtree for everything else; both bundled with the app |
| Layout | One wide scene, Dost at about half its height. Tools open in a panel on the right, so he never leaves the screen |
| Avatar | Full body, sitting on the desk, looking towards whatever changed |
| Motion | Soft and physical: weight, small overshoot, long pauses |
| Components | Flat paper surfaces with one thin edge; few boxes; controls look like desk objects only in the scene, and ordinary in panels |
| Personality | Warm, observant, a bit storybook |

What the room shows: sky outside from the weather, daylight from the real light sensor, a wall
thermometer that visibly says "broken" when the DHT22 fails, the song on a small record player.

- **For:** sensor data becomes meaningful at a glance; nobody else's dashboard looks like it;
  light, and not another cream-and-serif page.
- **Against:** the most illustration work; each object needs a text label as well; the scene
  must be limited to five objects or it becomes clutter.
- **Contrast:** ink on paper 13.0, ink on wall 11.4, muted text 5.8, tomato 4.7, face on visor
  14.3. All pass AA for normal text.

### B. Toy Box

Dost as a collectable toy on a bold, single-colour stage that changes with his state.

| Aspect | Choice |
|---|---|
| Palette | Plum ink `#2B2140` on butter `#FFD65C` (idle), sky `#A9DDF3` (listening), pink `#FFB3C1` (music) |
| Type | Very heavy rounded headings, plain text face |
| Layout | Centred character, tools as chunky tiles below |
| Avatar | Head and shoulders, large, graphic |
| Motion | Snappy, bouncy, cartoon timing |
| Components | Thick outlines, big buttons, sticker labels |
| Personality | Loud, funny, young |

- **For:** fastest to build; his state is readable from across a room.
- **Against:** large colour changes become tiring on a desk all day; charts and settings look out
  of place.

### C. Field Notes

Dost's own journal, with himself drawn in the margins.

| Aspect | Choice |
|---|---|
| Palette | Cool paper `#F4F5F0`, ink blue `#1E2A52`, red pencil `#B8322A` |
| Type | A bookish serif with a typewriter face for times |
| Layout | Two-page spread: today's entries left, Dost and charts right |
| Avatar | Small, ink-drawn, reacting beside the latest entry |
| Motion | Minimal, like drawings being finished |
| Components | Ruled lines, stamps, margin notes |
| Personality | Calm, clever, nostalgic |

- **For:** the best home for history, recap and analytics.
- **Against:** Dost becomes small, which breaks the main requirement; closest to a style many AI
  products already use.

### Recommendation

**A, Window Seat.** It is the only one where the hardware gives the interface something to say.
Two ideas are worth borrowing: B's strong state colour, limited to the lamp glow and chest light,
and C's journal layout for the history page. An optional evening version follows the real light
level; it is a warmer, dimmer room and not a standard dark theme.

## 6. Design principles

1. **Dost is always visible.** Panels slide in beside him and never replace him.
2. **Labels are plain.** The scene adds charm; text carries the information.
3. **Honest data.** Each reading says whether it is live, old, invalid or missing. No invented
   values, and no chart line through bad data.
4. **Quiet by default.** Nothing moves without a reason apart from breathing and blinking.
5. **Works for everyone:** keyboard access, AA contrast, and a still version when Windows asks
   for reduced motion.
6. **Works offline:** fonts and art are bundled. Only weather, Spotify and first-time downloads
   need the internet.

## 7. Core requirements

| Requirement | Essential for V3 |
|---|---|
| React interface with every present feature | Yes |
| Animated virtual Dost, 15 states | Yes |
| Both bodies follow one state | Yes |
| OLED music animation with headphones | Yes |
| Occasional smug look and livelier idle | Yes |
| New robotic-boy voice, local and free | Yes |
| Reliability fixes from the audit | Yes, first |
| Desktop window | Yes, last |
| Everything in `V3_FEATURE_PROPOSALS.md` | Optional, except where marked |

## 8. Not in V3

- No cloud AI requirement and no paid service.
- No always-on microphone. Dost listens when asked.
- No claim that he dances to the beat: Spotify gives no audio or tempo to new apps.
- No accounts, sync or phone app.
