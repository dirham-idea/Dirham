import { useState, type ComponentProps, type ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { EyeIcon, EyeSlashIcon, type Icon as PhosphorIcon } from "@phosphor-icons/react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

interface AuthFieldProps extends Omit<ComponentProps<typeof Input>, "id"> {
  id: string;
  label: string;
  icon: PhosphorIcon;
}

export function AuthField({ id, label, icon: Icon, type, className, ...props }: AuthFieldProps) {
  const [revealed, setRevealed] = useState(false);
  const isPassword = type === "password";

  return (
    <div className="space-y-1.5">
      <Label htmlFor={id} className="text-sm font-medium text-foreground/80">
        {label}
      </Label>
      <div className="relative">
        <Icon className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 size-4 text-muted-foreground" />
        <Input
          id={id}
          type={isPassword && revealed ? "text" : type}
          className={cn("h-11 rounded-xl pl-10", isPassword && "pr-10", className)}
          {...props}
        />
        {isPassword && (
          <button
            type="button"
            tabIndex={-1}
            onClick={() => setRevealed((r) => !r)}
            className="absolute right-3.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground transition-colors"
          >
            {revealed ? <EyeSlashIcon className="size-4" /> : <EyeIcon className="size-4" />}
            <span className="sr-only">{revealed ? "Hide password" : "Show password"}</span>
          </button>
        )}
      </div>
    </div>
  );
}

interface AuthLayoutProps {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
}

export function AuthLayout({ title, subtitle, children, footer }: AuthLayoutProps) {
  return (
    <div className="min-h-dvh grid md:grid-cols-2">
      <div className="relative hidden md:flex flex-col justify-between overflow-hidden bg-primary p-12 text-primary-foreground">
        <div
          aria-hidden
          className="absolute -top-24 -right-24 size-96 rounded-full bg-white/10"
        />
        <div
          aria-hidden
          className="absolute bottom-0 left-0 size-72 rounded-full bg-black/10 -translate-x-1/3 translate-y-1/3"
        />

        <Link to="/" className="relative z-10 flex items-center gap-3">
          <div className="size-11 rounded-xl bg-white flex items-center justify-center shadow-lg">
            <img src="/logo-square.svg" alt="" className="size-7" />
          </div>
          <span className="font-title font-bold text-lg">
            Contract Intelligence
          </span>
        </Link>

        <div className="relative z-10 max-w-md space-y-4">
          <h2 className="font-title text-4xl font-bold leading-tight text-balance">
            Every clause read, every risk flagged, before you sign.
          </h2>
          <p className="text-primary-foreground/80 text-lg">
            Upload a contract and get extracted obligations, flagged risk
            clauses, and a searchable Q&A in under a minute.
          </p>
        </div>

        <p className="relative z-10 text-sm text-primary-foreground/60">
          © {new Date().getFullYear()} Contract Intelligence Platform
        </p>
      </div>

      <div className="relative flex flex-col justify-center px-6 py-8 sm:px-12 lg:px-16 md:overflow-hidden">
        <div
          aria-hidden
          className="hidden md:block absolute -top-32 -left-32 size-96 rounded-full bg-primary/5 blur-2xl"
        />
        <div
          aria-hidden
          className="hidden md:block absolute bottom-0 right-0 size-80 rounded-full bg-secondary/10 blur-2xl"
        />

        <div className="relative mx-auto w-full max-w-sm">
          <Link to="/" className="flex md:hidden items-center gap-2 mb-8">
            <img src="/logo.svg" alt="Contract Intelligence Platform" className="h-8" />
          </Link>

          <div className="space-y-1 mb-6">
            <h1 className="font-title text-2xl font-bold tracking-tight">{title}</h1>
            <p className="text-muted-foreground text-sm">{subtitle}</p>
          </div>

          {children}

          <div className="mt-6 text-sm text-center text-muted-foreground">{footer}</div>
        </div>
      </div>
    </div>
  );
}
