import { Fragment } from "react";
import { Link, useLocation, useNavigate } from "@tanstack/react-router";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChatCircleDotsIcon, ClipboardTextIcon, GearIcon, PlusIcon, ScalesIcon, SignOutIcon, SquaresFourIcon, UserIcon } from "@phosphor-icons/react";
import logo from "@/assets/logo-square.svg";
import { NavItem } from "@/components/layout/nav-item";
import { logout } from "@/actions/auth";
import { useConfirm } from "@/components/ui/confirm";

const topNavItems = [
  {
    icon: SquaresFourIcon,
    label: "Dashboard",
    to: "/dashboard",
  },
  {
    icon: ClipboardTextIcon,
    label: "Contracts",
    to: "/contracts",
  },
  {
    icon: ScalesIcon,
    label: "Policies",
    to: "/policies",
  },
  {
    icon: ChatCircleDotsIcon,
    label: "Ai Chat",
    to: "/ai-chat",
  },
  {
    icon: GearIcon,
    label: "Settings",
    to: "/settings",
  },
];

const bottomNavItems = [
  {
    icon: UserIcon,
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

  // the sign-out icon sits right under Profile, so ask before leaving
  const { confirm, confirmDialog } = useConfirm({
    title: "Sign out of Derham?",
    description: "You will need your email and password to sign back in. Jobs already running keep going.",
    confirmLabel: "Sign out",
    cancelLabel: "Stay signed in",
  });

  const askLogout = async () => {
    if (await confirm()) logoutMutation.mutate();
  };

  return (
    <aside className="flex flex-col gap-4 justify-between h-full">
      {confirmDialog}
      <nav className="rounded-full bg-card p-4 shadow-island border">
        <ul className="flex flex-col gap-6 text-sm pb-6">
          <li>
            <Link to="/">
              <img
                src={logo}
                alt="Logo"
                className="size-6 scale-135 contrast-125"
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
                <PlusIcon className="size-4" weight="bold" />
              </button>
            </Link>
          </li>
        </ul>
      </nav>
      <nav className="rounded-full bg-card p-4 shadow-island border">
        <ul className="flex flex-col gap-4 text-sm">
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
              title="Sign out"
              onClick={askLogout}
              disabled={logoutMutation.isPending}
              className="text-muted-foreground hover:text-foreground transition-colors duration-300 disabled:opacity-50"
            >
              <SignOutIcon className="size-6" />
              <span className="sr-only">Sign out</span>
            </button>
          </li>
        </ul>
      </nav>
    </aside>
  );
}
