const base = import.meta.env.BASE_URL;

export default function Printing() {
  return (
    <div className="w-screen h-screen overflow-hidden relative bg-bg font-body text-text">
      <div className="absolute left-[6vw] top-[7vh] right-[6vw] flex items-baseline justify-between border-b border-accent/40 pb-[1.6vh]">
        <h1 className="font-display font-bold text-[3.6vw] leading-tight tracking-tight text-primary">Label generation and printing</h1>
        <p className="text-[1.5vw] text-muted">03 / 08</p>
      </div>
      <div className="absolute left-[6vw] top-[28vh] w-[40vw]">
        <p className="text-[2.2vw] font-semibold text-primary">SVG QR labels</p>
        <p className="mt-[1vh] text-[2vw] leading-snug text-muted">Default Pharmacy 80 × 35 mm; dimensions configurable.</p>
        <p className="mt-[3.5vh] text-[2.2vw] font-semibold text-primary">QR content</p>
        <p className="mt-[1vh] text-[2vw] leading-snug text-muted">Base URL plus reference. A manual single URL needs a reference and source.</p>
        <p className="mt-[3.5vh] text-[2.2vw] font-semibold text-primary">Browser print dialog</p>
        <p className="mt-[1vh] text-[2vw] leading-snug text-muted">Select printer; paper matches label size, margins none, scale 100%.</p>
      </div>
      <div className="absolute right-[6vw] top-[28vh] w-[40vw] h-[58vh] bg-primary flex flex-col items-center justify-center">
        <img src={`${base}illustrative-label.svg`} crossOrigin="anonymous" alt="Illustrative synthetic label ST05000491" className="block w-[32vw] aspect-[80/35] bg-card" />
        <div className="mt-[2vh] w-[32vw] flex justify-between text-[1.5vw] text-pale">
          <p>← 80 mm →</p>
          <p>35 mm high</p>
        </div>
        <p className="mt-[3vh] text-[1.5vw] text-pale">Illustrative synthetic label, not a print record</p>
      </div>
    </div>
  );
}
