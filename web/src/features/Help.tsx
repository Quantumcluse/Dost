import { Section } from "../ui/parts";

export function Help() {
  return (
    <>
      <p className="lead">Talk to him on the line at the bottom: type, or press the microphone and speak. On the desk, touch his pad and he listens. Touching him while he talks makes him stop and listen.</p>
      <Section title="Around him">
        <p>The small pieces of glass around Dost are live: the room, a timer, the device, music and his memory. Press one and it opens beside him; the beads at its top open the others, and Esc closes it. Move the pointer onto his head and he leans in. Click him to pat his head.</p>
        <p>The light around him is real. It follows the time and the weather outside, goes dark when his light sensor says your room is, and glows like a lamp when your room is lit in the evening. While a song plays it takes the song's colours.</p>
      </Section>
      <Section title="What he understands">
        <ul className="list">
          <li><b>Weather:</b> "Is it going to rain?"</li><li><b>Room:</b> "How is the room?"</li><li><b>Sums:</b> "What is 15 percent of 80?"</li>
          <li><b>Feelings:</b> "I'm tired", "Be angry"</li><li><b>Jokes:</b> "Tell me a joke", then "Why?"</li>
          <li><b>Music:</b> "Play Blinding Lights", "Pause", "Next song"</li><li><b>Timers:</b> "Set a timer for 10 minutes", "Start a focus session"</li>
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
        </ul>
      </Section>
      <Section title="Privacy"><p>Your voice is turned into text on this laptop and the recording isn't kept. The internet is used only for the weather, for Spotify and its covers, and once to download models.</p></Section>
    </>
  );
}
