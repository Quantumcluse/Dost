import { useState } from "react";
import type { Series, Weather } from "../live/client";
import { useLive } from "../live/store";
import { Chart } from "../ui/Chart";
import { sensorNote, trusted } from "../ui/format";
import { useLoad, useTick } from "../ui/hooks";
import { Choice, Problem, Section } from "../ui/parts";

export function Room({ weather, weatherError }: { weather: Weather | null; weatherError: string | null }) {
  const sensors = useLive((l) => l.state?.sensors);
  const [hours, setHours] = useState(24);
  const minute = useTick(true, 60_000);
  const { data, error } = useLoad<Series>(`/readings?hours=${hours}&points=200`, minute);
  const t = trusted(sensors?.temp), h = trusted(sensors?.hum), l = trusted(sensors?.light);
  const rows = [
    ["Temperature", t === null ? null : `${t.toFixed(1)} °C`, sensors?.temp, "temperature"],
    ["Humidity", h === null ? null : `${h.toFixed(0)} %`, sensors?.hum, "humidity"],
    ["Light", l === null ? null : sensors?.dark ? "Dark" : "Bright", sensors?.light, "light"],
  ] as const;
  return (
    <>
      <dl className="readings">{rows.map(([name, value, s, what]) => (
        <div key={name} data-status={s?.status ?? "disconnected"}>
          <dt>{name}</dt>
          <dd>{value ?? (s?.status === "invalid" || s?.status === "missing" ? "Check sensor" : "No reading")}</dd>
          <dd className="note">{sensorNote(s, what)}{what === "light" && l !== null && `, ${l} of 4095`}</dd>
        </div>
      ))}</dl>
      <Section title="Outside">
        {weather ? <p>{weather.temp.toFixed(0)}° and {weather.desc.toLowerCase()} in {weather.place}.{weather.cached && ` That was ${Math.round(weather.age_min)} minutes ago. The weather service isn't answering now.`}</p>
          : <p className="quiet">{weatherError ?? "Looking out of the window."}</p>}
      </Section>
      <Section title="Over time" side={<Choice label="Time" value={hours} onChange={setHours} options={[[6, "6 h"], [24, "Day"], [168, "Week"]]} />}>
        <Problem>{error}</Problem>
        {data && <>
          <Chart title="Temperature" unit=" °C" digits={1} span={4} start={data.start} step={data.step_s} values={data.temp} />
          <Chart title="Humidity" unit=" %" span={10} floor={0} start={data.start} step={data.step_s} values={data.hum} />
          <Chart title="Light" unit="" span={400} floor={0} start={data.start} step={data.step_s} values={data.light} />
          <p><a href="/export/sensor_readings.csv" download>All readings as a table (CSV)</a></p>
        </>}
      </Section>
    </>
  );
}
