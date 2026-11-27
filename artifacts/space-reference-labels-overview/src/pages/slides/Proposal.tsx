export default function Proposal() {
  return (
    <div className="w-screen h-screen overflow-hidden relative bg-bg font-body text-text">
      <div className="absolute left-[6vw] top-[7vh] right-[6vw] flex items-baseline justify-between border-b border-accent/40 pb-[1.6vh]">
        <h1 className="font-display font-bold text-[3.6vw] leading-tight tracking-tight text-primary">Proposed: floor plans and miCAD</h1>
        <p className="text-[1.5vw] text-muted">07 / 08</p>
      </div>
      <p className="absolute left-[6vw] top-[23vh] bg-pale px-[1vw] py-[0.6vh] text-[1.6vw] font-semibold text-primary">Proposal only · no confirmed API or active integration</p>
      <div className="absolute left-[6vw] right-[6vw] top-[36vh] flex items-center gap-[1.6vw]">
        <div className="flex-1 border-t-[0.4vh] border-primary pt-[1.6vh]"><p className="text-[2.2vw] font-semibold text-text">Site</p></div>
        <p className="text-[2.4vw] text-accent">→</p>
        <div className="flex-1 border-t-[0.4vh] border-primary pt-[1.6vh]"><p className="text-[2.2vw] font-semibold text-text">Building</p></div>
        <p className="text-[2.4vw] text-accent">→</p>
        <div className="flex-1 border-t-[0.4vh] border-primary pt-[1.6vh]"><p className="text-[2.2vw] font-semibold text-text">Floor</p></div>
        <p className="text-[2.4vw] text-accent">→</p>
        <div className="flex-1 border-t-[0.4vh] border-primary pt-[1.6vh]"><p className="text-[2.2vw] font-semibold text-text">Revision</p></div>
        <p className="text-[2.4vw] text-accent">→</p>
        <div className="flex-1 border-t-[0.4vh] border-accent pt-[1.6vh]"><p className="text-[2.2vw] font-semibold text-primary">Space refs</p></div>
      </div>
      <div className="absolute left-[6vw] right-[6vw] top-[56vh] grid grid-cols-2 gap-[4vw]">
        <div>
          <p className="text-[2.2vw] font-semibold text-primary">Floor-plan repository</p>
          <p className="mt-[1vh] text-[2vw] leading-snug text-muted">Plans indexed by site, building, floor and revision, linked to space references.</p>
        </div>
        <div>
          <p className="text-[2.2vw] font-semibold text-primary">miCAD integration</p>
          <p className="mt-[1vh] text-[2vw] leading-snug text-muted">Subject to vendor API or approved exports, permissions, licensing and security review.</p>
        </div>
      </div>
    </div>
  );
}
