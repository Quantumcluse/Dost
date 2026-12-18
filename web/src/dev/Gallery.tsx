/** Every face at once, for drawing Dost. Only in `npm run dev`, at /?gallery. */
import { Dost, VIEW } from "../avatar/Dost";
import { FACES } from "../avatar/poses";

export function Gallery() {
  const tone = new URLSearchParams(location.search).get("tone") ?? "light";
  return (
    <div className="app gallery" data-tone={tone} data-sky={tone === "deep" ? "night" : "day"}>
      <div className="atmosphere"><i className="glow-a" /><i className="glow-b" /><i className="glow-c" /></div>
      {Object.entries(FACES).map(([name, look]) => (
        <figure key={name} className="figure" data-face={name}>
          <svg className="figure-svg" viewBox={VIEW} width="300"><Dost onPet={() => {}} look={look} still /></svg>
          <figcaption>{name}</figcaption>
        </figure>
      ))}
    </div>
  );
}
