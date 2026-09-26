import { Link } from "@tanstack/react-router";
import { motion } from "motion/react";
import { Button } from "../ui/button";
import { fadeUp, stagger } from "./motion-variants";

function Hero() {
  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={stagger}
      className="space-y-10 flex justify-center pt-24 pb-10 px-4"
    >
      <div className="max-w-3xl space-y-8 flex flex-col items-center">
        <motion.div variants={fadeUp} className="space-y-4">
          <h1 className="text-6xl font-extrabold mb-4 text-center leading-tight">
            Stop reading contracts.{" "}
            <span className="text-primary">Start understanding them.</span>
          </h1>
          <p className="text-center text-xl text-[#6B7280]">
            AI extracts key terms, flags risky clauses, and answers your
            questions in English or Arabic — turning hours of manual review
            into seconds.
          </p>
        </motion.div>
        <motion.div variants={fadeUp} className="flex gap-4">
          <Button asChild size={"lg"} className="text-black font-bold">
            <Link to="/dashboard">Get Started Free</Link>
          </Button>
          <Button variant="outline" asChild size={"lg"} className="font-bold">
            <a href="#how-it-works">See How It Works</a>
          </Button>
        </motion.div>
        <motion.p variants={fadeUp} className="text-sm text-[#6B7280] text-center">
          Built for finance, legal, procurement &amp; government teams
        </motion.p>
      </div>
    </motion.div>
  );
}

export default Hero;
