"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BrainCircuit, LogOut, Scale, ShieldCheck } from "lucide-react";
import { clearToken } from "@/lib/api";
import type { User } from "@/lib/types";

export function Navbar({ user }: { user?: User | null }) {
  const pathname = usePathname();
  const router = useRouter();

  const linkCls = (href: string) =>
    `px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${
      pathname.startsWith(href)
        ? "bg-teal-50 text-teal-800"
        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
    }`;

  function handleLogout() {
    clearToken();
    router.push("/auth");
  }

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-6">
          <Link href={user ? "/dashboard" : "/"} className="flex items-center gap-2 font-semibold text-slate-900">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-700 text-white">
              <ShieldCheck className="h-4.5 w-4.5" />
            </span>
            <span className="text-base tracking-tight">TermLens</span>
          </Link>
          {user && (
            <nav className="hidden items-center gap-1 sm:flex">
              <Link href="/dashboard" className={linkCls("/dashboard")}>
                Dashboard
              </Link>
              <Link href="/compare" className={`flex items-center gap-1.5 ${linkCls("/compare")}`}>
                <Scale className="h-3.5 w-3.5" />
                Compare
              </Link>
              <Link href="/ml-lab" className={`flex items-center gap-1.5 ${linkCls("/ml-lab")}`}>
                <BrainCircuit className="h-3.5 w-3.5" />
                ML Lab
              </Link>
            </nav>
          )}
        </div>

        <div className="flex items-center gap-3">
          {user ? (
            <>
              <div className="hidden text-right sm:block">
                <p className="text-xs font-medium text-slate-900">{user.full_name}</p>
                <p className="text-[11px] text-slate-500">{user.email}</p>
              </div>
              <button
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </button>
            </>
          ) : (
            <Link
              href="/auth"
              className="rounded-lg bg-teal-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-teal-800"
            >
              Sign in
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
