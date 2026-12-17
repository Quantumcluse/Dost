import { useEffect, useState } from "react";
import { music as send, post, type SpotifyAccount, type Track } from "../live/client";
import { useLive } from "../live/store";
import { countdown } from "../ui/format";
import { useAction, useLoad, useTick } from "../ui/hooks";
import { Icon, Problem, Section } from "../ui/parts";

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
      <p>{m.configured ? "Spotify isn't connected yet." : "Dost can play your songs when he's connected to Spotify. You need Spotify Premium for that."}</p>
      <button className="main" onClick={onSettings}>Connect Spotify</button>
    </>
  );

  const go = (body: Parameters<typeof send>[0]) => run(async () => {
    const r = await send(body);
    if (r.error) setError(r.say || r.text || r.error);
  });
  const at = m.progress_ms === null || !m.duration_ms ? null
    : Math.min(m.duration_ms, m.progress_ms + (m.playing && m.at ? Math.max(0, now - m.at * 1000) : 0));
  return (
    <>
      <div className="now">
        {m.image ? <img src={m.image} alt="" width="112" height="112" /> : <div className="no-cover" />}
        <div>
          <h3>{m.track ?? "Nothing playing"}</h3>
          <p>{m.artist}</p>
          {m.device && <p className="quiet">On {m.device}</p>}
        </div>
      </div>
      {at !== null && m.duration_ms && (
        <div className="progress"><progress max={m.duration_ms} value={at} aria-label="Position in the song" />
          <span>{countdown(at / 1000)}</span><span>{countdown(m.duration_ms / 1000)}</span></div>
      )}
      <div className="transport">
        <button aria-label="Previous song" disabled={busy} onClick={() => go({ action: "previous" })}><Icon name="previous" /></button>
        <button className="main" aria-label={m.playing ? "Pause" : "Play"} disabled={busy} onClick={() => go({ action: m.playing ? "pause" : "resume" })}><Icon name={m.playing ? "pause" : "play"} /></button>
        <button aria-label="Next song" disabled={busy} onClick={() => go({ action: "next" })}><Icon name="next" /></button>
      </div>
      <Problem>{error}</Problem>
      <Section title="Find a song">
        <label className="field"><span>Song or artist</span><input type="search" value={q} onChange={(e) => setQ(e.target.value)} maxLength={200} /></label>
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
      <button onClick={() => change("/spotify/disconnect")} disabled={busy}>Disconnect Spotify</button>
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
        <button disabled={busy || !id?.trim()}>Save Client ID</button>
      </form>
      <Problem>{failed}</Problem>
      {data.configured && <a className="button main" href="/spotify/login" target="_blank" rel="noreferrer">Connect Spotify</a>}
    </>
  );
}
