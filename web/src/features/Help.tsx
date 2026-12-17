import { Section } from "../ui/parts";

export function Help() {
  return (
    <>
      <p>Type below, or press the microphone and speak. On the desk, touch his pad: he listens and answers. Touching him while he talks makes him stop and listen.</p>
      <Section title="What he understands">
        <ul className="list">
          <li><b>Weather:</b> "Is it going to rain?"</li><li><b>Room:</b> "How is the room?"</li><li><b>Sums:</b> "What is 15 percent of 80?"</li>
          <li><b>Feelings:</b> "I'm tired", "Be angry"</li><li><b>Jokes:</b> "Tell me a joke", then "Why?"</li>
          <li><b>Music:</b> "Play Blinding Lights", "Pause", "Next song"</li><li><b>Timers:</b> "Set a timer for 10 minutes", "Start a focus session"</li>
        </ul>
      </Section>
      <Section title="In the room"><p>The sky outside is the real weather. The room gets dark when Dost's light sensor says yours is, and in the evening the lamp is on while your room is bright. Click the thermometer, the record player or the journal to open them. Click Dost to pat his head.</p></Section>
      <Section title="If something is wrong">
        <ul className="list">
          <li><b>Not plugged in:</b> try another USB cable. Some only charge.</li>
          <li><b>Check sensor:</b> the sensor's wires are loose, or it's broken. The rest keeps working.</li>
          <li><b>He doesn't hear you:</b> choose the laptop's microphone in Settings.</li>
          <li><b>He's silent:</b> check the speaker and the volume in Settings.</li>
          <li><b>Music doesn't start:</b> open Spotify once on this laptop, and check that the account is Premium.</li>
        </ul>
      </Section>
      <Section title="Privacy"><p>Your voice is turned into text on this laptop and the recording isn't kept. The internet is used only for the weather, for Spotify, and once to download models.</p></Section>
    </>
  );
}
