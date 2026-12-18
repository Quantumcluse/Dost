/** Every face at once, for drawing Dost. Only in `npm run dev`, at /?gallery (add &live to let them move). */
import { Dost, VIEW } from "../avatar/Dost";
import { FACES } from "../avatar/poses";

export function Gallery() {
  const q = new URLSearchParams(location.search), tone = q.get("tone") ?? "light", live = q.has("live"), hero = q.get("hero") as keyof typeof FACES | null;
  if (hero) return (
    <div className="gallery hero" data-tone={tone}>
      <figure className="g-fig" data-face={hero}><svg className="figure-svg" viewBox={VIEW} height="900"><Dost onPet={() => {}} look={FACES[hero]} still={!live} /></svg></figure>
    </div>
  );
  return (
    <div className="gallery" data-tone={tone}>
      {Object.entries(FACES).map(([name, look]) => (
        <figure key={name} className="g-fig" data-face={name}>
          <svg className="figure-svg" viewBox={VIEW} width="290"><Dost onPet={() => {}} look={look} still={!live} /></svg>
          <figcaption>{name}</figcaption>
        </figure>
      ))}
    </div>
  );
}
