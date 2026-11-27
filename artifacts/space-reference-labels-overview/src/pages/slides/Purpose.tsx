const base = import.meta.env.BASE_URL;

export default function Purpose() {
  return (
    <div className="w-screen h-screen overflow-hidden relative bg-bg font-body text-text">
      <div className="absolute inset-y-0 right-0 w-[42vw] bg-pale" />
      <div className="absolute left-[6vw] top-[9vh] w-[46vw]">
        <p className="text-[1.6vw] font-semibold uppercase tracking-[0.1em] text-accent">Essentia · Project overview</p>
        <h1 className="mt-[3vh] font-display font-bold text-[6vw] leading-[1.02] tracking-tight text-primary">Space Reference Labels</h1>
        <p className="mt-[4vh] text-[2.3vw] leading-snug text-text">Purpose: print consistent QR labels that tie each room to its space reference.</p>
        <p className="mt-[3vh] text-[2.1vw] leading-snug text-muted">Audience: Essentia estates staff who issue, replace and track room labels.</p>
      </div>
      <div className="absolute right-[5vw] top-[24vh] w-[34vw] bg-card shadow-[0_1vh_4vh_rgba(31,78,121,0.15)] p-[1.6vw]">
        <img src={`${base}illustrative-label.svg`} crossOrigin="anonymous" alt="Illustrative synthetic label ST05000491" className="block w-full aspect-[80/35] border border-pale" />
        <p className="mt-[1.6vh] text-[1.5vw] text-muted">Illustrative synthetic label · 80 × 35 mm</p>
      </div>
      <p className="absolute left-[6vw] bottom-[7vh] text-[1.5vw] text-muted">Python Flask · SQLite · browser printing</p>
    </div>
  );
}
