export default function NextSteps() {
  return (
    <div className="w-screen h-screen overflow-hidden relative bg-bg font-body text-text">
      <div className="absolute inset-x-0 bottom-0 h-[70vh] bg-pale" />
      <div className="absolute left-[6vw] top-[9vh]">
        <p className="text-[1.5vw] text-muted">08 / 08</p>
        <h1 className="mt-[2vh] font-display font-bold text-[5vw] leading-tight tracking-tight text-primary">Next steps</h1>
      </div>
      <div className="absolute left-[6vw] right-[6vw] top-[36vh]">
        <div className="flex items-baseline gap-[2.4vw] border-b border-accent/40 py-[2.6vh]">
          <p className="text-[3.6vw] font-bold leading-none text-accent">1</p>
          <p className="text-[2.6vw] text-text">Verify live staff access on the published app.</p>
        </div>
        <div className="flex items-baseline gap-[2.4vw] border-b border-accent/40 py-[2.6vh]">
          <p className="text-[3.6vw] font-bold leading-none text-accent">2</p>
          <p className="text-[2.6vw] text-text">Confirm backup and storage lifecycle for label history.</p>
        </div>
        <div className="flex items-baseline gap-[2.4vw] border-b border-accent/40 py-[2.6vh]">
          <p className="text-[3.6vw] font-bold leading-none text-accent">3</p>
          <p className="text-[2.6vw] text-text">Agree a floor-plan pilot and assess miCAD feasibility.</p>
        </div>
      </div>
    </div>
  );
}
