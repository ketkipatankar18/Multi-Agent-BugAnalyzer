"use client"
import { useState, useEffect } from "react"
import { useRouter } from "next/navigation"

const EXAMPLES = [
  {
    title      : "NullPointerException in HTTP handler",
    description: "Servlet crashes when POST request body is empty on Linux JDK 1.8. Works fine on Windows. Crashes at line 243 when request.getInputStream() returns null.",
    stack      : "java.lang.NullPointerException\n  at org.apache.HttpServlet.doPost(HttpServlet.java:243)",
    priority   : "Major",
  },
  {
    title      : "Memory leak in database connection pool",
    description: "Memory usage grows continuously over 24 hours until OutOfMemoryError. Heap dump shows large number of unclosed database connections accumulating.",
    stack      : "java.lang.OutOfMemoryError: Java heap space\n  at java.util.Arrays.copyOf(Arrays.java:3210)",
    priority   : "Critical",
  },
  {
    title      : "ClassNotFoundException after log4j upgrade",
    description: "Application fails to start after upgrading from log4j 1.x to 2.x. ClassNotFoundException on startup. Worked fine before upgrade.",
    stack      : "java.lang.ClassNotFoundException: org.apache.log4j.Logger\n  at java.net.URLClassLoader.findClass(URLClassLoader.java:382)",
    priority   : "Blocker",
  },
]

interface RecentSearch {
  title    : string
  priority : string
  timestamp: number
}

export default function Home() {
  const [title, setTitle]               = useState("")
  const [issue, setIssue]               = useState("")
  const [stackTrace, setStackTrace]     = useState("")
  const [priority, setPriority]         = useState("Major")
  const [error, setError]               = useState("")
  const router = useRouter()
  const [aboutOpen, setAboutOpen] = useState(false)
  const [restored, setRestored] = useState(false)   // true once the saved draft has been read

  // Restore the last search, so coming back here never wipes what was typed.
  // Read in an effect (not in useState) because sessionStorage doesn't exist during server render.
  useEffect(() => {
    try {
      const raw = sessionStorage.getItem("form_draft")
      if (raw) {
        const d = JSON.parse(raw)
        if (typeof d.title  === "string") setTitle(d.title)
        if (typeof d.issue  === "string") setIssue(d.issue)
        if (typeof d.stack  === "string") setStackTrace(d.stack)
        if (typeof d.priority === "string" && ["Blocker", "Critical", "Major", "Minor", "Trivial"].includes(d.priority)) {
          setPriority(d.priority)
        }
      }
    } catch {}
    setRestored(true)
  }, [])

  // Keep the draft up to date while typing, so it also survives a trip to another page.
  useEffect(() => {
    if (!restored) return   // don't overwrite the saved draft with the empty first render
    try {
      if (!title && !issue && !stackTrace && priority === "Major") {
        sessionStorage.removeItem("form_draft")
      } else {
        sessionStorage.setItem("form_draft", JSON.stringify({ title, issue, stack: stackTrace, priority }))
      }
    } catch {}
  }, [restored, title, issue, stackTrace, priority])

  const hasContent = !!(title.trim() || issue.trim() || stackTrace.trim() || priority !== "Major")

  // Empties the form only. It leaves the finished analysis's own data alone,
  // so going back to those results still shows the right title and priority.
  const clearForm = () => {
    setTitle("")
    setIssue("")
    setStackTrace("")
    setPriority("Major")
    setError("")
    try { sessionStorage.removeItem("form_draft") } catch {}
  }

  const fillExample = (ex: typeof EXAMPLES[0]) => {
    setTitle(ex.title)
    setIssue(ex.description)
    setStackTrace(ex.stack)
    setPriority(ex.priority)
    setError("")
  }

  const handleSubmit = () => {
    if (!title.trim() && !issue.trim()) {
      setError("Please add a bug title or description before searching.")
      return
    }
    setError("")

    // sessionStorage.setItem("issue_description", combined)
    sessionStorage.setItem("issue_description", issue.trim() || title.trim())
    sessionStorage.setItem("bug_title", title)
    sessionStorage.setItem("priority", priority)
    sessionStorage.setItem("stack_trace", stackTrace)
    sessionStorage.removeItem("job_id")   // new search → new job (results page reuses job_id only on refresh)
    // router.push("/results")
    router.replace("/results")
  }

  const PRIORITY_COLORS: Record<string, string> = {
    Blocker : "text-red-400",
    Critical: "text-orange-400",
    Major   : "text-yellow-400",
    Minor   : "text-blue-400",
    Trivial : "text-gray-400",
  }

  return (
    <main className="min-h-screen bg-gray-950 text-white flex flex-col">

      {/* Top nav
      <nav className="border-b border-gray-800 px-8 py-4 flex items-center gap-3">
        <span className="text-lg">🐛</span>
        <span className="font-semibold tracking-tight">BugAnalyzer</span>
        <div className="ml-auto flex items-center gap-4">
          <a href="/review" className="text-xs text-gray-500 hover:text-gray-300 transition-colors">
            Review Queue
          </a>
          <span className="text-xs text-gray-600 font-mono">100k+ tickets indexed</span>
        </div>
      </nav> */}

      <div className="flex-1 flex items-start justify-center pt-12 px-6 pb-16">
        <div className="w-full max-w-2xl">

          {/* Hero + description */}
          {/* <div className="mb-8">
            <p className="text-gray-400 leading-relaxed">
              Stuck on a bug? Describe it and BugAnalyzer finds how similar bugs were fixed in real open-source projects. Get a root cause, a fix recommendation, and a priority assessment in under 60 seconds.
            </p>
            <p className="text-gray-400 leading-relaxed mt-3">
              Built for teams too. Swap in your company&apos;s resolved bug history as the knowledge base and every engineer gets instant access to fixes your team has already figured out. No more rediscovering fixes your team already found.
            </p>
            <div className="grid grid-cols-2 gap-x-8 gap-y-2 text-xs text-gray-500 mt-6">
              <span>✦ Root cause analysis with code-level fix suggestions</span>
              <span>✦ Similar resolved tickets from real open-source projects</span>
              <span>✦ Priority assessment backed by historical data</span>
              <span>✦ Security bugs automatically flagged for human review</span>
              <span>✦ Follow-up Q&A on any part of the analysis</span>
            </div>
          </div> */}
          <div className="mb-6">
            <button
              onClick={() => setAboutOpen(!aboutOpen)}
              className="flex items-center gap-2 group mb-2"
            >
              <span className="text-xs font-medium text-gray-500 uppercase tracking-wider group-hover:text-gray-400 transition-colors">
                About BugAnalyzer
              </span>
              <span className="text-gray-600 text-xs group-hover:text-gray-400 transition-colors">
                {aboutOpen ? "▲" : "▼"}
              </span>
            </button>
            {aboutOpen && (
              <div className="bg-gray-900/60 border border-gray-800 rounded-xl p-5 space-y-3 mb-4">
                <p className="text-gray-400 text-sm leading-relaxed">
                  Stuck on a bug? Describe it and BugAnalyzer finds how similar bugs were fixed in real open-source projects. Get a root cause, a fix recommendation, and a priority assessment in under 60 seconds.
                </p>
                <p className="text-gray-400 text-sm leading-relaxed mt-3">
                  Built for teams too. Swap in your company&apos;s resolved bug history as the knowledge base and every engineer gets instant access to fixes your team has already figured out. No more rediscovering fixes your team already found.
                </p>
                <p className="text-gray-400 text-sm leading-relaxed mt-3">
                  Security-related and low-confidence results are flagged for human review. The review queue is private to the project owner, so you won&apos;t see it. A flagged result shows &quot;Awaiting human review&quot; until the owner decides.
                </p>
                <div className="grid grid-cols-2 gap-x-6 gap-y-1.5 text-xs text-gray-500 pt-1 border-t border-gray-800/60">
                  <span className="pt-2">✦ Root cause analysis with fix suggestions</span>
                  <span className="pt-2">✦ Similar resolved tickets from open-source</span>
                  <span>✦ Priority assessment backed by historical data</span>
                  <span>✦ Security bugs flagged for human review</span>
                </div>
              </div>
            )}
          </div>

          {/* Example queries */}
          <div className="mb-6">
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-3">
              Try an example
            </p>
            <div className="flex flex-col gap-2">
              {EXAMPLES.map((ex, i) => (
                <button
                  key={i}
                  onClick={() => fillExample(ex)}
                  className="flex items-center justify-between text-left px-4 py-3 bg-gray-900 border border-gray-800 rounded-lg hover:border-gray-600 hover:bg-gray-800/50 transition-all group"
                >
                  <span className="text-sm text-gray-300 group-hover:text-white transition-colors">
                    {ex.title}
                  </span>
                  <span className={`text-xs font-medium ml-3 shrink-0 ${PRIORITY_COLORS[ex.priority]}`}>
                    {ex.priority}
                  </span>
                </button>
              ))}
            </div>
          </div>

          {/* Form card */}
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 space-y-5">

            <div>
              <label className="block text-sm font-medium text-gray-300 mb-1.5">
                Bug Title
                <span className="text-gray-500 font-normal ml-1"></span>
              </label>
              <input
                type="text"
                className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2.5 text-white placeholder-gray-600 focus:outline-none focus:border-blue-500 text-sm transition-colors"
                placeholder="e.g. NullPointerException in HTTP handler"
                value={title}
                onChange={e => setTitle(e.target.value)}
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-300 mb-1.5">
                Description
                <span className="text-gray-500 font-normal ml-1"></span>
              </label>
              <textarea
                className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2.5 text-white placeholder-gray-600 focus:outline-none focus:border-blue-500 text-sm resize-none transition-colors"
                rows={4}
                placeholder="e.g. Occurs when POST request body is empty on Linux with JDK 1.8. Works fine on Windows."
                value={issue}
                onChange={e => setIssue(e.target.value)}
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-300 mb-1.5">
                Error message / Stack trace
                <span className="text-gray-500 font-normal ml-1"> (optional)</span>
              </label>
              <textarea
                className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2.5 text-white placeholder-gray-600 focus:outline-none focus:border-blue-500 text-sm resize-none font-mono transition-colors"
                rows={3}
                placeholder={"java.lang.NullPointerException\n  at org.apache.HttpServlet.doPost(HttpServlet.java:243)"}
                value={stackTrace}
                onChange={e => setStackTrace(e.target.value)}
              />
            </div>

            <div className="flex flex-col gap-3 pt-1 sm:flex-row">
              <div className="w-full sm:w-44">
                <label className="block text-sm font-medium text-gray-300 mb-1.5">Priority</label>
                {/* appearance-none hides the browser's own arrow, which sits hard against the edge; ours is inset */}
                <div className="relative">
                  <select
                    className="w-full h-[42px] appearance-none bg-gray-950 border border-gray-700 rounded-lg pl-3 pr-9 text-white focus:outline-none focus:border-blue-500 text-sm transition-colors cursor-pointer"
                    value={priority}
                    onChange={e => setPriority(e.target.value)}
                  >
                    {["Blocker", "Critical", "Major", "Minor", "Trivial"].map(p => (
                      <option key={p} value={p}>{p}</option>
                    ))}
                  </select>
                  <svg
                    className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400"
                    viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8"
                    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
                  >
                    <path d="M4 6l4 4 4-4" />
                  </svg>
                </div>
              </div>

              <div className="flex-1 flex flex-col justify-end">
                {error && <p className="text-red-400 text-xs mb-1.5">{error}</p>}
                <div className="flex gap-2">
                  {hasContent && (
                    <button
                      type="button"
                      onClick={clearForm}
                      className="shrink-0 h-[42px] px-4 rounded-lg text-sm text-gray-300 hover:text-white border border-gray-600 hover:border-gray-400 transition-colors"
                    >
                      Clear
                    </button>
                  )}
                  <button
                    onClick={handleSubmit}
                    className="flex-1 h-[42px] flex items-center justify-center gap-2 whitespace-nowrap bg-blue-600 hover:bg-blue-500 text-white font-medium rounded-lg text-sm transition-colors"
                  >
                    <span>Run Analysis</span>
                    {/* An icon, not the "→" text character, which sits below the text baseline in some fonts */}
                    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor"
                         strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M3 8h10M9 4l4 4-4 4" />
                    </svg>
                  </button>
                </div>
              </div>
            </div>

          </div>

        </div>
      </div>
    </main>
  )
}