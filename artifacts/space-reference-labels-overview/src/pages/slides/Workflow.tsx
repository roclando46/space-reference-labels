export default function Workflow() {
  return (
    <div className="w-screen h-screen overflow-hidden relative bg-bg font-body text-text">
      <div className="absolute left-[6vw] top-[7vh] right-[6vw] flex items-baseline justify-between border-b border-accent/40 pb-[1.6vh]">
        <h1 className="font-display font-bold text-[3.6vw] leading-tight tracking-tight text-primary">Staff workflow</h1>
        <p className="text-[1.5vw] text-muted">02 / 08</p>
      </div>
      <div className="absolute left-[6vw] right-[6vw] top-[30vh] grid grid-cols-4 gap-[2.4vw]">
          <div className="border-t-[0.4vh] border-primary pt-[2vh]">
            <p className="text-[4.5vw] font-bold leading-none text-accent">1</p>
            <p className="mt-[2vh] text-[2.2vw] font-semibold text-text">Choose location</p>
            <p className="mt-[1vh] text-[2vw] leading-snug text-muted">Pick site and building.</p>
          </div>
          <div className="border-t-[0.4vh] border-primary pt-[2vh]">
            <p className="text-[4.5vw] font-bold leading-none text-accent">2</p>
            <p className="mt-[2vh] text-[2.2vw] font-semibold text-text">Choose job type</p>
            <p className="mt-[1vh] text-[2vw] leading-snug text-muted">Range, Single new or Replacement.</p>
          </div>
          <div className="border-t-[0.4vh] border-primary pt-[2vh]">
            <p className="text-[4.5vw] font-bold leading-none text-accent">3</p>
            <p className="mt-[2vh] text-[2.2vw] font-semibold text-text">Preview</p>
            <p className="mt-[1vh] text-[2vw] leading-snug text-muted">Next unused sequence proposed and shown before printing.</p>
          </div>
          <div className="border-t-[0.4vh] border-primary pt-[2vh]">
            <p className="text-[4.5vw] font-bold leading-none text-accent">4</p>
            <p className="mt-[2vh] text-[2.2vw] font-semibold text-text">Confirm</p>
            <p className="mt-[1vh] text-[2vw] leading-snug text-muted">Duplicates need confirmation; already printed labels can be skipped.</p>
          </div>
      </div>
      <div className="absolute left-[6vw] right-[6vw] bottom-[9vh] bg-pale px-[2vw] py-[2.4vh]">
        <p className="text-[2vw] text-primary">Duplicate labels require confirmation; printed labels can be skipped.</p>
      </div>
    </div>
  );
}
