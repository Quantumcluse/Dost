import { useState } from "react";
import { type Face, type LogLine, post } from "../live/client";
import { useLive } from "../live/store";
import { ago } from "../ui/format";
import { useAction, useLoad } from "../ui/hooks";
import { Icon, Problem, Section } from "../ui/parts";
import { FaceIcon } from "../avatar/Dost";
import { FACES } from "../avatar/poses";

export const FACE_NAMES: [Face, string][] = [["neutral", "Calm"], ["happy", "Happy"], ["smug", "Smug"], ["curious", "Curious"], ["love", "In love"],
  ["laugh", "Laughing"], ["joke", "Joking"], ["music", "Music"], ["thinking", "Thinking"], ["listening", "Listening"], ["confused", "Confused"],
  ["sad", "Sad"], ["angry", "Angry"], ["hot", "Hot"], ["sleepy", "Sleepy"], ["offline", "Offline"]];
const LIGHTS: [string, number[] | null][] = [["As the face", null], ["Off", [0, 0, 0]], ["Green", [0, 200, 0]],
  ["Orange", [255, 100, 0]], ["Red", [255, 0, 0]], ["Blue", [0, 60, 255]], ["Purple", [120, 40, 160]]];

export function Device() {
  const s = useLive((l) => l.state);
  const { busy, error, run } = useAction();
  const [text, setText] = useState(""), [light, setLight] = useState(0), [buzz, setBuzz] = useState("none");
  const [log, setLog] = useState(0);
  const logs = useLoad<LogLine[]>(log ? "/logs" : null, log);
  if (!s) return <p className="quiet">Waiting for Dost.</p>;
  const d = s.device;
  const show = (face: Face) => run(() => post("/device/react", { face, text, led: LIGHTS[light][1], buzz, seconds: 20 }));
  return (
    <>
      <div className="device-card">
        <span className="dot big" data-on={d.connected} />
        <div>
          <h3>{!d.connected ? "Not plugged in" : d.simulator ? "Practice Dost" : "On your desk"}</h3>
          <p className="quiet">{!d.connected ? "No Dost found. Plug him in with a USB cable that also carries data. Typing and this window work without him."
            : d.simulator ? "This is the practice Dost inside the program. No real device is used." : `Connected on ${d.port}.`}</p>
        </div>
      </div>
      {d.connected && d.proto < 2 && <p className="notice">His own software is older than this window. New faces show as an older one on his small screen, and his mouth doesn't move there. Uploading the new firmware fixes that (firmware/README.md).</p>}
      {s.problems.map((p) => <p key={p.code} className="problem">{p.message}</p>)}
      <dl className="tiles">
        <div><dt>Firmware</dt><dd>{d.firmware ?? (d.connected ? "Before 3.0" : "Unknown")}</dd></div>
        <div><dt>Answers in</dt><dd>{d.last_ack_ms === null ? "Not yet" : `${Math.round(d.last_ack_ms)} ms`}</dd></div>
        <div><dt>Last touched</dt><dd>{d.last_touch ? ago(Date.now() / 1000 - d.last_touch) : "Not yet"}</dd></div>
        <div><dt>Shows now</dt><dd>{FACE_NAMES.find(([f]) => f === s.face)?.[1]}</dd></div>
      </dl>
      <div className="row">
        <button className="pill" disabled={busy} onClick={() => run(() => post(`/device/${s.asleep ? "wake" : "sleep"}`))}><Icon name={s.asleep ? "sun" : "sleep"} />{s.asleep ? "Wake him up" : "Send him to sleep"}</button>
        <button className="pill" disabled={busy} onClick={() => run(() => post("/device/clear"))}><Icon name="undo" />Back to normal</button>
      </div>
      <Section title="Make a face">
        <div className="faces">{FACE_NAMES.map(([f, name]) => (
          <button key={f} className="face" aria-pressed={s.face === f && s.layer === "manual"} disabled={busy} onClick={() => show(f)}>
            <FaceIcon look={FACES[f]} name={f} /><span>{name}</span>
          </button>
        ))}</div>
        <p className="quiet">Press a face to show it for 20 seconds, on him and here.</p>
        <label className="field"><span>With this message on his screen</span><input value={text} maxLength={120} placeholder="No message" onChange={(e) => setText(e.target.value)} /></label>
        <div className="row">
          <label className="field grow"><span>Light</span><select value={light} onChange={(e) => setLight(+e.target.value)}>{LIGHTS.map(([n], i) => <option key={n} value={i}>{n}</option>)}</select></label>
          <label className="field grow"><span>Beep</span><select value={buzz} onChange={(e) => setBuzz(e.target.value)}><option value="none">None</option><option value="short">Short</option><option value="double">Double</option><option value="alert">Alert</option></select></label>
        </div>
        <Problem>{error}</Problem>
      </Section>
      <Section title="Program log" side={<button className="pill small" onClick={() => setLog((n) => n + 1)}>{log ? "Refresh" : "Show"}</button>}>
        <Problem>{logs.error}</Problem>
        {logs.data && <ol className="log">{logs.data.slice(-60).reverse().map((l, i) => <li key={i} data-level={l.level}><time>{new Date(l.at * 1000).toLocaleTimeString()}</time> {l.message}</li>)}</ol>}
      </Section>
    </>
  );
}
