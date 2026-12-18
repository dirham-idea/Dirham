import { Link } from "@tanstack/react-router";
import { ListIcon, XIcon } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";

const LINKS = [
  { href: "#features", label: "Features" },
  { href: "#how-it-works", label: "How it works" },
  { href: "#ask-the-law", label: "Ask the law" },
  { href: "#lawyers", label: "For lawyers" },
  { href: "#rules", label: "Rules" },
];

const linkClass =
  "rounded-lg px-3.5 py-2 text-sm font-medium text-[#45474f] transition-colors hover:bg-[#f3f5f9] hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary";

// Over the dark hero the bar is see-through and its text light.
const darkLinkClass =
  "rounded-lg px-3.5 py-2 text-sm font-medium text-[#d6d7dc] transition-colors hover:bg-white/[.08] hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary";

// The orange fill is kept for the hero's call to action, so the nav's
// action is an outline: one orange button per screen.
const actionClass =
  "inline-flex h-10 items-center rounded-[10px] px-4.5 text-sm font-semibold text-foreground shadow-[inset_0_0_0_1px_rgba(11,12,15,.24)] transition-colors hover:bg-black/[.04] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary";

const darkActionClass =
  "inline-flex h-10 items-center rounded-[10px] px-4.5 text-sm font-semibold text-white shadow-[inset_0_0_0_1px_rgba(255,255,255,.3)] transition-colors hover:bg-white/[.08] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary";

// True while the bar sits over the landing hero (#hero), so it can match it.
function useOverHero() {
  const [over, setOver] = useState(true);
  useEffect(() => {
    const hero = document.getElementById("hero");
    if (!hero) return setOver(false);
    // The bar is about 96px tall: it leaves the hero once the hero's bottom
    // passes under it.
    const observer = new IntersectionObserver(([entry]) => setOver(entry.isIntersecting), {
      rootMargin: "-96px 0px 0px 0px",
    });
    observer.observe(hero);
    return () => observer.disconnect();
  }, []);
  return over;
}

function Navbar() {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  // The open menu is a white card, so the bar goes light with it.
  const dark = useOverHero() && !isMenuOpen;
  const link = dark ? darkLinkClass : linkClass;

  return (
    <nav
      className={cn(
        "sticky top-0 z-50 px-2 pt-2 pb-3 transition-colors md:px-16 md:pt-4 md:pb-4",
        dark ? "bg-transparent" : "bg-linear-to-b from-[#eff2f9] from-60% to-[#eff2f9]/0"
      )}
      aria-label="Main navigation"
    >
      <div
        className={cn(
          "flex h-16 items-center rounded-[14px] border pr-2 pl-5 transition-[background-color,border-color,box-shadow] duration-300 md:pl-6",
          dark
            ? "border-white/10 bg-[#121318]/70 backdrop-blur-md"
            : "border-[#e3e6ee] bg-white shadow-[0_1px_2px_rgba(16,18,28,.04)]"
        )}
      >
        <img src="logo.svg" alt="Derham" className="h-7 md:h-[30px]" />
        <span aria-hidden className={cn("mx-5 hidden h-6 w-px lg:block", dark ? "bg-white/10" : "bg-[#e3e6ee]")} />
        <span className={cn("hidden text-[13px] font-medium lg:block", dark ? "text-[#9a9ca4]" : "text-[#6b6e78]")}>
          Contract review for Algerian law
        </span>

        <div className="mx-auto hidden gap-1 md:flex">
          {LINKS.map((l) => (
            <a key={l.href} href={l.href} className={link}>
              {l.label}
            </a>
          ))}
        </div>

        <div className="hidden items-center gap-2 md:flex">
          <Link to="/login" className={link}>
            Sign in
          </Link>
          <Link to="/dashboard" className={dark ? darkActionClass : actionClass}>
            Get started
          </Link>
        </div>

        <button
          className={cn("ml-auto rounded-lg p-2 md:hidden", dark && "text-white")}
          onClick={() => setIsMenuOpen(!isMenuOpen)}
          aria-label={isMenuOpen ? "Close menu" : "Open menu"}
          aria-expanded={isMenuOpen}
        >
          {isMenuOpen ? <XIcon size={22} /> : <ListIcon size={22} />}
        </button>
      </div>

      {isMenuOpen && (
        <div className="mt-2 flex flex-col gap-1 rounded-[14px] border border-[#e3e6ee] bg-white p-3 md:hidden">
          {LINKS.map((l) => (
            <a key={l.href} href={l.href} className={linkClass} onClick={() => setIsMenuOpen(false)}>
              {l.label}
            </a>
          ))}
          <Link to="/login" className={linkClass}>
            Sign in
          </Link>
          <Link to="/dashboard" className={cn(actionClass, "mt-2 justify-center")}>
            Get started
          </Link>
        </div>
      )}
    </nav>
  );
}

export default Navbar;
