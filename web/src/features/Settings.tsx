import { useEffect, useState } from "react";
import { patch, post, type SettingsReply, type SettingValue, type VoiceInfo } from "../live/client";
import { useLive } from "../live/store";
import { useAction, useLoad } from "../ui/hooks";
import { Problem, Section } from "../ui/parts";
import { SpotifyAccountForm } from "./Music";
import { SaathiAccountForm, StudyMode } from "./Saathi";
import { setPref, usePrefs } from "../ui/prefs";

type Ctx = { v: Record<string, SettingValue>; save: (k: string, v: SettingValue) => void };
type One = { id: string; label: string; c: Ctx };

function Switch({ id, label, note, c }: One & { note?: string }) {
  return <label className="switch"><span>{label}{note && <small>{note}</small>}</span><input type="checkbox" role="switch" checked={!!c.v[id]} onChange={(e) => c.save(id, e.target.checked)} /></label>;
}

function Slide({ id, label, ends, min, max, step, c }: One & { ends: [string, string]; min: number; max: number; step: number }) {
  const [v, setV] = useState(Number(c.v[id]));
  useEffect(() => setV(Number(c.v[id])), [c.v, id]);
  const done = () => { if (v !== c.v[id]) c.save(id, v); };      // saved when let go, not at every step
  return (
    <label className="slide"><span>{label}</span>
      <input type="range" min={min} max={max} step={step} value={v} onChange={(e) => setV(+e.target.value)} onPointerUp={done} onKeyUp={done} onBlur={done} />
      <small>{ends[0]}</small><small>{ends[1]}</small></label>
  );
}

function Pick({ id, label, options, c }: One & { options: [string, string][] }) {
  const value = String(c.v[id] ?? "");
  const list = options.some(([o]) => o === value) ? options : [...options, [value, `${value} (not found now)`]];
  return <label className="field"><span>{label}</span><select value={value} onChange={(e) => c.save(id, e.target.value || null)}>{list.map(([o, n]) => <option key={o} value={o}>{n}</option>)}</select></label>;
}

function Num({ id, label, c }: One) {
  const [v, setV] = useState(String(c.v[id]));
  useEffect(() => setV(String(c.v[id])), [c.v, id]);
  return <label className="field"><span>{label}</span><input type="number" value={v} onChange={(e) => setV(e.target.value)}
    onBlur={() => { if (v !== "" && +v !== c.v[id]) c.save(id, +v); else setV(String(c.v[id])); }} /></label>;
}

const HOURS = Array.from({ length: 24 }, (_, h) => `${String(h).padStart(2, "0")}:00`);

export function Settings() {
  const changed = useLive((l) => l.settings);
  const { data, error, setData } = useLoad<SettingsReply>("/settings", changed);
  const voice = useLoad<VoiceInfo>("/voice").data;
  const light = useLive((l) => (l.state?.sensors.light.status === "valid" ? l.state.sensors.light.value : null));
  const act = useAction();
  const prefs = usePrefs();
  if (!data) return <Problem>{error}</Problem>;
  const { values: v, defaults } = data;
  const saveAll = (changes: Record<string, SettingValue>) => act.run(async () => setData(await patch<SettingsReply>("/settings", changes)));
  const c: Ctx = { v, save: (k, value) => { saveAll({ [k]: value }); } };
  const names = (list: string[] | undefined) => [["", "The one Windows uses"], ...(list ?? []).map((n) => [n, n])] as [string, string][];
  return (
    <>
      <Problem>{act.error}</Problem>
      <Section title="His voice">
        <Switch id="speak.enabled" label="Speak aloud" c={c} />
        <Switch id="speak.chirps" label="Small robot sounds" note="A chirp before some sentences" c={c} />
        <Slide id="speak.volume" label="Volume" ends={["Silent", "Loud"]} min={0} max={1} step={0.05} c={c} />
        <Slide id="speak.pitch" label="Pitch" ends={["Older", "Younger"]} min={1} max={1.4} step={0.02} c={c} />
        <Slide id="speak.robot" label="Robot" ends={["Human", "Metallic"]} min={0} max={0.5} step={0.02} c={c} />
        <Slide id="speak.speed" label="Speed" ends={["Slow", "Fast"]} min={0.7} max={1.4} step={0.05} c={c} />
        <Pick id="speak.engine" label="Voice" c={c} options={[["auto", "The best one installed"], ...(voice?.available ?? []).map((e) => [e.name, e.label] as [string, string])]} />
        {voice?.engine === "silent" ? <p className="notice">Dost was started without sound (<code>--mute</code>).</p>
          : voice && !voice.available.some((e) => e.name === "kitten") && <p className="notice">Dost's own voice isn't installed, so he uses a Windows voice. Run <code>python app/get_voice.py</code> once to get it (60 MB).</p>}
        <Pick id="speak.output" label="Speaker" options={names(voice?.outputs)} c={c} />
        <Slide id="speak.mouth_delay_ms" label={`Mouth timing: waits ${v["speak.mouth_delay_ms"] ?? 0} ms`} ends={["Laptop speaker", "Bluetooth"]} min={0} max={600} step={20} c={c} />
        <p className="notice">If his mouth on the desk moves before you hear him, slide this right until they match.</p>
        <button className="pill" disabled={!v["speak.enabled"]} onClick={() => act.run(() => post("/voice/say", { text: "Hi, I'm Dost. Do you like how I sound?" }))}>Try his voice</button>
      </Section>
      <Section title="Listening">
        <Pick id="voice.mic" label="Microphone" options={[["dost", "Dost's own"], ["laptop", "The laptop's"]]} c={c} />
        {v["voice.mic"] === "laptop" && <Pick id="voice.input" label="Laptop microphone" options={names(voice?.inputs)} c={c} />}
        <Slide id="voice.listen_s" label={`Listens for ${v["voice.listen_s"]} s`} ends={["1 s", "5 s"]} min={1} max={5} step={1} c={c} />
      </Section>
      <Section title="Personality">
        <Switch id="idle.moments" label="Little moments" note="A smug look or a curious glance now and then" c={c} />
        {!!v["idle.moments"] && <Pick id="idle.liveliness" label="How often" options={[["calm", "Seldom"], ["normal", "Now and then"], ["lively", "Often"]]} c={c} />}
        <Pick id="idle.rest_face" label="Face when nothing happens" options={[["neutral", "Calm"], ["happy", "Happy, with a green light"]]} c={c} />
        <Switch id="presence.welcome" label="Say hello when you come back" c={c} />
        {!!v["presence.welcome"] && <Num id="presence.away_min" label="After a break of this many minutes" c={c} />}
        <div className="row">{([["presence.quiet_from", "Quiet from"], ["presence.quiet_to", "Quiet until"]] as const).map(([id, label]) => (
          <label key={id} className="field"><span>{label}</span><select value={Number(v[id])} onChange={(e) => c.save(id, +e.target.value)}>{HOURS.map((n, h) => <option key={h} value={h}>{n}</option>)}</select></label>
        ))}</div>
      </Section>
      <Section title="Looking after you">
        <Switch id="wellbeing.nudges" label="Stretch and water breaks" note="After a long time at the laptop without a break" c={c} />
        {!!v["wellbeing.nudges"] && <Num id="wellbeing.sit_min" label="After this many minutes" c={c} />}
        <Switch id="wellbeing.late_night" label="Bedtime nudge" note="Deep in the night, when the light is still on" c={c} />
      </Section>
      <Section title="Spotify">
        <SpotifyAccountForm />
        <Switch id="spotify.open_player" label="Open Spotify when it's closed" c={c} />
        <Switch id="dance.to_the_beat" label="Dance to the beat" note="Hears the song's beat from this laptop's sound, in memory only" c={c} />
      </Section>
      <Section title="Saathi, study mode">
        <StudyMode />
        <SaathiAccountForm />
      </Section>
      <Section title="Room">
        <p className="quiet">{light === null ? "No light reading now." : `The light is ${light} now.`} Higher is brighter.</p>
        <div className="row"><Num id="room.dark_light" label="Sleeps below" c={c} /><Num id="room.bright_light" label="Wakes above" c={c} /></div>
        <div className="row"><Num id="room.hot_c" label="Hot above (°C)" c={c} /><Num id="room.humid_pct" label="Humid above (%)" c={c} /></div>
      </Section>
      <Section title="Weather">
        <form key={`${v["weather.place"]}${v["weather.latitude"]}${v["weather.longitude"]}`} className="stack" onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          saveAll({ "weather.place": String(f.get("place")), "weather.latitude": Number(f.get("lat")), "weather.longitude": Number(f.get("lon")) });
        }}>
          <label className="field"><span>Place</span><input name="place" defaultValue={String(v["weather.place"])} maxLength={60} required /></label>
          <div className="row">
            <label className="field"><span>Latitude</span><input name="lat" type="number" step="any" min={-90} max={90} required defaultValue={Number(v["weather.latitude"])} /></label>
            <label className="field"><span>Longitude</span><input name="lon" type="number" step="any" min={-180} max={180} required defaultValue={Number(v["weather.longitude"])} /></label>
          </div>
          <button className="pill">Save place</button>
        </form>
      </Section>
      <Section title="This window">
        <label className="switch"><span>Less transparency<small>Solid surfaces instead of glass, for easier reading</small></span>
          <input type="checkbox" role="switch" checked={prefs.solid} onChange={(e) => setPref("solid", e.target.checked)} /></label>
        <p className="quiet">Movement follows Windows: with "Animation effects" off, Dost changes his face without moving.</p>
      </Section>
      <Section title="Start over">
        <button className="pill" onClick={() => { if (confirm("Put all settings back to how they were at first? Spotify stays connected.")) saveAll(defaults); }}>Reset settings</button>
      </Section>
    </>
  );
}
