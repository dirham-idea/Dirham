import Hero from "@/components/landing/Hero";
import Navbar from "@/components/landing/Navbar";
import ProblemReview from "@/components/landing/ProblemReview";
import SectionSeam from "@/components/landing/SectionSeam";
import HowItWorks from "@/components/landing/HowItWorks";
import UseCases from "@/components/landing/UseCases";
import Rules from "@/components/landing/Rules";
import AskTheLaw from "@/components/landing/AskTheLaw";
import ForLawyers from "@/components/landing/ForLawyers";
import Footer from "@/components/landing/Footer";
import AboutSection from "@/components/ui/about-section";
import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/")({
  component: App,
});

function App() {
  return (
    <div className="min-h-screen flex flex-col">
      <Navbar />
      <Hero />
      <SectionSeam />
      <ProblemReview />
      <HowItWorks />
      <UseCases />
      <SectionSeam />
      <AskTheLaw />
      <ForLawyers />
      <SectionSeam />
      <Rules />
      <AboutSection />
      <Footer />
    </div>
  );
}
