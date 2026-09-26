import { useEffect, useState } from "react";
import { Users } from "lucide-react";
import { presenceActions, type PresenceViewer } from "@/actions/presence";

// How often this tab tells the server "I'm still here" — comfortably
// inside the backend's PRESENCE_TTL_SECONDS (20s) so a normal heartbeat
// cadence never makes this tab itself look like it disappeared.
const HEARTBEAT_INTERVAL_MS = 8000;

interface PresenceBannerProps {
  contractId: string;
}

export function PresenceBanner({ contractId }: PresenceBannerProps) {
  const [viewers, setViewers] = useState<PresenceViewer[]>([]);

  useEffect(() => {
    presenceActions.heartbeat(contractId);
    const heartbeatInterval = setInterval(() => {
      presenceActions.heartbeat(contractId);
    }, HEARTBEAT_INTERVAL_MS);

    const source = new EventSource(presenceActions.streamUrl(contractId), {
      withCredentials: true,
    });
    source.onmessage = (event) => {
      const data = JSON.parse(event.data);
      setViewers(data.viewers || []);
    };

    return () => {
      clearInterval(heartbeatInterval);
      source.close();
    };
  }, [contractId]);

  if (viewers.length === 0) return null;

  const names = viewers.map((v) => v.full_name).join(", ");

  return (
    <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-amber-500/10 text-amber-700 dark:text-amber-400 text-sm">
      <Users className="size-4 shrink-0" />
      <span>
        {names} {viewers.length === 1 ? "is" : "are"} also editing this contract right now.
      </span>
    </div>
  );
}
