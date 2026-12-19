import { useState } from "react";
import { del, post, put, type Mode, type SaathiSettings } from "../live/client";
import { useLive } from "../live/store";
import { useAction, useLoad } from "../ui/hooks";
import { Problem } from "../ui/parts";

/** Study mode on and off: Dost transforms into Saathi, who reads deadlines, attendance, grades
 * and the study plan from the Saathi website, and back. */
export function StudyMode() {
  const mode = useLive((l) => l.state?.mode ?? "dost");
  const { busy, error, run } = useAction();
  const to: Mode = mode === "saathi" ? "dost" : "saathi";
  return (
    <>
      <label className="switch"><span>Study mode<small>Dost puts his glasses on and becomes Saathi. Or say "study mode on".</small></span>
        <input type="checkbox" role="switch" checked={mode === "saathi"} disabled={busy} onChange={() => run(() => post("/mode", { mode: to }))} /></label>
      <Problem>{error}</Problem>
    </>
  );
}

/** The Saathi website, the student account it is read for, and its sync token. */
export function SaathiAccountForm() {
  const { data, error, reload } = useLoad<SaathiSettings>("/saathi");
  const [form, setForm] = useState<{ url?: string; email?: string; token?: string }>({});
  const [checked, setChecked] = useState<string | null>(null);
  const { busy, error: failed, run } = useAction();
  if (!data) return <Problem>{error}</Problem>;
  const value = (k: "url" | "email") => form[k] ?? data[k] ?? "";
  const changed = form.url !== undefined || form.email !== undefined || !!form.token?.trim();
  const save = () => run(async () => {
    const body: Record<string, string> = {};
    if (form.url !== undefined) body.url = form.url.trim();
    if (form.email !== undefined) body.email = form.email.trim();
    if (form.token?.trim()) body.token = form.token.trim();
    await put("/saathi", body);
    setForm({});
    setChecked(null);
    reload();
  });
  const check = () => run(async () => {
    setChecked(null);
    try {
      const got = await post<SaathiSettings>("/saathi/check");
      const who = got.account?.name ? `${got.account.name} (${got.account.email})` : got.account?.email ?? got.email;
      setChecked(`Saathi answered for ${who}.`);
    } finally {
      reload();
    }
  });
  const forget = () => run(async () => { await del("/saathi/token"); setChecked(null); reload(); });
  return (
    <>
      {!data.token_set && <ol className="list">
        <li>Open Saathi and sign in with your student account.</li>
        <li>In Saathi's Settings, copy the sync token (the one the browser extension uses).</li>
        <li>Enter your student account and paste the token here.</li>
      </ol>}
      <form className="stack" onSubmit={(e) => { e.preventDefault(); save(); }}>
        <label className="field"><span>Student account</span>
          <input type="email" value={value("email")} onChange={(e) => setForm({ ...form, email: e.target.value })}
            placeholder="you@students.au.edu.pk" maxLength={120} autoComplete="off" spellCheck={false} /></label>
        <label className="field"><span>Sync token</span>
          <input type="password" value={form.token ?? ""} onChange={(e) => setForm({ ...form, token: e.target.value })}
            placeholder={data.token_set ? "Saved. Paste a new one to replace it" : "From Saathi's Settings"} maxLength={200} autoComplete="off" spellCheck={false} /></label>
        <label className="field"><span>Saathi website</span>
          <input type="url" value={value("url")} onChange={(e) => setForm({ ...form, url: e.target.value })} maxLength={200} spellCheck={false} /></label>
        <button className="pill" disabled={busy || !changed}>Save</button>
      </form>
      {data.configured && !changed && <div className="row">
        <button className="pill solid" onClick={check} disabled={busy}>Check the connection</button>
        <button className="pill" onClick={() => { if (confirm("Forget the sync token? Saathi can't read your deadlines until you paste it again.")) forget(); }} disabled={busy}>Forget the token</button>
      </div>}
      {checked && <p className="notice">{checked}</p>}
      {!checked && data.account && <p className="quiet">Last answered for {data.account.name ?? data.account.email}.</p>}
      {!checked && data.error && <p className="notice">{data.error}</p>}
      <Problem>{failed}</Problem>
    </>
  );
}
