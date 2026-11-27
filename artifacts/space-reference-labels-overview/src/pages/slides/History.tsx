export default function History() {
  return (
    <div className="w-screen h-screen overflow-hidden relative bg-bg font-body text-text">
      <div className="absolute left-[6vw] top-[7vh] right-[6vw] flex items-baseline justify-between border-b border-accent/40 pb-[1.6vh]">
        <h1 className="font-display font-bold text-[3.6vw] leading-tight tracking-tight text-primary">History and reprints</h1>
        <p className="text-[1.5vw] text-muted">04 / 08</p>
      </div>
      <div className="absolute left-[6vw] right-[6vw] top-[26vh]">
        <div className="grid grid-cols-12 gap-[2vw] border-b border-accent/30 py-[2.2vh]">
          <p className="col-span-4 text-[2.2vw] font-semibold text-primary">Job log</p>
          <p className="col-span-8 text-[2vw] leading-snug text-text">Every print job is recorded.</p>
        </div>
        <div className="grid grid-cols-12 gap-[2vw] border-b border-accent/30 py-[2.2vh]">
          <p className="col-span-4 text-[2.2vw] font-semibold text-primary">Reprint</p>
          <p className="col-span-8 text-[2vw] leading-snug text-text">Selected labels within one job, as a linked reprint job.</p>
        </div>
        <div className="grid grid-cols-12 gap-[2vw] border-b border-accent/30 py-[2.2vh]">
          <p className="col-span-4 text-[2.2vw] font-semibold text-primary">Skipped refs</p>
          <p className="col-span-8 text-[2vw] leading-snug text-text">Shown for new records; older records may lack them.</p>
        </div>
        <div className="grid grid-cols-12 gap-[2vw] border-b border-accent/30 py-[2.2vh]">
          <p className="col-span-4 text-[2.2vw] font-semibold text-primary">Undo</p>
          <p className="col-span-8 text-[2vw] leading-snug text-text">Mark a failed print job as undone; release its numbers.</p>
        </div>
        <div className="grid grid-cols-12 gap-[2vw] border-b border-accent/30 py-[2.2vh]">
          <p className="col-span-4 text-[2.2vw] font-semibold text-primary">Export</p>
          <p className="col-span-8 text-[2vw] leading-snug text-text">Excel workbook of the log.</p>
        </div>
      </div>
    </div>
  );
}
