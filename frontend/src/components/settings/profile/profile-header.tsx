import { Button } from "@/components/ui/button";
import { User2, Mail, Calendar } from "lucide-react";
import { useSuspenseQuery } from "@tanstack/react-query";
import { format, parseISO } from "date-fns";
import { currentUserQueryOptions } from "@/routes/(app)/route";

export function ProfileHeader() {
  const { data: user } = useSuspenseQuery(currentUserQueryOptions);

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <div className="flex items-start gap-6">
        <div className="size-24 rounded-full bg-primary/10 flex items-center justify-center">
          <User2 className="size-12 text-primary" />
        </div>
        <div className="flex-1">
          <h2 className="text-2xl font-semibold">{user.full_name}</h2>
          <div className="flex gap-4 mt-4 text-sm">
            <div className="flex items-center gap-2">
              <Mail className="size-4 text-muted-foreground" />
              <span className="text-muted-foreground">{user.email}</span>
            </div>
            <div className="flex items-center gap-2">
              <Calendar className="size-4 text-muted-foreground" />
              <span className="text-muted-foreground">
                Joined {format(parseISO(user.created_at), "MMMM yyyy")}
              </span>
            </div>
          </div>
        </div>
        <Button variant="outline">Edit Profile</Button>
      </div>
    </div>
  );
}
