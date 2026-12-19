import { Section } from "../ui/parts";

export function Help() {
  return (
    <>
      <p className="lead">Talk to him on the line at his feet: just start typing, or press the microphone and speak. On the desk, touch his pad and he listens. Touching him while he talks makes him stop and listen.</p>
      <Section title="His world">
        <p>Everything around him is real. The sun crosses his sky with the time of day and is the moon at night. The weather outside drifts and falls there. When his light sensor says your room is dark, it's night in his world too, and a lit room in the evening glows like a lamp.</p>
        <p>While a song plays he bobs to its beat, which he hears from the laptop's sound; with no clear beat he sways slowly. Small stickers above his head show what is going on: the song he is listening to (its colours tint the sky), a day you count down to, or rain and snow outside. Press one to open it. When rain starts, he tells you. While he listens, rings spread over the floor. A timer is a ring of light around him that runs out with the time. While you focus he wears his glasses, and in a long session he may nod off for a moment. Afterwards he tells you how much you focused today and this week; Focus shows the last seven days.</p>
        <p>After a long time at the laptop without a break he suggests a stretch, and does it with you, or a glass of water. Deep in the night, with the light still on, he suggests bed. He only knows whether a key or the mouse was used lately, never what you do. Settings, Looking after you turns these off.</p>
      </Section>
      <Section title="Finding things">
        <p>The bar at his feet opens Music, Room, Memory and Focus; each shows how it is right now. Device, Settings and Help are at the top. What you open appears beside him, and Esc or Back closes it. Move the pointer onto his head and he leans in; click to pat him.</p>
      </Section>
      <Section title="What he understands">
        <ul className="list">
          <li><b>Weather:</b> "Is it going to rain?"</li><li><b>Room:</b> "How is the room?"</li><li><b>Sums:</b> "What is 15 percent of 80?"</li>
          <li><b>Feelings:</b> "I'm tired", "Be angry"</li><li><b>Jokes:</b> "Tell me a joke", then "Why?"</li>
          <li><b>Music:</b> "Play Blinding Lights", "Pause", "Next song", "Play my favourite song"</li>
          <li><b>About you:</b> "My name is Hadi", "My favourite song is…", "I love biryani", "What do you know about me?", "Forget my name"</li>
          <li><b>Games:</b> "Play rock paper scissors" (then tap his pad once, twice or three times, or say "rock"), "Test my reflexes", "Stop the game"</li>
          <li><b>Dates:</b> "My exam is on 25 December", "My birthday is on 12 March", "How many days until my exam?"</li><li><b>Timers:</b> "Set a timer for 10 minutes", "Start a focus session"</li><li><b>The time:</b> "What time is it?"</li>
        </ul>
      </Section>
      <Section title="Saathi, his study side">
        <p>Say "study mode on" or "transform to Saathi" and he puts his glasses on and becomes Saathi, who knows your deadlines, attendance, grades and study plan from the Saathi website, with some sarcasm. While nothing else happens he reads, writes and thinks. Say "study mode off" or "transform to Dost" to get Dost back. Settings, Saathi has the student account and its sync token.</p>
        <ul className="list">
          <li><b>Deadlines:</b> "Do I have any deadlines?", "Anything due this week?"</li>
          <li><b>Attendance:</b> "Am I in the danger zone?", "What's my attendance in Databases?"</li>
          <li><b>Grades:</b> "What's my GPA?", "How am I doing in Operating Systems?"</li>
          <li><b>What to study:</b> "What should I study?", "What's on my study timetable?"</li>
          <li><b>Long answers</b> turn their pages on the small screen by themselves; say "next" or "back" to turn them yourself.</li>
          <li>Saathi still answers hello, sums, the time and timers. He won't do Dost's jokes, music, weather or faces, and Dost doesn't know your deadlines.</li>
        </ul>
      </Section>
      <Section title="If something is wrong">
        <ul className="list">
          <li><b>Not plugged in:</b> try another USB cable. Some only charge.</li>
          <li><b>Check sensor:</b> the sensor's wires are loose, or it's broken. The rest keeps working.</li>
          <li><b>He doesn't hear you:</b> choose the laptop's microphone in Settings.</li>
          <li><b>He's silent:</b> check the speaker and the volume in Settings.</li>
          <li><b>Music doesn't start:</b> open Spotify once on this laptop, and check that the account is Premium.</li>
          <li><b>Hard to read:</b> turn on "Less transparency" in Settings.</li>
          <li><b>Saathi says the token isn't accepted:</b> copy the sync token again from Saathi's Settings, for the same student account.</li>
          <li><b>Saathi's news is old:</b> Saathi updates itself once a day; open Saathi and sync, then ask again.</li>
        </ul>
      </Section>
      <Section title="Privacy"><p>Your voice is turned into text on this laptop and the recording isn't kept. While a song plays he listens to this laptop's own sound to find the beat and bob to it; it is only analysed in memory, never kept or sent, and Settings turns it off. What you tell him about you is kept only on this laptop; Memory, About you shows it and takes it back. The internet is used only for the weather, for Spotify and its covers, for the Saathi website in study mode, and once to download models. Saathi's sync token stays on this laptop and is only sent to the Saathi website.</p></Section>
    </>
  );
}
