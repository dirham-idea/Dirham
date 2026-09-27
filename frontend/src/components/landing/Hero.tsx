import { useEffect, useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import { motion } from "motion/react";
import { ArrowRightIcon, PauseIcon, PlayIcon, SparkleIcon } from "@phosphor-icons/react";
import { Button } from "../ui/button";
import { fadeUp, stagger } from "./motion-variants";

const TEASER_SRC = "/videos/hero-teaser.mp4";
const TEASER_POSTER = "/videos/hero-teaser.jpg";

function Hero() {
  return (
    <section className="relative isolate overflow-x-clip px-4 pt-12 pb-16 md:pt-20 md:pb-20">
      {/* Soft brand blobs — the only decoration DESIGN.md allows on marketing pages. */}
      <div aria-hidden className="absolute -top-48 left-1/2 -z-10 size-[40rem] -translate-x-1/2 rounded-full bg-primary/10 blur-3xl" />
      <div aria-hidden className="absolute top-1/2 -right-40 -z-10 size-96 rounded-full bg-secondary/15 blur-3xl" />

      <motion.div
        initial="hidden"
        animate="visible"
        variants={stagger}
        className="mx-auto flex max-w-4xl flex-col items-center gap-8 text-center"
      >
        <motion.span
          variants={fadeUp}
          className="inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1.5 text-xs font-medium shadow-island"
        >
          <SparkleIcon className="size-3.5 text-orange-700" weight="fill" />
          AI contract review, grounded in your own policies
        </motion.span>

        <motion.div variants={fadeUp} className="flex flex-col gap-5">
          <h1 className="text-4xl font-extrabold leading-tight text-balance sm:text-5xl md:text-6xl">
            Stop reading contracts.{" "}
            <br className="hidden sm:block" />
            {/* Orange is a fill, never a reading color: the brand signal
                sits behind the ink as a highlighter stroke instead. */}
            <span className="bg-linear-to-t from-primary/40 from-30% to-transparent to-30% box-decoration-clone px-1">
              Start understanding them.
            </span>
          </h1>
          <p className="mx-auto max-w-2xl text-lg text-muted-foreground text-pretty md:text-xl">
            Derham reads every clause, checks it against your policy library,
            and cites what it found — in English or Arabic, from upload to a
            signed decision.
          </p>
        </motion.div>

        <motion.div variants={fadeUp} className="flex flex-wrap items-center justify-center gap-3">
          <Button asChild size="lg" className="font-bold text-foreground group">
            <Link to="/dashboard">
              Get started free
              <ArrowRightIcon className="size-4 transition-transform group-hover:translate-x-1" />
            </Link>
          </Button>
          <Button variant="outline" asChild size="lg" className="font-bold">
            <a href="#how-it-works">See how it works</a>
          </Button>
        </motion.div>

        <motion.p variants={fadeUp} className="text-sm text-muted-foreground">
          Built for finance, legal, procurement &amp; government teams
        </motion.p>
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 32 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, delay: 0.45, ease: [0.22, 1, 0.36, 1] }}
        className="relative mx-auto mt-12 max-w-6xl md:mt-16"
      >
        <div aria-hidden className="absolute inset-x-12 -bottom-8 top-16 -z-10 rounded-full bg-primary/20 blur-3xl" />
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
