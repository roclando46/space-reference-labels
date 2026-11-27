export default function Publishing() {
  return (
    <div className="w-screen h-screen overflow-hidden relative bg-bg font-body text-text">
      <div className="absolute left-[6vw] top-[7vh] right-[6vw] flex items-baseline justify-between border-b border-accent/40 pb-[1.6vh]">
        <h1 className="font-display font-bold text-[3.6vw] leading-tight tracking-tight text-primary">Publishing status</h1>
        <p className="text-[1.5vw] text-muted">06 / 08</p>
      </div>
      <div className="absolute left-[6vw] top-[28vh] w-[48vw]">
        <p className="text-[2vw] font-semibold uppercase tracking-[0.08em] text-accent">Published build succeeded</p>
        <p className="mt-[2vh] font-display text-[6.5vw] font-bold leading-none tracking-tight text-primary">27 Nov 2026</p>
        <p className="mt-[3vh] text-[2vw] text-muted">Build 12:58 UTC → succeeded 13:00 UTC</p>
        <p className="mt-[1vh] text-[2vw] text-muted [overflow-wrap:anywhere]">space-reference-labels.replit.app</p>
        <p className="mt-[1vh] text-[2vw] text-muted">VM deployment · public</p>
      </div>
      <div className="absolute right-[6vw] top-[28vh] w-[30vw] bg-warn p-[2vw]">
        <p className="text-[2.2vw] font-bold text-warnink">Still separate checks</p>
        <p className="mt-[2vh] text-[2vw] leading-snug text-warnink">Production staff sign-in.</p>
        <p className="mt-[1.5vh] text-[2vw] leading-snug text-warnink">Post-publish verification of features.</p>
      </div>
    </div>
  );
}
