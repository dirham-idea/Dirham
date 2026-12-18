// The joint between two landing sections: a soft warm wash that blends one
// section into the next, and a hairline of brand orange that draws out from
// the centre as the seam scrolls into view. It is CSS only: the draw is a
// scroll-driven `transform: scaleX`, which runs on the compositor (no JS, no
// layout work), and browsers without scroll timelines just show it drawn.
function SectionSeam() {
  return (
    <div aria-hidden className="seam relative h-32 overflow-hidden md:h-40">
      {/* eased stops so the wash fades out without banding */}
      <div className="absolute inset-0 bg-[radial-gradient(60%_50%_at_50%_50%,rgba(255,170,50,.14)_0%,rgba(255,170,50,.09)_30%,rgba(255,170,50,.04)_55%,rgba(255,170,50,.01)_75%,transparent_100%)]" />
      <div className="seam-line absolute top-1/2 left-1/2 h-px w-[min(880px,80%)] -translate-x-1/2 bg-[linear-gradient(in_oklch_90deg,transparent,#ffb534_25%,#ff9500_50%,#ffb534_75%,transparent)]" />
      <div className="seam-line absolute top-1/2 left-1/2 h-3 w-[min(520px,50%)] -translate-x-1/2 -translate-y-1/2 bg-[radial-gradient(closest-side,rgba(255,149,0,.28),transparent)]" />
    </div>
  );
}

export default SectionSeam;
