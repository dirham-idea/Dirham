import { Fragment } from "react";
import { Link, useLocation, useNavigate } from "@tanstack/react-router";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ClipboardListIcon,
  LayoutDashboardIcon,
  LogOutIcon,
  MessageCircleQuestionIcon,
  PlusIcon,
  ScaleIcon,
  SettingsIcon,
  User2,
} from "lucide-react";
import logo from "@/assets/logo-square.svg";
import { NavItem } from "@/components/layout/nav-item";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { logout } from "@/actions/auth";

const topNavItems = [
  {
    icon: LayoutDashboardIcon,
    label: "Dashboard",
    to: "/dashboard",
  },
  {
    icon: ClipboardListIcon,
    label: "Contracts",
    to: "/contracts",
  },
  {
    icon: ScaleIcon,
    label: "Policies",
    to: "/policies",
  },
  {
    icon: MessageCircleQuestionIcon,
    label: "Ai Chat",
    to: "/ai-chat",
  },
  {
    icon: SettingsIcon,
    label: "Settings",
    to: "/settings",
  },
];

const bottomNavItems = [
  {
    icon: User2,
    label: "Profile",
    to: "/profile",
  },
];

export function Navigation() {
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const logoutMutation = useMutation({
    mutationFn: logout,
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: ["auth", "me"] });
      navigate({ to: "/login" });
    },
  });

  return (
    <aside className="flex flex-col gap-4 justify-between h-full">
      <nav className="rounded-full bg-card p-4 shadow-island border">
        <ul className="flex flex-col gap-6 text-sm pb-6">
          <li>
            <Link to="/">
              <img
                src={logo}
                alt="Logo"
                className="size-6 scale-135 contrast-125 dark:brightness-90 dark:saturate-150"
              />
            </Link>
          </li>
          {topNavItems.map((item) => (
            <NavItem
              key={item.to}
              icon={item.icon}
              label={item.label}
              to={item.to}
              active={location.pathname === item.to}
            />
          ))}
          <li>
            <Link to="/contracts/create">
              <button className="rounded-full bg-primary text-primary-foreground hover:bg-primary/90 p-1 scale-115 cursor-pointer">
                <PlusIcon className="size-4" strokeWidth={2.5} />
              </button>
            </Link>
          </li>
        </ul>
      </nav>
      <nav className="rounded-full bg-card p-4 shadow-island border">
        <ul className="flex flex-col gap-4 text-sm">
          <li className="flex justify-center">
            <ThemeToggle />
          </li>
          <hr />
          {bottomNavItems.map((item) => (
            <Fragment key={item.to}>
              <NavItem
                icon={item.icon}
                label={item.label}
                to={item.to}
                active={location.pathname === item.to}
              />
              <hr />
            </Fragment>
          ))}
          <li className="flex justify-center">
            <button
              type="button"
              title="Logout"
              onClick={() => logoutMutation.mutate()}
              disabled={logoutMutation.isPending}
              className="text-muted-foreground hover:text-foreground transition-colors duration-300 disabled:opacity-50"
            >
              <LogOutIcon className="size-6" />
              <span className="sr-only">Logout</span>
            </button>
          </li>
        </ul>
      </nav>
    </aside>
  );
}
