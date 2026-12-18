import { useEffect, useState } from "react";
import { music as send, post, type SpotifyAccount, type Track } from "../live/client";
import { useLive } from "../live/store";
import { countdown } from "../ui/format";
import { useAction, useLoad, useTick } from "../ui/hooks";
import { Icon, Problem, Section } from "../ui/parts";

const R = 100, ROUND = 2 * Math.PI * R;

/** The song as a record that turns while it plays; the ring around it is how far it has got. */
export function Music({ onSettings }: { onSettings: () => void }) {
  const m = useLive((l) => l.state?.music);
  const { busy, error, run, setError } = useAction();
  const [q, setQ] = useState(""), [asked, setAsked] = useState("");
  const now = useTick(!!m?.playing);
  useEffect(() => {
    const t = setTimeout(() => setAsked(q.trim()), 450);      // not a request for every letter
    return () => clearTimeout(t);
  }, [q]);
  const searching = !!m?.connected && asked.length > 1;
  const found = useLoad<Track[]>(searching ? `/spotify/search?q=${encodeURIComponent(asked)}` : null);

  if (!m) return <p className="quiet">Waiting for Dost.</p>;
  if (!m.connected) return (
    <>
      <div className="deck"><div className="record"><div className="vinyl"><Icon name="music" /></div></div></div>
      <p className="center">{m.configured ? "Spotify isn't connected yet." : "Dost can play your songs when he's connected to Spotify. You need Spotify Premium for that."}</p>
      <button className="pill solid center" onClick={onSettings}>Connect Spotify</button>
    </>
  );

  const go = (body: Parameters<typeof send>[0]) => run(async () => {
    const r = await send(body);
    if (r.error) setError(r.say || r.text || r.error);
  });
  const at = m.progress_ms === null || !m.duration_ms ? null
    : Math.min(m.duration_ms, m.progress_ms + (m.playing && m.at ? Math.max(0, now - m.at * 1000) : 0));
  const done = at !== null && m.duration_ms ? at / m.duration_ms : 0;
  return (
    <>
      <div className="deck">
        <div className="record" data-playing={!!m.playing}>
          <svg viewBox="-110 -110 220 220" aria-hidden="true">
            <circle className="clock-track" r={R} />
            {at !== null && <circle className="clock-done" r={R} strokeDasharray={`${done * ROUND} ${ROUND}`} transform="rotate(-90)" />}
          </svg>
          <div className="vinyl">{m.image ? <img src={m.image} alt="" /> : <Icon name="music" />}</div>
        </div>
        <h3 className="track">{m.track ?? "Nothing playing"}</h3>
        {m.artist && <p className="artist">{m.artist}</p>}
        {m.device && <p className="quiet">On {m.device}</p>}
        {at !== null && m.duration_ms && (
          <p className="progress"><span aria-label="Position in the song">{countdown(at / 1000)}</span><span>{countdown(m.duration_ms / 1000)}</span></p>
        )}
        <div className="transport">
          <button className="round" aria-label="Previous song" disabled={busy} onClick={() => go({ action: "previous" })}><Icon name="previous" /></button>
          <button className="round solid big" aria-label={m.playing ? "Pause" : "Play"} disabled={busy} onClick={() => go({ action: m.playing ? "pause" : "resume" })}><Icon name={m.playing ? "pause" : "play"} /></button>
          <button className="round" aria-label="Next song" disabled={busy} onClick={() => go({ action: "next" })}><Icon name="next" /></button>
        </div>
        <Problem>{error}</Problem>
      </div>
      <Section title="Find a song">
        <label className="field search"><Icon name="search" /><input type="search" aria-label="Song or artist" placeholder="Song or artist" value={q} onChange={(e) => setQ(e.target.value)} maxLength={200} /></label>
        <Problem>{searching && found.error}</Problem>
        {searching && found.data && (found.data.length ? (
          <ul className="tracks">{found.data.map((t) => (
            <li key={t.uri}><button disabled={busy} onClick={() => go({ action: "play", uri: t.uri })}>
              {t.image ? <img src={t.image} alt="" width="44" height="44" loading="lazy" /> : <span className="no-cover" />}
              <span><b>{t.track}</b><span>{t.artist}</span></span><Icon name="play" />
            </button></li>
          ))}</ul>
        ) : <p className="quiet">No songs found.</p>)}
      </Section>
    </>
  );
}

export function SpotifyAccountForm() {
  const connected = useLive((l) => l.state?.music.connected);
  const { data, error, reload } = useLoad<SpotifyAccount>("/spotify/settings", connected);
  const [id, setId] = useState<string | null>(null);
  const { busy, error: failed, run } = useAction();
  if (!data) return <Problem>{error}</Problem>;
  const change = (path: string, body?: unknown) => run(async () => { await post(path, body); reload(); setId(null); });
  if (data.connected) return (
    <>
      <p>Connected{data.account ? ` as ${data.account}` : ""}.{data.product && data.product !== "premium" ? " Playing songs needs Spotify Premium." : ""}</p>
      <button className="pill" onClick={() => change("/spotify/disconnect")} disabled={busy}>Disconnect Spotify</button>
      <Problem>{failed}</Problem>
    </>
  );
  return (
    <>
      {!data.configured && <ol className="list">
        <li>Open the <a href="https://developer.spotify.com/dashboard" target="_blank" rel="noreferrer">Spotify developer page</a> and create an app.</li>
        <li>Enter this redirect address there: <code>{data.redirect_uri}</code></li>
        <li>Copy the app's Client ID into this box.</li>
      </ol>}
      <form className="stack" onSubmit={(e) => { e.preventDefault(); change("/spotify/settings", { client_id: (id ?? "").trim() }); }}>
        <label className="field"><span>Client ID</span><input value={id ?? data.client_id ?? ""} onChange={(e) => setId(e.target.value)} maxLength={64} spellCheck={false} autoComplete="off" /></label>
        <button className="pill" disabled={busy || !id?.trim()}>Save Client ID</button>
      </form>
      <Problem>{failed}</Problem>
      {data.configured && <a className="pill solid" href="/spotify/login" target="_blank" rel="noreferrer">Connect Spotify</a>}
    </>
  );
}
