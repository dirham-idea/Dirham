import { useEffect, useRef, useState } from "react";
import { Lottie, type LottieHandle } from "lottie-react";

import splashAnimation from "@/assets/derham-splash-lottie.json";

const LOOP_SEGMENT: readonly [number, number] = [28, 88];

interface SplashScreenProps {
  /** Flip to true once the app has finished loading; triggers the exit transition. */
  ready?: boolean;
  /** Called after the exit transition finishes, so the caller can unmount this component. */
  onExitComplete?: () => void;
}

export function SplashScreen({ ready = false, onExitComplete }: SplashScreenProps) {
  const lottieRef = useRef<LottieHandle>(null);
  const hasEnteredLoopRef = useRef(false);
  const [isExiting, setIsExiting] = useState(false);

  useEffect(() => {
    if (ready) setIsExiting(true);
  }, [ready]);

  return (
    <div
      className="fixed inset-0 z-[100] flex flex-col items-center justify-center gap-4 bg-background transition-opacity duration-500 ease-out"
      style={{ opacity: isExiting ? 0 : 1 }}
      onTransitionEnd={(event) => {
        if (event.propertyName === "opacity" && isExiting) {
          onExitComplete?.();
        }
      }}
      aria-hidden={isExiting}
      role="status"
      aria-live="polite"
    >
      <div
        className="w-28 h-28 transition-transform duration-500 ease-out"
        style={{ transform: isExiting ? "scale(0.85)" : "scale(1)" }}
      >
        <Lottie
          lottieRef={lottieRef}
          src={splashAnimation}
          loop={false}
          autoplay
          subscriptions={{
            complete: () => {
              if (hasEnteredLoopRef.current) return;
              hasEnteredLoopRef.current = true;
              lottieRef.current?.setLoop(true);
              lottieRef.current?.playSegments(LOOP_SEGMENT);
            },
          }}
        />
      </div>
      <p className="text-sm font-medium tracking-wide text-muted-foreground">
        Derham
      </p>
    </div>
  );
}
