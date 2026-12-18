import { useState } from "react";
import type { Sensors, SettingsReply, SettingValue, Series, Weather } from "../live/client";
import { useLive } from "../live/store";
import { weatherIcon } from "../scene/sky";
import { Chart } from "../ui/Chart";
import { sensorNote, trusted } from "../ui/format";
import { useLoad, useTick } from "../ui/hooks";
import { Choice, Icon, Problem, Section } from "../ui/parts";

const MAX = 4095;
/** Light on a square-root scale, so dim rooms, where the difference matters, get the room. */
const at = (v: number) => `${(Math.sqrt(Math.max(0, Math.min(MAX, v)) / MAX) * 100).toFixed(2)}%`;

export function Room({ weather, weatherError }: { weather: Weather | null; weatherError: string | null }) {
  const sensors = useLive((l) => l.state?.sensors);
  const changed = useLive((l) => l.settings);
  const saved = useLoad<SettingsReply>("/settings").data;
  const v = changed ?? saved?.values;
  const [hours, setHours] = useState(24);
  const minute = useTick(true, 60_000);
  const { data, error } = useLoad<Series>(`/readings?hours=${hours}&points=200`, minute);
  const t = trusted(sensors?.temp), h = trusted(sensors?.hum), l = trusted(sensors?.light);
  const rows = [
    ["Temperature", t === null ? null : `${t.toFixed(1)}°`, sensors?.temp, "temperature"],
    ["Humidity", h === null ? null : `${h.toFixed(0)}%`, sensors?.hum, "humidity"],
    ["Light", l === null ? null : sensors?.dark ? "Dark" : "Bright", sensors?.light, "light"],
  ] as const;
  const darkAt = Number(v?.["room.dark_light"]), brightAt = Number(v?.["room.bright_light"]);
  return (
    <>
      <p className="says">{roomSentence(t, h, sensors, weather, v)}</p>
      <dl className="readings">{rows.map(([name, value, s, what]) => (
        <div key={name} data-status={s?.status ?? "disconnected"}>
          <dt>{name}</dt>
          <dd>{value ?? (s?.status === "invalid" || s?.status === "missing" ? "Check sensor" : "No reading")}</dd>
          <dd className="note">{sensorNote(s, what)}{what === "light" && l !== null && `, ${l} of ${MAX}`}</dd>
        </div>
      ))}</dl>
      {v && darkAt > 0 && (
        <figure className="meter">
          <figcaption>When he sleeps</figcaption>
          <div className="meter-track" role="img" aria-label={`Light ${l ?? "unknown"}. He goes to sleep below ${darkAt} and wakes up above ${brightAt}.`}>
            <i className="meter-band" style={{ left: at(darkAt), width: `calc(${at(brightAt)} - ${at(darkAt)})` }} />
            <i className="meter-mark" style={{ left: at(darkAt) }} /><i className="meter-mark" style={{ left: at(brightAt) }} />
            {l !== null && <i className="meter-now" style={{ left: at(l) }} />}
          </div>
          <p className="meter-legend"><span><Icon name="moon" />Sleeps below {darkAt}</span><span>Wakes above {brightAt}<Icon name="sun" /></span></p>
        </figure>
      )}
      <Section title="Outside">
        {weather ? <p className="outside"><Icon name={weatherIcon(weather)} /><span><b>{weather.temp.toFixed(0)}°</b> and {weather.desc.toLowerCase()} in {weather.place}.{weather.cached && ` That was ${Math.round(weather.age_min)} minutes ago. The weather service isn't answering now.`}</span></p>
          : <p className="quiet">{weatherError ?? "Looking out of the window."}</p>}
      </Section>
      <Section title="Over time" side={<Choice label="Time" value={hours} onChange={setHours} options={[[6, "6 h"], [24, "Day"], [168, "Week"]]} />}>
        <Problem>{error}</Problem>
        {data && <>
          <Chart title="Temperature" unit=" °C" digits={1} span={4} start={data.start} step={data.step_s} values={data.temp} />
          <Chart title="Humidity" unit=" %" span={10} floor={0} start={data.start} step={data.step_s} values={data.hum} />
          <Chart title="Light" unit="" span={400} floor={0} start={data.start} step={data.step_s} values={data.light} />
          <a className="pill quiet-link" href="/export/sensor_readings.csv" download><Icon name="download" />All readings as a table (CSV)</a>
        </>}
      </Section>
    </>
  );
}

/** How he would tell you about the room, from real readings only. He doesn't guess. */
function roomSentence(t: number | null, h: number | null, s: Sensors | undefined, w: Weather | null, v: Record<string, SettingValue> | undefined) {
  const hot = Number(v?.["room.hot_c"] ?? 30), humid = Number(v?.["room.humid_pct"] ?? 70);
  const said: string[] = [];
  if (t !== null) said.push(`It's ${t.toFixed(1)}° in here${t >= hot ? ", which is too warm for me" : t < 17 ? ", a little chilly" : ""}${h === null ? "" : h >= humid ? " and humid" : h < 30 ? " and dry" : ""}.`);
  else if (s?.temp.status === "invalid" || s?.temp.status === "missing") said.push("My thermometer isn't making sense, so I won't guess the temperature.");
  else said.push("I can't feel the room right now.");
  if (s?.dark === true) said.push("It's dark, so I'm resting my eyes.");
  else if (s?.dark === false) said.push("It's bright, so I'm wide awake.");
  if (w) said.push(`Outside it's ${w.temp.toFixed(0)}° and ${w.desc.toLowerCase()}.`);
  return said.join(" ");
}
