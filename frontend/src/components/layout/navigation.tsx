import { Fragment } from "react";
import { Link, useLocation, useNavigate } from "@tanstack/react-router";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BookOpenTextIcon, BriefcaseIcon, ChatCircleDotsIcon, ClipboardTextIcon, FolderSimpleIcon, GearIcon, PlusIcon, ScalesIcon, SignOutIcon, SquaresFourIcon, UserIcon } from "@phosphor-icons/react";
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
    icon: FolderSimpleIcon,
    label: "Dossiers",
    to: "/projects",
  },
  {
    icon: ScalesIcon,
    label: "Policies",
    to: "/policies",
  },
  {
    icon: ChatCircleDotsIcon,
    label: "Contract chat",
    to: "/ai-chat",
  },
  {
    icon: BookOpenTextIcon,
    label: "Ask the law",
    to: "/law-assistant",
  },
  {
    icon: BriefcaseIcon,
    label: "Lawyers",
    to: "/lawyers",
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
    // Phones: one bar pinned to the bottom of the screen. From md up: the
    // two vertical islands on the left.
    <aside className="fixed inset-x-3 bottom-3 z-40 flex items-center justify-between gap-2 rounded-full border bg-card px-5 py-3 shadow-island md:static md:h-full md:flex-col md:items-stretch md:gap-4 md:rounded-none md:border-0 md:bg-transparent md:p-0 md:shadow-none">
      {confirmDialog}
      <nav aria-label="Main" className="md:rounded-full md:bg-card md:p-4 md:shadow-island md:border">
        <ul className="flex items-center gap-5 text-sm md:flex-col md:gap-6 md:pb-6">
          <li className="hidden md:block">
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
              active={location.pathname === item.to || location.pathname.startsWith(`${item.to}/`)}
            />
          ))}
          <li>
            <Link
              to="/contracts/create"
              title="New contract"
              className="grid place-items-center rounded-full bg-primary text-primary-foreground hover:bg-primary/90 p-1 scale-115"
            >
              <PlusIcon className="size-4" weight="bold" />
              <span className="sr-only">New contract</span>
            </Link>
          </li>
        </ul>
      </nav>
      <nav aria-label="Account" className="md:rounded-full md:bg-card md:p-4 md:shadow-island md:border">
        <ul className="flex items-center gap-5 text-sm md:flex-col md:gap-4">
          {bottomNavItems.map((item) => (
            <Fragment key={item.to}>
              <NavItem
                icon={item.icon}
                label={item.label}
                to={item.to}
                active={location.pathname === item.to}
              />
              <hr className="hidden md:block w-full" />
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
