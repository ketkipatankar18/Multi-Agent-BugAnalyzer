"use client"
import { useEffect, useState } from "react"
import { useRouter, usePathname } from "next/navigation"
import Link from "next/link"
// import { apiFetch } from "@/lib/api"
import { apiFetch, clearToken } from "@/lib/api"

interface User { username: string; role: "admin" | "viewer" }

// One tab in the header. The current page's tab is highlighted.
function NavTab({ href, label, active }: { href: string; label: string; active: boolean }) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={`whitespace-nowrap rounded-md px-2.5 py-1 text-sm font-medium transition-colors ${
        active ? "bg-gray-800 text-white" : "text-gray-400 hover:text-white hover:bg-gray-800/60"
      }`}
    >
      {label}
    </Link>
  )
}

// Logo + name; links home. The logo file is frontend/public/logo.png
// On a phone the logged-in header is crowded, so there (compact) only the logo shows.
function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className="flex shrink-0 items-center gap-2 text-lg font-bold text-white tracking-tight" aria-label="BugAnalyzer home">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/logo.png" alt="" width={28} height={28} className="h-7 w-7" />
      <span className={compact ? "hidden sm:inline" : "max-[359px]:hidden"}>BugAnalyzer</span>
    </Link>
  )
}

export default function NavBar() {
  const [user, setUser]   = useState<User | null>(null)
  const [ready, setReady] = useState(false)
  const router   = useRouter()
  const pathname = usePathname()

  useEffect(() => {
    let cancelled = false
    apiFetch("/auth/me")
      .then(r => r.ok ? r.json() : null)
      .then(data => { if (!cancelled) { setUser(data); setReady(true) } })
      .catch(() => { if (!cancelled) setReady(true) })
    return () => { cancelled = true }
  }, [pathname])

  const logout = async () => {
    await apiFetch("/auth/logout", { method: "POST" })
    clearToken()
    setUser(null)
    router.replace("/")
  }

  // Don't render on login page or until we know auth state
  if (!ready || pathname === "/login") return null

  // The Review queue link exists only for a confirmed admin: nothing is shown
  // while the check is running, for guests, or for non-admin users.
  const isAdmin = user?.role === "admin"

  const tabs = (
    <nav className="flex items-center gap-1" aria-label="Main">
      <NavTab href="/" label="Search" active={pathname === "/"} />
      {isAdmin && <NavTab href="/review" label="Review queue" active={pathname.startsWith("/review")} />}
    </nav>
  )

  // Not logged in — title, Search, and a subtle admin login link
  if (!user) return (
    <header className="sticky top-0 z-50 border-b border-gray-800 bg-gray-900 backdrop-blur">
      <div className="mx-auto flex h-12 max-w-5xl items-center gap-2 px-4 sm:gap-4">
        <Brand />
        {tabs}
        <div className="flex-1" />
        <Link href="/login" className="whitespace-nowrap text-sm font-medium text-gray-400 hover:text-white transition-colors">
          Admin Login
        </Link>
      </div>
    </header>
  )

  // Logged in
  return (
    <header className="sticky top-0 z-50 border-b border-gray-800 bg-gray-900 backdrop-blur">
      <div className="mx-auto flex h-12 max-w-5xl items-center gap-2 px-4 sm:gap-4">
        <Brand compact />
        {tabs}
        <div className="flex-1" />
        {/* name and role only where there is room; "Log out" must always stay on screen */}
        <div className="hidden items-center gap-2 sm:flex">
          <span className="text-sm text-gray-400">{user.username}</span>
          <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
            user.role === "admin" ? "bg-orange-500/20 text-orange-400" : "bg-gray-700 text-gray-400"
          }`}>{user.role}</span>
        </div>
        <button onClick={logout} className="shrink-0 whitespace-nowrap text-sm text-gray-500 hover:text-red-400 transition-colors">
          Log out
        </button>
      </div>
    </header>
  )
}