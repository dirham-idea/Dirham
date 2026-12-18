import { ArrowRightIcon } from "@phosphor-icons/react";
import { Link } from "@tanstack/react-router";
import type { Variants } from "motion/react";
import { useRef } from "react";
import { TimelineContent } from "@/components/ui/timeline-animation";
import { VerticalCutReveal } from "@/components/ui/vertical-cut-reveal";

// Layout adapted from a 21st.dev "about" block; every statement here is a
// product fact, with no invented metrics or social links.
const PHOTO = "https://images.unsplash.com/photo-1505664194779-8beaceb93744?w=2400&q=85&auto=format&fit=crop";

const reveal: Variants = {
  visible: (i: number) => ({ y: 0, opacity: 1, filter: "blur(0px)", transition: { delay: i * 0.18, duration: 0.6, ease: [0.22, 1, 0.36, 1] } }),
  hidden: { filter: "blur(8px)", y: -16, opacity: 0 },
};
const fade: Variants = {
  visible: (i: number) => ({ opacity: 1, filter: "blur(0px)", transition: { delay: i * 0.18, duration: 0.8 } }),
  hidden: { filter: "blur(8px)", opacity: 0 },
};

export default function AboutSection() {
  const ref = useRef<HTMLDivElement>(null);

  return (
    <section ref={ref} id="about" className="px-4 py-20 md:py-28">
      <div className="mx-auto max-w-6xl">
        <div className="relative">
          <TimelineContent
            as="p"
            animationNum={0}
            timelineRef={ref}
            customVariants={reveal}
            className="absolute -top-1 left-0 z-10 text-sm font-medium text-[#5b5f6b] sm:top-1 lg:top-3"
          >
            About Derham
          </TimelineContent>

          <div className="relative">
          <TimelineContent as="figure" animationNum={1} timelineRef={ref} customVariants={fade}>
            <svg className="w-full" viewBox="0 0 100 40" role="img" aria-label="Shelves of bound law volumes in a library">
              <defs>
                <clipPath id="about-clip" clipPathUnits="objectBoundingBox">
                  <path d="M0.0998072 1H0.422076H0.749756C0.767072 1 0.774207 0.961783 0.77561 0.942675V0.807325C0.777053 0.743631 0.791844 0.731953 0.799059 0.734076H0.969813C0.996268 0.730255 1.00088 0.693206 0.999875 0.675159V0.0700637C0.999875 0.0254777 0.985045 0.00477707 0.977629 0H0.902473C0.854975 0 0.890448 0.138535 0.850165 0.138535H0.0204424C0.00408849 0.142357 0 0.180467 0 0.199045V0.410828C0 0.449045 0.0136283 0.46603 0.0204424 0.469745H0.0523086C0.0696245 0.471019 0.0735527 0.497877 0.0733523 0.511146V0.915605C0.0723903 0.983121 0.090588 1 0.0998072 1Z" />
                </clipPath>
                <linearGradient id="about-tint" x1="0" y1="0" x2="0" y2="1">
                  <stop offset=".55" stopColor="#0b0d13" stopOpacity="0" />
                  <stop offset="1" stopColor="#0b0d13" stopOpacity=".25" />
                </linearGradient>
              </defs>
              <g clipPath="url(#about-clip)">
                <image href={PHOTO} width="100%" height="100%" preserveAspectRatio="xMidYMid slice" />
                <rect width="100%" height="100%" fill="url(#about-tint)" />
              </g>
            </svg>
          </TimelineContent>
            {/* sits exactly in the notch the frame leaves at the bottom right */}
            <TimelineContent
              as="div"
              animationNum={3}
              timelineRef={ref}
              customVariants={reveal}
              className="absolute right-0 bottom-0 hidden h-[26.6%] w-[22.5%] flex-col items-end justify-center text-right lg:flex"
            >
              <p className="text-4xl leading-none font-semibold text-[#ca3500]">4 steps</p>
              <p className="mt-2 text-sm text-[#5b5f6b]">from upload to a decision</p>
            </TimelineContent>
          </div>

          <TimelineContent
            as="div"
            animationNum={2}
            timelineRef={ref}
            customVariants={reveal}
            className="flex flex-col gap-1 py-4 text-sm sm:flex-row sm:flex-wrap sm:gap-x-4 sm:text-base"
          >
            <p>
              <span className="font-semibold text-[#ca3500]">English and Arabic</span> <span className="text-[#5b5f6b]">in every review</span>
            </p>
            <span aria-hidden className="hidden text-[#c9cdd6] sm:inline">|</span>
            <p>
              <span className="font-semibold text-[#ca3500]">Journal Officiel</span> <span className="text-[#5b5f6b]">as the legal source</span>
            </p>
            <span aria-hidden className="hidden text-[#c9cdd6] sm:inline">|</span>
            <p>
              <span className="font-semibold text-[#ca3500]">Every clause</span> <span className="text-[#5b5f6b]">checked against your policies</span>
            </p>
            <p className="lg:hidden">
              <span className="font-semibold text-[#ca3500]">4 steps</span> <span className="text-[#5b5f6b]">from upload to a decision</span>
            </p>
          </TimelineContent>
        </div>

        <div className="mt-6 grid gap-10 md:grid-cols-3 md:gap-8">
          <div className="md:col-span-2">
            <h2 className="mb-8 text-3xl leading-[1.1] font-semibold tracking-[-0.02em] text-[#0d0f14] md:text-5xl">
              <VerticalCutReveal splitBy="words" staggerDuration={0.08} reverse transition={{ type: "spring", stiffness: 250, damping: 30, delay: 0.5 }}>
                Contract review grounded in Algerian law
              </VerticalCutReveal>
            </h2>
            <div className="grid gap-6 text-[15px] leading-relaxed text-[#5b5f6b] md:grid-cols-2 md:gap-8">
              <TimelineContent as="p" animationNum={5} timelineRef={ref} customVariants={reveal}>
                Derham reads each contract the way a careful reviewer would. It pulls out the parties, dates and obligations, then checks every
                clause against the policies your team has written.
              </TimelineContent>
              <TimelineContent as="p" animationNum={6} timelineRef={ref} customVariants={reveal}>
                When a clause breaks a rule, the finding cites the article of Algerian law behind it, quoted from the Journal Officiel, so your
                lawyers can check it in seconds.
              </TimelineContent>
            </div>
          </div>

          <div className="md:col-span-1 md:text-right">
            <TimelineContent as="p" animationNum={7} timelineRef={ref} customVariants={reveal} className="text-2xl font-semibold text-[#ca3500]">
              Derham
            </TimelineContent>
            <TimelineContent as="p" animationNum={8} timelineRef={ref} customVariants={reveal} className="mt-1 text-sm text-[#5b5f6b]">
              Contract review for Algerian law
            </TimelineContent>
            <TimelineContent as="p" animationNum={9} timelineRef={ref} customVariants={reveal} className="mt-8 font-medium text-[#1d1f26]">
              Ready to review your next contract?
            </TimelineContent>
            <TimelineContent as="div" animationNum={10} timelineRef={ref} customVariants={reveal} className="mt-4 md:flex md:justify-end">
              <Link
                to="/dashboard"
                className="group inline-flex items-center gap-2 rounded-[10px] bg-[#15171c] px-5 py-3 text-sm font-semibold text-white shadow-[0_10px_24px_-12px_rgba(21,23,28,.6)] transition-colors hover:bg-[#0b0c10] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#ff9500]"
              >
                Get started
                <ArrowRightIcon size={16} weight="bold" className="transition-transform duration-300 group-hover:translate-x-1" />
              </Link>
            </TimelineContent>
          </div>
        </div>
      </div>
    </section>
  );
}
