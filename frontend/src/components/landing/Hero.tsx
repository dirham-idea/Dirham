import { useEffect, useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import { motion } from "motion/react";
import { ArrowRightIcon, PauseIcon, PlayIcon } from "@phosphor-icons/react";
import { Button } from "../ui/button";
import HeroFlowLines from "./HeroFlowLines";
import { fadeUp, stagger } from "./motion-variants";

const TEASER_SRC = "/videos/hero-teaser.mp4";
const TEASER_POSTER = "/videos/hero-teaser.jpg";

function Hero() {
  return (
    <section className="relative isolate overflow-x-clip px-4 pt-16 pb-16 md:pt-32 md:pb-24">
      {/* One calm light from the top, a low warm fade under the content and
          hairlines that flow in from each wall: no blurred colour blobs. */}
      <div
        aria-hidden
        className="absolute inset-0 -z-20 bg-[radial-gradient(900px_420px_at_50%_280px,rgba(255,255,255,.9),rgba(255,255,255,0))]"
      />
      <div
        aria-hidden
        className="absolute top-[260px] left-1/2 -z-10 h-[760px] w-[1500px] -translate-x-1/2 bg-[radial-gradient(closest-side,rgba(255,165,30,.30),rgba(255,181,52,.13)_50%,rgba(255,181,52,0))]"
      />
      <HeroFlowLines />

      <motion.div
        initial="hidden"
        animate="visible"
        variants={stagger}
        className="mx-auto flex max-w-4xl flex-col items-center gap-8 text-center"
      >
        <motion.div variants={fadeUp} className="flex flex-col gap-5">
          <h1 className="text-4xl font-semibold tracking-[-0.025em] leading-tight text-balance sm:text-5xl md:text-6xl">
            Stop reading{" "}
            <span className="font-serif font-semibold tracking-[-0.015em] text-[#ca3500]">contracts</span>.{" "}
            <br className="hidden sm:block" />
            Start understanding them.
          </h1>
          <p className="mx-auto max-w-2xl text-lg text-[#5b5f6b] text-pretty md:text-xl">
            Derham checks every clause against your own policies
          </p>
        </motion.div>

        <motion.div variants={fadeUp} className="flex flex-wrap items-center justify-center gap-3">
          <Button asChild size="lg" className="rounded-[10px] font-bold text-foreground group">
            <Link to="/dashboard">
              Get started free
              <ArrowRightIcon className="size-4 transition-transform group-hover:translate-x-1" />
            </Link>
          </Button>
          <Button
            variant="outline"
            asChild
            size="lg"
            className="rounded-[10px] border-0 bg-white font-bold shadow-[inset_0_0_0_1px_rgba(11,12,15,.12)] hover:bg-[#f7f8fb]"
          >
            <a href="#how-it-works">See how it works</a>
          </Button>
        </motion.div>
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 32 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, delay: 0.45, ease: [0.22, 1, 0.36, 1] }}
        className="relative mx-auto mt-16 max-w-6xl md:mt-32"
      >
        <div
          aria-hidden
          className="absolute -bottom-10 left-1/2 -z-10 h-[120px] w-[1100px] max-w-[120%] -translate-x-1/2 rounded-full bg-[radial-gradient(closest-side,rgba(16,18,28,.10),rgba(16,18,28,0))]"
        />
        <HeroTeaser />
      </motion.div>
    </section>
  );
}

// The teaser is a silent product walkthrough: it autoplays muted and loops,
// but stays pausable (WCAG 2.2.2 — moving content over 5s needs a pause
// control), never starts under reduced motion, and pauses while off-screen
// so a background tab or a scrolled-away hero doesn't keep decoding frames.
function HeroTeaser() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [reducedMotion] = useState(
    () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
  // Set by the pause button (and by reduced motion) so scrolling back into
  // view never overrides someone who chose to stop the video.
  const userPausedRef = useRef(reducedMotion);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    video.muted = true;

    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) video.pause();
      else if (!userPausedRef.current) video.play().catch(() => setPlaying(false));
    });
    observer.observe(video);
    return () => observer.disconnect();
  }, []);

  const toggle = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      userPausedRef.current = false;
      video.play().catch(() => setPlaying(false));
    } else {
      userPausedRef.current = true;
      video.pause();
    }
  };

  return (
    <div className="rounded-2xl border bg-card p-2 shadow-island">
      <div className="flex items-center gap-3 px-3 pt-1 pb-3">
        <img src="/logo-square.svg" alt="" className="size-5" />
        <span className="rounded-full bg-muted px-3 py-1 text-xs font-medium text-muted-foreground">
          derham.serveirc.com
        </span>
      </div>
      <div className="relative overflow-hidden rounded-xl border bg-muted">
        <video
          ref={videoRef}
          src={TEASER_SRC}
          poster={TEASER_POSTER}
          autoPlay={!reducedMotion}
          muted
          loop
          playsInline
          preload="auto"
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          aria-label="Product teaser: a contract is uploaded, its clauses are checked against your policies, a risky clause is regenerated, then approved and signed."
          className="block aspect-video w-full object-cover"
        />
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={toggle}
          aria-label={playing ? "Pause teaser video" : "Play teaser video"}
          className="absolute right-4 bottom-4 bg-card/90 shadow-island backdrop-blur"
        >
          {playing ? <PauseIcon className="size-4" weight="fill" /> : <PlayIcon className="size-4" weight="fill" />}
        </Button>
      </div>
    </div>
  );
}

export default Hero;
