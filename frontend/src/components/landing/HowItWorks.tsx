import { CheckCircleIcon, ShieldCheckIcon, SparkleIcon, UploadSimpleIcon, type Icon } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useState } from "react";
import { fadeUp, viewport } from "./motion-variants";

type Step = {
  title: string;
  description: string;
  icon: Icon;
};

// Fixed canvas coordinate system — a hand-routed diagram rather than a
// fluid layout, so the elbow edges always land exactly on the node
// handles regardless of viewport (wrapped in an overflow-x-auto shell
// for narrow screens).
const CANVAS_W = 900;
const CANVAS_H = 580;
const NODE_W = 340;
const NODE_H = 86;
const ROW_GAP = 148;

const NODES = [
  { x: 24, y: 24 },
  { x: CANVAS_W - 24 - NODE_W, y: 24 + ROW_GAP },
  { x: 24, y: 24 + ROW_GAP * 2 },
  { x: CANVAS_W - 24 - NODE_W, y: 24 + ROW_GAP * 3 },
];

// The reveal is chained end-to-end: node appears, then (only once it has
// finished appearing) its outgoing edge starts drawing, and the next node
// only appears once that edge has fully reached it.
const NODE_DUR = 0.4;
const EDGE_DUR = 0.5;
const STEP_TIME = NODE_DUR + EDGE_DUR;
const nodeDelay = (i: number) => i * STEP_TIME;
const edgeDelay = (i: number) => i * STEP_TIME + NODE_DUR;

function handle(i: number, edge: "top" | "bottom") {
  const n = NODES[i];
  return {
    x: n.x + NODE_W / 2,
    y: edge === "top" ? n.y : n.y + NODE_H,
  };
}

function elbowPath(i: number) {
  const from = handle(i, "bottom");
  const to = handle(i + 1, "top");
  const midY = (from.y + to.y) / 2;
  return `M ${from.x} ${from.y} L ${from.x} ${midY} L ${to.x} ${midY} L ${to.x} ${to.y}`;
}

function HowItWorks() {
  const [hovered, setHovered] = useState<number | null>(null);

  const steps: Step[] = [
    {
      title: "Upload Contract",
      description: "PDF or DOCX, OCR-extracted instantly",
      icon: UploadSimpleIcon,
    },
    {
      title: "AI Analysis",
      description: "Key data, risks, and gaps flagged",
      icon: SparkleIcon,
    },
    {
      title: "Secure Storage",
      description: "Immutable, versioned, verifiable",
      icon: ShieldCheckIcon,
    },
    {
      title: "Review & Collaborate",
      description: "Q&A, audit trail, approvals",
      icon: CheckCircleIcon,
    },
  ];

  return (
    <div
      id="how-it-works"
      className="w-full flex flex-col items-center justify-center gap-4 py-20 px-4 scroll-mt-24"
    >
      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={fadeUp}
        className="text-center space-y-4 max-w-3xl mb-12"
      >
        <h2 className="text-5xl font-extrabold">How It Works</h2>
        <p className="text-xl text-[#6B7280]">
          From upload to approval in four simple steps — powered by advanced AI technology
        </p>
      </motion.div>

      <div className="w-full max-w-5xl overflow-x-auto">
        <div
          className="relative mx-auto rounded-3xl"
          style={{
            width: CANVAS_W,
            height: CANVAS_H,
            background: "#0b0d13",
            backgroundImage:
              "radial-gradient(rgba(255,255,255,0.09) 1px, transparent 1px)",
            backgroundSize: "20px 20px",
          }}
        >
          <svg
            width={CANVAS_W}
            height={CANVAS_H}
            viewBox={`0 0 ${CANVAS_W} ${CANVAS_H}`}
            className="absolute inset-0"
          >
            {NODES.slice(0, -1).map((_, i) => {
              const from = handle(i, "bottom");
              const to = handle(i + 1, "top");
              const isActive = hovered === i || hovered === i + 1;
              return (
                <g key={i}>
                  <path
                    d={elbowPath(i)}
                    fill="none"
                    stroke="rgba(255,255,255,0.18)"
                    strokeWidth={2}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                  <motion.path
                    d={elbowPath(i)}
                    fill="none"
                    stroke="#ff9500"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    initial={{ pathLength: 0 }}
                    whileInView={{ pathLength: 1 }}
                    viewport={viewport}
                    animate={{ strokeWidth: isActive ? 3 : 2 }}
                    transition={{
                      pathLength: { duration: EDGE_DUR, delay: edgeDelay(i), ease: "easeOut" },
                      strokeWidth: { duration: 0.2 },
                    }}
                  />
                  <circle
                    cx={from.x}
                    cy={from.y}
                    r={isActive ? 5 : 4}
                    fill="#0b0d13"
                    stroke={isActive ? "#ff9500" : "rgba(255,255,255,0.5)"}
                    strokeWidth={2}
                    style={{ transition: "r 0.2s, stroke 0.2s" }}
                  />
                  <motion.polygon
                    points={`${to.x},${to.y} ${to.x - 5},${to.y - 9} ${to.x + 5},${to.y - 9}`}
                    fill="#ff9500"
                    initial={{ opacity: 0, scale: 0 }}
                    whileInView={{ opacity: 1, scale: 1 }}
                    viewport={viewport}
                    animate={{ scale: isActive ? 1.3 : 1 }}
                    transition={{
                      opacity: { duration: 0.15, delay: edgeDelay(i) + EDGE_DUR },
                      scale: { duration: 0.2 },
                    }}
                    style={{ transformOrigin: `${to.x}px ${to.y - 5}px` }}
                  />
                </g>
              );
            })}
          </svg>

          {steps.map((step, i) => (
            <motion.div
              key={step.title}
              initial={{ opacity: 0, scale: 0.94 }}
              whileInView={{ opacity: 1, scale: 1 }}
              viewport={viewport}
              whileHover={{ scale: 1.03, y: -2 }}
              onHoverStart={() => setHovered(i)}
              onHoverEnd={() => setHovered(null)}
              transition={{ duration: NODE_DUR, delay: nodeDelay(i), ease: "easeOut" }}
              className="absolute flex items-center gap-3 px-4 rounded-2xl border bg-white/[0.04] backdrop-blur-sm cursor-pointer"
              style={{
                left: NODES[i].x,
                top: NODES[i].y,
                width: NODE_W,
                height: NODE_H,
                borderColor: hovered === i ? "#ff9500" : "rgba(255,255,255,0.1)",
                boxShadow:
                  hovered === i
                    ? "0 0 0 4px rgba(255,149,0,0.18), 0 12px 24px -8px rgba(0,0,0,0.5)"
                    : "0 1px 2px rgba(0,0,0,0.3)",
                transition: "border-color 0.2s, box-shadow 0.2s",
              }}
            >
              <motion.div
                initial={{ boxShadow: "0 0 0 0 rgba(255,149,0,0)" }}
                whileInView={{
                  boxShadow: [
                    "0 0 0 0 rgba(255,149,0,0)",
                    "0 0 0 4px rgba(255,149,0,0.18)",
                    "0 0 0 0 rgba(255,149,0,0)",
                  ],
                }}
                viewport={viewport}
                transition={{ duration: 1.1, delay: nodeDelay(i) + NODE_DUR }}
                className="absolute inset-0 rounded-2xl pointer-events-none"
              />
              <motion.div
                animate={{
                  backgroundColor: hovered === i ? "#ff9500" : "rgba(255,255,255,0.1)",
                  color: hovered === i ? "#ffffff" : "#ff9500",
                }}
                transition={{ duration: 0.2 }}
                className="size-11 rounded-full flex items-center justify-center shrink-0"
              >
                <step.icon size={22} weight="duotone" />
              </motion.div>
              <div className="min-w-0">
                <div className="text-white font-bold text-sm">{step.title}</div>
                <div className="text-white/50 text-xs mt-0.5 leading-snug">
                  {step.description}
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default HowItWorks;
