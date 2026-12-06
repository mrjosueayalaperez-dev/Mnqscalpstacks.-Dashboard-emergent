import React from "react";
import { BANNER, LOCKED_COPY, RISK_DISCLOSURE } from "./freeBannerCopy";

/**
 * Free-vs-$30,000 banner — mounted at the very top of the dashboard
 * landing page (above the execution strip and the chart area).
 *
 * Design and copy are lifted from the founder-approved preview Space
 * `dashboard-banner-preview-free-vs-30-000`: dark dashboard background,
 * golden Cinzel letters, Vincere Portfolios side vs M&Q University side
 * with the gold VS medallion, the "Knowledge is the legacy" foot, the
 * locked EN/ES copy blocks (the dashboard has no language toggle, so
 * both blocks render, as the preview presents them), and the full
 * futures risk disclosure in small print. All strings live in
 * freeBannerCopy.js and are pinned verbatim by node tests — do not
 * reword without a new founder approval.
 */

const GOLD_LINE = "border-[rgba(212,175,55,0.5)]";

function CardIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="3" y="6" width="18" height="13" rx="2" stroke="#6A6A82" strokeWidth="2" />
      <path d="M3 10h18" stroke="#6A6A82" strokeWidth="2" />
    </svg>
  );
}

function CapIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M12 3L2 8l10 5 10-5-10-5z" fill="#F0C75E" />
      <path d="M6 10.5V16c0 1.5 2.7 3 6 3s6-1.5 6-3v-5.5" stroke="#F0C75E" strokeWidth="2" fill="none" />
    </svg>
  );
}

function XIcon() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true" className="mt-[2px] shrink-0">
      <path d="M6 6l12 12M18 6L6 18" stroke="#C0392B" strokeWidth="2.4" strokeLinecap="round" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true" className="mt-[2px] shrink-0">
      <path d="M4 12.5l5 5L20 6.5" stroke="#F0C75E" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ArrowIcon() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M5 12h14M13 6l6 6-6 6" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function LockedCopyCard({ copy, es }) {
  return (
    <div className={`rounded-[14px] p-[20px_22px] text-white ${es ? "bg-[#23233A]" : "bg-[#191936]"}`}>
      <div className="mb-[10px] text-[11px] font-extrabold uppercase tracking-[0.12em] text-[#F5A623]">
        {copy.langLabel}
      </div>
      <p className="font-cinzel m-0 mb-[8px] text-[20px] font-extrabold leading-[1.25] tracking-[0.02em] text-[#F0C75E]">
        {copy.headline}
      </p>
      <p className="m-0 mb-[14px] text-[14px] leading-[1.5] text-[#C9C9DE]">{copy.body}</p>
      <p className="m-0 text-[13px] font-bold text-[#E8D9B8]">{copy.ctaLine}</p>
    </div>
  );
}

export default function FreeBanner() {
  return (
    <div data-testid="free-banner-wrap">
      <section
        data-testid="free-banner"
        role="region"
        aria-label={BANNER.ariaLabel}
        className={`overflow-hidden rounded-2xl border ${GOLD_LINE} bg-[#10101E] text-[#F2EFE4] shadow-[0_14px_34px_rgba(0,0,0,0.35)]`}
      >
        {/* Golden headline band */}
        <div className={`border-b ${GOLD_LINE} bg-[#10101E] px-[22px] pb-[18px] pt-[22px] text-center`}>
          <p className="m-0 mb-[10px] text-[11px] font-bold uppercase tracking-[0.34em] text-[#D4AF37]">
            {BANNER.kicker}
          </p>
          <h3 className="font-cinzel m-0 text-[clamp(21px,3.6vw,34px)] font-extrabold leading-[1.18] tracking-[0.045em] text-[#F0C75E]">
            {BANNER.headlineBefore}{" "}
            <span className="font-semibold text-[#CFC39A]">{BANNER.headlineDash}</span>{" "}
            {BANNER.headlineAfter}
          </h3>
          <div className="mx-auto mt-[14px] flex max-w-[520px] items-center gap-3" aria-hidden="true">
            <span className="h-px flex-1 bg-[rgba(212,175,55,0.5)]" />
            <i className="block h-[7px] w-[7px] rotate-45 bg-[#D4AF37]" />
            <span className="h-px flex-1 bg-[rgba(212,175,55,0.5)]" />
          </div>
          <p className="m-0 mt-[10px] text-[13px] tracking-[0.02em] text-[#B9B49A]">{BANNER.sub}</p>
        </div>

        {/* Them / VS / Free */}
        <div className="relative grid grid-cols-1 md:grid-cols-[1fr_auto_1fr] md:items-stretch">
          <div className="bg-[#171724] px-[22px] pb-[18px] pt-[20px]">
            <div className="flex items-center gap-2 text-[11px] font-extrabold uppercase tracking-[0.14em] text-[#9A9582]">
              <CardIcon />
              {BANNER.them.kicker}
            </div>
            <div className="font-mono mb-[4px] mt-[12px] text-[clamp(36px,4.6vw,50px)] font-bold leading-none tracking-[-0.03em] text-[#8E8A76] line-through decoration-[#C0392B] decoration-[4px]">
              {BANNER.them.price}
            </div>
            <div className="text-[13.5px] font-bold text-[#A5A18E]">{BANNER.them.priceSub}</div>
            <p className="mb-[14px] mt-[2px] text-[13px] text-[#ABA78F]">{BANNER.them.who}</p>
            <ul className="m-0 grid list-none gap-[9px] p-0">
              {BANNER.them.points.map((point) => (
                <li key={point} className="flex items-start gap-[9px] text-[13.5px] leading-[1.45] text-[#B0AC99]">
                  <XIcon />
                  <span>{point}</span>
                </li>
              ))}
            </ul>
          </div>

          <div
            aria-hidden="true"
            className="relative z-[2] mx-auto -my-[23px] grid h-[46px] w-[46px] shrink-0 place-items-center self-center rounded-full border-[3px] border-[#10101E] bg-[#D4AF37] text-[13px] font-black tracking-[0.05em] text-[#191936] md:-mx-[23px] md:my-auto"
          >
            {BANNER.vs}
          </div>

          <div className={`border-t ${GOLD_LINE} bg-[#1D1D38] px-[22px] pb-[18px] pt-[20px] text-white md:border-l md:border-t-0`}>
            <div className="flex items-center gap-2 text-[11px] font-extrabold uppercase tracking-[0.14em] text-[#F0C75E]">
              <CapIcon />
              {BANNER.free.kicker}
            </div>
            <div className="font-cinzel mb-[4px] mt-[12px] text-[clamp(40px,5vw,56px)] font-bold leading-none tracking-[0.06em] text-[#F0C75E]">
              {BANNER.free.price}
            </div>
            <div className="text-[13.5px] font-bold text-[#EAD9A4]">{BANNER.free.priceSub}</div>
            <p className="mb-[14px] mt-[2px] text-[13px] text-[#B9B9D6]">{BANNER.free.who}</p>
            <ul className="m-0 grid list-none gap-[9px] p-0">
              {BANNER.free.points.map((point) => (
                <li key={point} className="flex items-start gap-[9px] text-[13.5px] leading-[1.45] text-[#ECECF6]">
                  <CheckIcon />
                  <span>{point}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Motto foot */}
        <div className={`flex flex-wrap items-center justify-between gap-3 border-t ${GOLD_LINE} bg-[#0B0B16] px-[22px] py-[16px] text-white`}>
          <div>
            <div className="font-cinzel text-[15.5px] font-bold tracking-[0.05em] text-[#EAD9A4]">
              {BANNER.mottoBefore} <span className="text-[#F0C75E]">{BANNER.mottoAfter}</span>
            </div>
            <div className="mt-[3px] text-[12.5px] font-semibold text-[#A9A9C4]">{BANNER.footSub}</div>
          </div>
          <a
            href="#locked-copy"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-[10px] bg-[#D4AF37] px-[18px] py-[11px] text-[14px] font-extrabold text-[#191936] no-underline hover:bg-[#F0C75E]"
          >
            {BANNER.cta}
            <ArrowIcon />
          </a>
        </div>

        {/* Futures risk disclosure — small print */}
        <p className={`m-0 border-t ${GOLD_LINE} bg-[#0B0B16] px-[22px] py-[12px] text-[11px] leading-[1.55] text-[#8E8CA3]`}>
          <strong className="font-bold text-[#C9C9DE]">{RISK_DISCLOSURE.label}</strong>{" "}
          {RISK_DISCLOSURE.body}
        </p>
      </section>

      {/* Locked bilingual copy — rendered as designed in the preview
          (the dashboard has no language toggle). */}
      <div id="locked-copy" data-testid="free-banner-locked-copy" className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
        <LockedCopyCard copy={LOCKED_COPY.en} />
        <LockedCopyCard copy={LOCKED_COPY.es} es />
      </div>
    </div>
  );
}
