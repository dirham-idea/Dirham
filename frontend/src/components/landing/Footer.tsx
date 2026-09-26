import { Link } from "@tanstack/react-router";
import { motion } from "motion/react";
import { fadeUp, viewport } from "./motion-variants";

function Footer() {
  return (
    <motion.footer
      initial="hidden"
      whileInView="visible"
      viewport={viewport}
      variants={fadeUp}
      className="w-full bg-gray-900 text-gray-300 py-10 px-4"
    >
      <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-6">
        <img
          src="logo.svg"
          alt="Contract Intelligence Platform"
          className="h-8 brightness-0 invert"
        />

        <nav className="flex flex-wrap justify-center gap-6 text-sm">
          <Link to="/dashboard" className="hover:text-primary transition-colors">
            Dashboard
          </Link>
          <Link to="/contracts" className="hover:text-primary transition-colors">
            Contracts
          </Link>
          <Link to="/policies" className="hover:text-primary transition-colors">
            Policies
          </Link>
          <Link to="/ai-chat" className="hover:text-primary transition-colors">
            AI Chat
          </Link>
        </nav>

        <p className="text-sm text-gray-400">
          © 2026 Contract Intelligence Platform
        </p>
      </div>
    </motion.footer>
  );
}

export default Footer;
