import { motion } from "motion/react";

const RIM_LAYERS = 14;
const DEPTH_RATIO = 0.104;

const faceGradient =
  "radial-gradient(circle at 32% 26%, #ffd48a 0%, #ff9500 62%, #dd7e05 100%)";
const rimGradient =
  "linear-gradient(135deg, #ffc061 0%, #ff9500 55%, #b96706 100%)";

// A CSS-only "3D" coin: the front/back faces plus a stack of thin rim
// layers offset along the z-axis give the disc real thickness when it
// rotates, instead of a single flat image squashing into a line.
// With `cycle` set, the coin holds still (logo forward) for the first half of
// each cycle and turns once in the second half, so it can be timed against a
// sequence around it; without it the coin spins steadily.
function Coin3D({ size = 250, cycle, sheen = true }: { size?: number; cycle?: number; sheen?: boolean }) {
  const DEPTH = size * DEPTH_RATIO;
  return (
    <div
      className="relative"
      style={{ width: size, height: size, perspective: 1400 }}
    >
      <motion.div
        className="absolute inset-0"
        // Timed coins run on CSS so they share one clock with the CSS
        // timeline around them; Motion starts its own clock and drifts.
        {...(cycle
          ? { style: {
                transformStyle: "preserve-3d",
                // longhands, so a parent stylesheet can still pause it
                animationName: "coin-review",
                animationDuration: `${cycle}s`,
                animationTimingFunction: "cubic-bezier(.45,0,.55,1)",
                animationIterationCount: "infinite",
              }, }
          : { style: { transformStyle: "preserve-3d" }, animate: { rotateY: 360 }, transition: { duration: 14, repeat: Infinity, ease: "linear" } })}
      >
        {Array.from({ length: RIM_LAYERS }).map((_, i) => {
          const t = i / (RIM_LAYERS - 1);
          const z = (t - 0.5) * DEPTH;
          return (
            <div
              key={i}
              className="absolute inset-0 rounded-full"
              style={{ transform: `translateZ(${z}px)`, background: rimGradient }}
            />
          );
        })}

        <div
          className="absolute inset-0 rounded-full flex items-center justify-center"
          style={{
            transform: `translateZ(${DEPTH / 2}px)`,
            backfaceVisibility: "hidden",
            background: faceGradient,
          }}
        >
          <img
            alt=""
            src="logo-square.svg"
            className="w-[76%] h-[76%] object-contain"
            style={{ filter: "drop-shadow(0 2px 3px rgba(0,0,0,0.15))" }}
          />
        </div>

        <div
          className="absolute inset-0 rounded-full flex items-center justify-center"
          style={{
            transform: `translateZ(${-DEPTH / 2}px) rotateY(180deg)`,
            backfaceVisibility: "hidden",
            background: faceGradient,
          }}
        >
          <img
            alt=""
            src="logo-square.svg"
            className="w-[76%] h-[76%] object-contain"
            style={{
              transform: "scaleX(-1)",
              filter: "drop-shadow(0 2px 3px rgba(0,0,0,0.15))",
            }}
          />
        </div>
      </motion.div>

      {/* fixed light sheen — stays put while the coin rotates beneath it */}
      {sheen && <div
        className="absolute inset-0 rounded-full pointer-events-none"
        style={{
          background:
            "radial-gradient(circle at 30% 22%, rgba(255,255,255,0.55), transparent 45%), radial-gradient(circle at 75% 85%, rgba(0,0,0,0.18), transparent 50%)",
          mixBlendMode: "overlay",
        }}
      />}
    </div>
  );
}

export default Coin3D;
