export default function Access() {
  return (
    <div className="w-screen h-screen overflow-hidden relative bg-bg font-body text-text">
      <div className="absolute inset-y-0 left-0 w-[44vw] bg-primary" />
      <div className="absolute left-[6vw] top-[9vh] w-[34vw]">
        <p className="text-[1.5vw] text-pale">05 / 08</p>
        <h1 className="mt-[3vh] font-display font-bold text-[4.4vw] leading-[1.05] tracking-tight text-card">NHSmail controls</h1>
        <p className="mt-[6vh] text-[6vw] font-bold leading-none text-pale">@nhs.net</p>
        <p className="mt-[2vh] text-[2vw] text-pale">Verified, exact-match email required</p>
      </div>
      <div className="absolute left-[50vw] right-[6vw] top-[14vh]">
        <p className="text-[2.2vw] font-semibold text-primary">Protected</p>
        <p className="mt-[1vh] text-[2vw] leading-snug text-text">Label pages, APIs, printing and export.</p>
        <p className="mt-[5vh] text-[2.2vw] font-semibold text-primary">Not in scope</p>
        <p className="mt-[1vh] text-[2vw] leading-snug text-text">Not NHS single sign-on; no Trust-specific membership check.</p>
        <div className="mt-[6vh] bg-warn px-[1.8vw] py-[2.4vh]">
          <p className="text-[2vw] leading-snug text-warnink"><span className="font-bold">No claim</span> of regulated compliance is made.</p>
        </div>
      </div>
    </div>
  );
}
