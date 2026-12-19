// "use client"
// import { API_URL } from "@/lib/api"
// import { useEffect, useState } from "react"
// import { useRouter } from "next/navigation"
// import ReactMarkdown from "react-markdown"
// import remarkGfm from "remark-gfm"

// interface ReviewItem {
//   id             : string
//   bug_title      : string
//   issue_description: string
//   user_priority  : string
//   draft_response : string
//   escalation_reasons: string[]
//   severity       : string
//   confidence     : number
//   timestamp      : string
//   status         : "pending" | "approved" | "rejected" | "modified"
//   reviewer_note  ?: string
// }

// function MD({ children }: { children: string }) {
//   return (
//     <ReactMarkdown remarkPlugins={[remarkGfm]}
//       components={{
//         p: ({ children }) => <p className="text-sm text-gray-300 leading-relaxed mb-2">{children}</p>,
//         strong: ({ children }) => <strong className="text-white font-semibold">{children}</strong>,
//         // code: ({ children }) => <code className="bg-gray-800 text-green-400 font-mono text-xs px-1.5 py-0.5 rounded">{children}</code>,
//         code: ({ children, className }) => {
//           const isBlock = className?.includes("language-")
//           return isBlock
//             ? <code className="block bg-gray-950 border border-gray-700 rounded p-3 text-xs text-green-400 font-mono overflow-x-auto my-2 whitespace-pre">{children}</code>
//             : <code className="bg-gray-800 text-green-400 font-mono text-xs px-1.5 py-0.5 rounded">{children}</code>
//         },
//         pre: ({ children }) => <pre className="my-2">{children}</pre>,
//         ul: ({ children }) => <ul className="list-disc list-inside space-y-1 mb-2 text-sm text-gray-300">{children}</ul>,
//         li: ({ children }) => <li className="text-gray-300">{children}</li>,
//       }}
//     >
//       {children}
//     </ReactMarkdown>
//   )
// }

// export default function ReviewQueue() {
//   const [items, setItems]           = useState<ReviewItem[]>([])
//   const [selected, setSelected]     = useState<ReviewItem | null>(null)
//   const [reviewNote, setReviewNote] = useState("")
//   const [loading, setLoading]       = useState(true)
//   const router = useRouter()

//   // useEffect(() => {
//   //   fetch("http://127.0.0.1:8000/review/queue")
//   //     .then(r => r.json())
//   //     .then(data => { setItems(data); setLoading(false) })
//   //     .catch(() => setLoading(false))
//   // }, [])
//   useEffect(() => {
//     fetch(`${API_URL}/review/queue`)
//       .then(r => r.json())
//       .then((data: ReviewItem[]) => {
//         setItems(data)

//         // Deep link from Slack: /review?id=<request_id> → open that item
//         const id = new URLSearchParams(window.location.search).get("id")
//         if (id) {
//           const match = data.find(i => i.id === id)
//           if (match) {
//             setSelected(match)
//             setTimeout(() => {
//               document.getElementById(`item-${id}`)
//                 ?.scrollIntoView({ behavior: "smooth", block: "center" })
//             }, 100)
//           }
//         }
//         setLoading(false)
//       })
//       .catch(() => setLoading(false))
//   }, [])

//   // const handleDecision = async (id: string, status: "approved" | "rejected") => {
//   //   await fetch(`http://127.0.0.1:8000/review/${id}`, {
//   //     method : "POST",
//   //     headers: { "Content-Type": "application/json" },
//   //     body   : JSON.stringify({ status, reviewer_note: reviewNote })
//   //   })
//   const handleDecision = async (id: string, status: "approved" | "rejected") => {
//     await fetch(`${API_URL}/review/${id}`,  {
//       method : "POST",
//       headers: { "Content-Type": "application/json" },
//       body   : JSON.stringify({ status, reviewer_note: reviewNote })
//     })
//     setItems(prev => prev.map(i => i.id === id ? { ...i, status } : i))
//     setSelected(null)
//     setReviewNote("")
//   }

//   const pending  = items.filter(i => i.status === "pending")
//   const reviewed = items.filter(i => i.status !== "pending")

//   const REASON_LABELS: Record<string, string> = {
//     "high_severity_immediate"  : "High severity — immediate action required",
//     "security_issue"           : "Security vulnerability detected",
//     "security_keywords_detected": "Security keywords in description",
//     "low_confidence"           : "Low model confidence",
//     "no_similar_issues_found"  : "No similar past issues found",
//     "urgent_sentiment_detected": "Urgent sentiment detected",
//   }

//   return (
//     <main className="min-h-screen bg-gray-950 text-white">

//       {/* Nav */}
//       <nav className="border-b border-gray-800 px-8 py-4 flex items-center gap-3 sticky top-0 bg-gray-950/95 backdrop-blur z-10">
//         <span className="text-lg">🐛</span>
//         <span className="font-semibold tracking-tight">BugAnalyzer</span>
//         <span className="text-gray-600 text-xs mx-2">/</span>
//         <span className="text-sm text-gray-300">Review Queue</span>
//         <button onClick={() => router.push("/")} className="ml-auto text-xs text-gray-500 hover:text-gray-300 transition-colors">
//           ← Back to search
//         </button>
//       </nav>

//       <div className="max-w-4xl mx-auto px-6 py-10">

//         {/* Header */}
//         <div className="mb-8">
//           <h1 className="text-2xl font-bold mb-2">Human Review Queue</h1>
//           <p className="text-gray-400 text-sm">
//             Bugs flagged for human review by the Escalation Agent. Review, approve, or reject
//             the AI-generated analysis before it's sent to the reporter.
//           </p>
//         </div>

//         {loading ? (
//           <p className="text-gray-500 text-sm">Loading queue...</p>
//         ) : items.length === 0 ? (
//           <div className="bg-gray-900 border border-gray-800 rounded-xl p-10 text-center">
//             <p className="text-2xl mb-3">✅</p>
//             <p className="text-gray-300 font-medium mb-1">Queue is empty</p>
//             <p className="text-gray-500 text-sm">No bugs are currently flagged for human review.</p>
//           </div>
//         ) : (
//           <div className="space-y-8">

//             {/* Pending */}
//             {pending.length > 0 && (
//               <div>
//                 <h2 className="text-sm font-medium text-gray-400 uppercase tracking-wider mb-4">
//                   Pending review ({pending.length})
//                 </h2>
//                 <div className="space-y-3">
//                   {pending.map(item => (
//                     <div key={item.id}
//                       id={`item-${item.id}`}
//                       onClick={() => { setSelected(item); setReviewNote("") }}
//                       // onClick={() => { setSelected(item); setReviewNote("") }}
//                       className={`bg-gray-900 border rounded-xl p-5 cursor-pointer transition-all hover:border-orange-700 ${
//                         selected?.id === item.id ? "border-orange-700 bg-orange-900/10" : "border-orange-800/50"
//                       }`}>
//                       <div className="flex items-start justify-between gap-4">
//                         <div className="flex-1">
//                           <div className="flex items-center gap-2 mb-2">
//                             <span className="text-xs font-medium px-2 py-0.5 rounded border bg-orange-900/40 text-orange-400 border-orange-800">
//                               ⚠ Escalated
//                             </span>
//                             <span className="text-xs font-medium px-2 py-0.5 rounded border bg-gray-800 text-gray-400 border-gray-700">
//                               {item.user_priority}
//                             </span>
//                             <span className={`text-xs font-medium px-2 py-0.5 rounded border ${
//                               item.severity === "Critical" ? "bg-red-900/40 text-red-400 border-red-800" :
//                               item.severity === "High"     ? "bg-orange-900/40 text-orange-400 border-orange-800" :
//                               "bg-yellow-900/40 text-yellow-400 border-yellow-800"
//                             }`}>{item.severity} severity</span>
//                           </div>
//                           <p className="text-sm font-medium text-white mb-1">{item.bug_title || "Untitled bug"}</p>
//                           <p className="text-xs text-gray-500 line-clamp-2">{item.issue_description}</p>
//                           <div className="mt-2 flex flex-wrap gap-1">
//                             {item.escalation_reasons.map(r => (
//                               <span key={r} className="text-xs text-orange-400/80 bg-orange-900/20 px-2 py-0.5 rounded">
//                                 {REASON_LABELS[r] ?? r.replace(/_/g, " ")}
//                               </span>
//                             ))}
//                           </div>
//                         </div>
//                         <div className="text-right shrink-0">
//                           <p className="text-xs text-gray-600">{new Date(item.timestamp).toLocaleString()}</p>
//                           <p className="text-xs text-gray-600 mt-1">confidence {(item.confidence * 100).toFixed(0)}%</p>
//                         </div>
//                       </div>

//                       {/* Expanded review panel */}
//                       {selected?.id === item.id && (
//                         <div className="mt-5 pt-5 border-t border-gray-800">
//                           <p className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-3">AI Draft Response</p>
//                           {/* <div className="bg-gray-800/50 rounded-lg p-4 mb-5 max-h-64 overflow-y-auto">
//                             <MD>{item.draft_response.slice(0, 2000)}</MD>
//                             {item.draft_response.length > 2000 && (
//                               <p className="text-xs text-gray-500 mt-2">... (truncated for review)</p>
//                             )}
//                           </div> */}
//                           <div className="bg-gray-800/50 rounded-lg p-4 mb-5 max-h-[32rem] overflow-y-auto">
//                             <MD>{item.draft_response}</MD>
//                           </div>

//                           <div className="mb-4">
//                             <label className="block text-xs font-medium text-gray-400 mb-2">
//                               Reviewer note (optional)
//                             </label>
//                             <textarea
//                               className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2.5 text-white placeholder-gray-600 focus:outline-none focus:border-blue-500 text-sm resize-none"
//                               rows={2}
//                               placeholder="Add any notes about this review decision..."
//                               value={reviewNote}
//                               onChange={e => setReviewNote(e.target.value)}
//                               onClick={e => e.stopPropagation()}
//                             />
//                           </div>

//                           <div className="flex gap-3" onClick={e => e.stopPropagation()}>
//                             <button
//                               onClick={() => handleDecision(item.id, "approved")}
//                               className="flex-1 bg-green-700 hover:bg-green-600 text-white font-medium py-2.5 rounded-lg text-sm transition-colors"
//                             >
//                               ✓ Approve — send to reporter
//                             </button>
//                             <button
//                               onClick={() => handleDecision(item.id, "rejected")}
//                               className="flex-1 bg-gray-800 hover:bg-red-900/40 border border-gray-700 hover:border-red-700 text-gray-300 hover:text-red-400 font-medium py-2.5 rounded-lg text-sm transition-colors"
//                             >
//                               ✗ Reject — needs rework
//                             </button>
//                           </div>
//                         </div>
//                       )}
//                     </div>
//                   ))}
//                 </div>
//               </div>
//             )}

//             {/* Reviewed */}
//             {reviewed.length > 0 && (
//               <div>
//                 <h2 className="text-sm font-medium text-gray-400 uppercase tracking-wider mb-4">
//                   Previously reviewed ({reviewed.length})
//                 </h2>
//                 <div className="space-y-2">
//                   {reviewed.map(item => (
//                     <div key={item.id} className="bg-gray-900 border border-gray-800 rounded-xl px-5 py-3 flex items-center justify-between gap-4">
//                       <p className="text-sm text-gray-300 truncate">{item.bug_title || "Untitled bug"}</p>
//                       <div className="flex items-center gap-2 shrink-0">
//                         <span className={`text-xs font-medium px-2 py-0.5 rounded border ${
//                           item.status === "approved"
//                             ? "bg-green-900/40 text-green-400 border-green-800"
//                             : "bg-red-900/40 text-red-400 border-red-800"
//                         }`}>
//                           {item.status === "approved" ? "✓ Approved" : "✗ Rejected"}
//                         </span>
//                         <span className="text-xs text-gray-600">{new Date(item.timestamp).toLocaleDateString()}</span>
//                       </div>
//                     </div>
//                   ))}
//                 </div>
//               </div>
//             )}

//           </div>
//         )}
//       </div>
//     </main>
//   )
// }

// frontend/app/review/page.tsx
"use client"
import { useEffect, useRef, useState } from "react"
import { useRouter } from "next/navigation"
import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { apiFetch } from "@/lib/api"

interface ReviewItem {
  id                : string
  bug_title         : string
  issue_description : string
  user_priority     : string
  draft_response    : string
  escalation_reasons: string[]
  severity          : string
  confidence        : number
  timestamp         : string
  status            : "pending" | "approved" | "rejected"
  reviewer_note    ?: string
  reviewed_by      ?: string | null
  reviewed_at      ?: string | null
  jira_key         ?: string | null
  jira_url         ?: string | null
  revision         ?: number                    // 0 = the AI's first answer; 1+ = rewritten after feedback
  next_step        ?: "retry" | "handoff" | null
  revising         ?: boolean                   // the AI is rewriting the answer right now
  history          ?: ReviewEvent[]
}

interface ReviewEvent {
  round     : number
  action    : string
  note      : string
  actor     : string | null
  created_at: string
}

const MIN_REJECT_NOTE = 10   // keep in step with MIN_REJECT_NOTE in app.py

// interface SessionUser {
//   username: string
//   role    : "admin" | "viewer"
// }

const REASON_LABELS: Record<string, string> = {
  high_severity_immediate   : "High severity, immediate action required",
  security_issue            : "Security vulnerability detected",
  security_keywords_detected: "Security keywords in description",
  low_confidence            : "Low model confidence",
  no_similar_issues_found   : "No similar past issues found",
  urgent_sentiment_detected : "Urgent sentiment detected",
}

function MD({ children }: { children: string }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]}
      components={{
        p: ({ children }) => <p className="text-sm text-gray-300 leading-relaxed mb-2">{children}</p>,
        strong: ({ children }) => <strong className="text-white font-semibold">{children}</strong>,
        code: ({ children, className }) => {
          const isBlock = className?.includes("language-")
          return isBlock
            ? <code className="block bg-gray-950 border border-gray-700 rounded p-3 text-xs text-green-400 font-mono overflow-x-auto my-2 whitespace-pre">{children}</code>
            : <code className="bg-gray-800 text-green-400 font-mono text-xs px-1.5 py-0.5 rounded">{children}</code>
        },
        pre: ({ children }) => <pre className="my-2">{children}</pre>,
        ul: ({ children }) => <ul className="list-disc list-inside space-y-1 mb-2 text-sm text-gray-300">{children}</ul>,
        ol: ({ children }) => <ol className="list-decimal list-inside space-y-1 mb-2 text-sm text-gray-300">{children}</ol>,
        li: ({ children }) => <li className="text-gray-300">{children}</li>,
        table: ({ children }) => (
          <div className="overflow-x-auto my-3"><table className="text-xs w-full border-collapse">{children}</table></div>
        ),
        th: ({ children }) => <th className="border border-gray-700 px-3 py-1.5 text-left text-gray-300 bg-gray-800 font-medium">{children}</th>,
        td: ({ children }) => <td className="border border-gray-700 px-3 py-1.5 text-gray-400">{children}</td>,
      }}
    >
      {children}
    </ReactMarkdown>
  )
}

function safeHref(url?: string | null): string | null {
  return url && /^https?:\/\//i.test(url) ? url : null
}

function JiraLink({ item }: { item: ReviewItem }) {
  const href = safeHref(item.jira_url)
  if (!item.jira_key) return null
  return href ? (
    <a href={href} target="_blank" rel="noopener noreferrer" onClick={e => e.stopPropagation()}
       className="text-xs font-medium px-2 py-0.5 rounded border bg-blue-900/30 text-blue-300 border-blue-800 hover:bg-blue-900/50">
      Jira {item.jira_key} ↗
    </a>
  ) : (
    <span className="text-xs font-medium px-2 py-0.5 rounded border bg-gray-800 text-gray-400 border-gray-700">Jira {item.jira_key}</span>
  )
}

function History({ events }: { events: ReviewEvent[] }) {
  if (!events.length) return null
  const label = (a: string) =>
    a === "approved" ? "Approved" :
    a === "rejected" ? "Rejected" :
    a === "revised"  ? "Revised answer ready for review" :
    a === "revision_failed" ? "Revision could not be completed" : a
  const tone = (a: string) =>
    a === "approved" ? "text-green-400" : a === "rejected" ? "text-red-400" :
    a === "revision_failed" ? "text-orange-400" : "text-blue-300"
  return (
    <div>
      <p className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-2">Decision history</p>
      <ol className="space-y-2">
        {events.map((e, idx) => (
          <li key={idx} className="text-sm bg-gray-800/40 rounded-lg px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
              <span className="text-gray-500">Round {e.round + 1}</span>
              <span className={`font-medium ${tone(e.action)}`}>{label(e.action)}</span>
              {e.actor && e.actor !== "AI" && <span className="text-gray-600">by {e.actor}</span>}
              <span className="text-gray-600">{new Date(e.created_at).toLocaleString()}</span>
            </div>
            {e.note && <p className="text-gray-300 mt-1 whitespace-pre-wrap">{e.note}</p>}
          </li>
        ))}
      </ol>
    </div>
  )
}

export default function ReviewQueue() {
  const [items, setItems]           = useState<ReviewItem[]>([])
  const [mode, setMode]             = useState<"full" | "demo">("full")
  // const [user, setUser]             = useState<SessionUser | null>(null)
  const [selected, setSelected]     = useState<ReviewItem | null>(null)
  const [reviewNote, setReviewNote] = useState("")
  const [maxRevisions, setMaxRevisions] = useState(2)
  const [noteMissing, setNoteMissing] = useState(false)      // a rejection was tried without a proper reason
  const noteRef = useRef<HTMLTextAreaElement>(null)
  const [loading, setLoading]       = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError]           = useState("")
  const [highlightId, setHighlightId] = useState<string | null>(null)
  const [notice, setNotice]           = useState("")
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const router = useRouter()
  const deepLinkHandled = useRef(false)   // the Slack ?id= link is applied once, not on every 15s refresh

  // const canAct = mode === "full" && user?.role === "admin"
  const canAct = true

  // Send to login, then come back to this exact page (including ?id= from Slack)
  const goToLogin = () => {
    const here = window.location.pathname + window.location.search
    router.replace(`/login?next=${encodeURIComponent(here)}`)
  }

  // ── Load the queue ──────────────────────────────────────────────────────────
  useEffect(() => {
    const load = async () => {
      try {
        // const res = await apiFetch("/review/queue")
        const res = await apiFetch("/review-queue")
        if (res.status === 401) { goToLogin(); return }
        if (res.status === 403) { router.replace("/"); return } 
        if (!res.ok) {
          setError("Could not load the review queue.")
          setLoading(false)
          return
        }

        const data = await res.json()
        const list: ReviewItem[] = data.items ?? []
        setItems(list)
        setMode(data.mode ?? "full")
        if (typeof data.max_revisions === "number") setMaxRevisions(data.max_revisions)
        // setUser(data.user ?? null)

        // Deep link from Slack: /review?id=<request_id>
        const id = new URLSearchParams(window.location.search).get("id")
        if (id && !deepLinkHandled.current) {
          deepLinkHandled.current = true
          const match = list.find(i => i.id === id)
          if (!match) {
            setNotice("That bug is no longer in the review queue.")
          } else {
            setHighlightId(id)
            if (match.status === "pending") {
              setSelected(match)                       // open it for review
            } else {
              const by = match.reviewed_by ? ` by ${match.reviewed_by}` : ""
              const at = match.reviewed_at ? ` on ${new Date(match.reviewed_at).toLocaleString()}` : ""
              setNotice(`This bug was already ${match.status}${by}${at}.`)
              setExpandedId(id)                        // show its details
            }
            setTimeout(() => {
              document.getElementById(`item-${id}`)
                ?.scrollIntoView({ behavior: "smooth", block: "center" })
            }, 100)
          }
        }
      } catch {
        setError("Could not reach the server.")
      }
      setLoading(false)
    }
    load()
    const interval = setInterval(load, 15_000)
    return () => clearInterval(interval)
  }, [])

  // ── Approve / reject ────────────────────────────────────────────────────────
  const handleDecision = async (id: string, status: "approved" | "rejected", nextStep?: "retry" | "handoff") => {
    const note = reviewNote.trim()
    // A rejection must say why: the reporter sees it and it goes on the Jira ticket
    if (status === "rejected" && note.length < MIN_REJECT_NOTE) {
      setNoteMissing(true)
      noteRef.current?.focus()
      setError(`Please explain why you are rejecting this answer (at least ${MIN_REJECT_NOTE} characters). The reporter and the Jira ticket will see it.`)
      return
    }
    setSubmitting(true)
    setError("")
    try {
      const res = await apiFetch(`/review-queue/${id}`, {
        method : "PATCH",
        headers: { "Content-Type": "application/json" },
        body   : JSON.stringify({ status, reviewer_note: note, ...(status === "rejected" ? { next_step: nextStep ?? "handoff" } : {}) }),
      })
      if (res.status === 401) { goToLogin(); return }
      if (res.status === 403) { setError("Only admins can approve or reject."); return }
      if (!res.ok) {
        let detail = ""
        try { const d = await res.json(); if (typeof d?.detail === "string") detail = d.detail } catch {}
        setError(detail || "Could not save the decision. Please try again.")
        return
      }
      let result: { next_step?: "retry" | "handoff" | null; message?: string } = {}
      try { result = await res.json() } catch {}
      const effective = result.next_step ?? (status === "rejected" ? (nextStep ?? "handoff") : null)

      // Update the screen only after the server confirmed the save
      setItems(prev => prev.map(i =>
        i.id === id
          ? { ...i, status, reviewer_note: note, reviewed_by: null, next_step: effective,
              revising: status === "rejected" && effective === "retry" }
          : i
      ))
      if (result.message) setNotice(result.message)
      setSelected(null)
      setReviewNote("")
      setNoteMissing(false)
    } catch {
      setError("Could not reach the server.")
    } finally {
      setSubmitting(false)
    }
  }

  // const handleLogout = async () => {
  //   try { await apiFetch("/auth/logout", { method: "POST" }) } catch {}
  //   router.replace("/")
  // }

  const pending  = items.filter(i => i.status === "pending")
  const reviewed = items.filter(i => i.status !== "pending")

  return (
    <main className="min-h-screen bg-gray-950 text-white">
      <div className="max-w-4xl mx-auto px-6 py-10">

        {/* Header */}
        <div className="mb-8">
          <h1 className="text-2xl font-bold mb-2">Human Review Queue</h1>
          <p className="text-gray-400 text-sm">
            Bugs flagged for human review by the Escalation Agent. Approve the proposed solution, or reject it with a
            reason. You can then request a revised answer based on your note, or handle the bug manually.
          </p>
        </div>

        {mode === "demo" && (
          <div className="mb-6 bg-blue-900/20 border border-blue-800/50 rounded-xl px-5 py-3 text-xs text-blue-300">
            Read-only demo view: security reports are hidden and AI drafts are not shown.
          </div>
        )}

        {notice && (
          <div className="mb-6 bg-gray-800/60 border border-gray-700 rounded-xl px-5 py-3 text-sm text-gray-300">
            ℹ️ {notice}
          </div>
        )}

        {error && (
          <div className="mb-6 bg-red-900/20 border border-red-800/50 rounded-xl px-5 py-3 text-sm text-red-300">
            {error}
          </div>
        )}

        {loading ? (
          <p className="text-gray-500 text-sm">Loading queue...</p>
        ) : items.length === 0 ? (
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-10 text-center">
            <p className="text-2xl mb-3">✅</p>
            <p className="text-gray-300 font-medium mb-1">Queue is empty</p>
            <p className="text-gray-500 text-sm">No bugs are currently flagged for human review.</p>
          </div>
        ) : (
          <div className="space-y-8">

            {/* Pending */}
            {pending.length > 0 && (
              <div>
                <h2 className="text-sm font-medium text-gray-400 uppercase tracking-wider mb-4">
                  Pending review ({pending.length})
                </h2>
                <div className="space-y-3">
                  {pending.map(item => (
                    <div key={item.id}
                      id={`item-${item.id}`}
                      onClick={() => { setSelected(item); setReviewNote(""); setNoteMissing(false); setError("") }}
                      className={`bg-gray-900 border rounded-xl p-5 cursor-pointer transition-all hover:border-orange-700 ${
                        selected?.id === item.id ? "border-orange-700 bg-orange-900/10" : "border-orange-800/50"
                      }`}>
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2 mb-2">
                            <span className="text-xs font-medium px-2 py-0.5 rounded border bg-orange-900/40 text-orange-400 border-orange-800">
                              ⚠ Escalated
                            </span>
                            <span className="text-xs font-medium px-2 py-0.5 rounded border bg-gray-800 text-gray-400 border-gray-700">
                              {item.user_priority}
                            </span>
                            {(item.revision ?? 0) > 0 && (
                              <span className="text-xs font-medium px-2 py-0.5 rounded border bg-blue-900/30 text-blue-300 border-blue-800">
                                Round {(item.revision ?? 0) + 1} · revised answer
                              </span>
                            )}
                            <JiraLink item={item} />
                            <span className={`text-xs font-medium px-2 py-0.5 rounded border ${
                              item.severity === "Critical" ? "bg-red-900/40 text-red-400 border-red-800" :
                              item.severity === "High"     ? "bg-orange-900/40 text-orange-400 border-orange-800" :
                              "bg-yellow-900/40 text-yellow-400 border-yellow-800"
                            }`}>{item.severity} severity</span>
                          </div>
                          <p className="text-sm font-medium text-white mb-1">{item.bug_title || "Untitled bug"}</p>
                          <p className="text-xs text-gray-500 line-clamp-2">{item.issue_description}</p>
                          <div className="mt-2 flex flex-wrap gap-1">
                            {item.escalation_reasons.map(r => (
                              <span key={r} className="text-xs text-orange-400/80 bg-orange-900/20 px-2 py-0.5 rounded">
                                {REASON_LABELS[r] ?? r.replace(/_/g, " ")}
                              </span>
                            ))}
                          </div>
                        </div>
                        <div className="flex flex-wrap gap-x-3 sm:block sm:shrink-0 sm:text-right">
                          <p className="text-xs text-gray-600">{new Date(item.timestamp).toLocaleString()}</p>
                          <p className="text-xs text-gray-600 sm:mt-1">confidence {(item.confidence * 100).toFixed(0)}%</p>
                        </div>
                      </div>

                      {/* Expanded review panel */}
                      {selected?.id === item.id && (
                        <div className="mt-5 pt-5 border-t border-gray-800" onClick={e => e.stopPropagation()}>
                          {(item.history?.length ?? 0) > 0 && (
                            <div className="mb-5"><History events={item.history ?? []} /></div>
                          )}
                          {item.draft_response ? (
                            <>
                              <p className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-3">AI Draft Response</p>
                              <div className="bg-gray-800/50 rounded-lg p-4 mb-5 max-h-[32rem] overflow-y-auto">
                                <MD>{item.draft_response}</MD>
                              </div>
                            </>
                          ) : (
                            <p className="text-xs text-gray-500 mb-2">Details are hidden in the demo view.</p>
                          )}

                          {canAct ? (
                            <>
                              <div className="mb-4">
                                <label className="block text-xs font-medium text-gray-400 mb-2">
                                  Reviewer note <span className="text-gray-600">(optional to approve, required to reject)</span>
                                </label>
                                <textarea
                                  ref={noteRef}
                                  className={`w-full bg-gray-950 border rounded-lg px-3 py-2.5 text-white placeholder-gray-600 focus:outline-none text-sm resize-none ${
                                    noteMissing ? "border-red-500 focus:border-red-500" : "border-gray-700 focus:border-blue-500"
                                  }`}
                                  rows={3}
                                  placeholder="Required to reject: what is wrong, and what should be done instead? The reporter will see this and it is added to the Jira ticket."
                                  value={reviewNote}
                                  onChange={e => {
                                    setReviewNote(e.target.value)
                                    if (e.target.value.trim().length >= MIN_REJECT_NOTE) { setNoteMissing(false); setError("") }
                                  }}
                                />
                                {noteMissing && (
                                  <p className="mt-1.5 text-xs text-red-400">Add a note (at least {MIN_REJECT_NOTE} characters) to reject.</p>
                                )}
                              </div>
                              <button
                                disabled={submitting}
                                onClick={() => handleDecision(item.id, "approved")}
                                className="w-full mb-3 bg-green-700 hover:bg-green-600 disabled:opacity-40 text-white font-medium py-2.5 rounded-lg text-sm transition-colors"
                              >
                                ✓ Approve solution
                              </button>
                              <div className="flex flex-col gap-3 sm:flex-row">
                                <button
                                  disabled={submitting || (item.revision ?? 0) >= maxRevisions}
                                  onClick={() => handleDecision(item.id, "rejected", "retry")}
                                  title={(item.revision ?? 0) >= maxRevisions ? "The maximum number of revisions has been reached for this bug" : ""}
                                  className="flex-1 bg-gray-800 hover:bg-red-900/40 disabled:opacity-40 disabled:hover:bg-gray-800 border border-gray-700 hover:border-red-700 text-gray-300 hover:text-red-400 font-medium py-2.5 rounded-lg text-sm transition-colors"
                                >
                                  <span className="block">✗ Reject &amp; revise with my note</span>
                                  <span className="block text-xs font-normal opacity-70 mt-0.5">
                                    Revised answer prepared from your note · round {(item.revision ?? 0) + 1} of {maxRevisions + 1}
                                  </span>
                                </button>
                                <button
                                  disabled={submitting}
                                  onClick={() => handleDecision(item.id, "rejected", "handoff")}
                                  className="flex-1 bg-gray-800 hover:bg-red-900/40 disabled:opacity-40 border border-gray-700 hover:border-red-700 text-gray-300 hover:text-red-400 font-medium py-2.5 rounded-lg text-sm transition-colors"
                                >
                                  <span className="block">✗ Reject &amp; handle manually</span>
                                  <span className="block text-xs font-normal opacity-70 mt-0.5">
                                    Note required · no revision · ticket flagged for follow-up
                                  </span>
                                </button>
                              </div>
                              {(item.revision ?? 0) >= maxRevisions && (
                                <p className="mt-3 text-xs text-gray-500">
                                  The revision limit for this bug has been reached, so it can only be handled manually now.
                                </p>
                              )}
                            </>
                          ) : null}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Reviewed */}
            {reviewed.length > 0 && (
              <div>
                <h2 className="text-sm font-medium text-gray-400 uppercase tracking-wider mb-4">
                  Previously reviewed ({reviewed.length})
                </h2>
                <div className="space-y-2">
                  {/* {reviewed.map(item => (
                    <div key={item.id} id={`item-${item.id}`}
                      // className="bg-gray-900 border border-gray-800 rounded-xl px-5 py-3 flex items-center justify-between gap-4">
                      className={`bg-gray-900 border rounded-xl px-5 py-3 flex items-center justify-between gap-4 transition-colors ${
                        highlightId === item.id ? "border-blue-600 ring-1 ring-blue-600/50" : "border-gray-800"
                      }`}>
                      <p className="text-sm text-gray-300 truncate">{item.bug_title || "Untitled bug"}</p>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className={`text-xs font-medium px-2 py-0.5 rounded border ${
                          item.status === "approved"
                            ? "bg-green-900/40 text-green-400 border-green-800"
                            : "bg-red-900/40 text-red-400 border-red-800"
                        }`}>
                          {item.status === "approved" ? "✓ Approved" : "✗ Rejected"}
                        </span>
                        {item.reviewed_by && (
                          <span className="text-xs text-gray-600">by {item.reviewed_by}</span>
                        )}
                        <span className="text-xs text-gray-600">{new Date(item.timestamp).toLocaleDateString()}</span>
                      </div>
                    </div>
                  ))} */}
                  {reviewed.map(item => {
                    const isOpen = expandedId === item.id
                    return (
                      <div key={item.id} id={`item-${item.id}`}
                        className={`bg-gray-900 border rounded-xl transition-colors ${
                          highlightId === item.id ? "border-blue-600 ring-1 ring-blue-600/50" : "border-gray-800"
                        }`}>

                        {/* Summary row — click to expand */}
                        <button
                          onClick={() => setExpandedId(isOpen ? null : item.id)}
                          className="w-full px-5 py-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 text-left hover:bg-gray-800/30 rounded-xl transition-colors"
                        >
                          <p className="w-full min-w-0 truncate text-sm text-gray-300 sm:w-auto sm:flex-1">{item.bug_title || "Untitled bug"}</p>
                          <div className="flex items-center gap-2 shrink-0">
                            <span className={`text-xs font-medium px-2 py-0.5 rounded border ${
                              item.status === "approved" ? "bg-green-900/40 text-green-400 border-green-800" :
                              item.revising              ? "bg-blue-900/40 text-blue-300 border-blue-800 animate-pulse" :
                                                           "bg-red-900/40 text-red-400 border-red-800"
                            }`}>
                              {item.status === "approved" ? "✓ Approved" :
                               item.revising              ? "↻ Revision in progress" :
                               item.next_step === "handoff" ? "✗ Rejected · manual follow-up" : "✗ Rejected"}
                            </span>
                            {item.reviewed_by && (
                              <span className="text-xs text-gray-600">by {item.reviewed_by}</span>
                            )}
                            <span className="text-xs text-gray-600">{new Date(item.timestamp).toLocaleDateString()}</span>
                            <span className="text-gray-600 text-xs ml-1">{isOpen ? "▲" : "▼"}</span>
                          </div>
                        </button>

                        {/* Read-only details */}
                        {isOpen && (
                          <div className="px-5 pb-5 pt-1 border-t border-gray-800 space-y-4">
                            <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-gray-500 pt-3">
                              <span>Priority: <span className="text-gray-300">{item.user_priority}</span></span>
                              <span>Severity: <span className="text-gray-300">{item.severity}</span></span>
                              <span>Confidence: <span className="text-gray-300">{(item.confidence * 100).toFixed(0)}%</span></span>
                              {item.reviewed_at && (
                                <span>Reviewed: <span className="text-gray-300">{new Date(item.reviewed_at).toLocaleString()}</span></span>
                              )}
                              {(item.revision ?? 0) > 0 && (
                                <span>Revisions so far: <span className="text-gray-300">{item.revision}</span></span>
                              )}
                            </div>

                            {item.jira_key && <div><JiraLink item={item} /></div>}

                            {item.revising && (
                              <p className="text-sm text-blue-300 bg-blue-900/20 border border-blue-800/50 rounded-lg px-4 py-3">
                                A revision is in progress: a revised answer is being prepared from your note. It will return to <span className="font-medium">Pending review</span> when it is ready.
                              </p>
                            )}
                            {item.status === "rejected" && !item.revising && item.next_step === "handoff" && (
                              <p className="text-sm text-orange-300 bg-orange-900/20 border border-orange-800/50 rounded-lg px-4 py-3">
                                Marked for manual follow-up. No revision will be made; the reporter has been told a reviewer will follow up directly, and the Jira ticket is flagged.
                              </p>
                            )}

                            <div className="flex flex-wrap gap-1">
                              {item.escalation_reasons.map(r => (
                                <span key={r} className="text-xs text-orange-400/80 bg-orange-900/20 px-2 py-0.5 rounded">
                                  {REASON_LABELS[r] ?? r.replace(/_/g, " ")}
                                </span>
                              ))}
                            </div>

                            <div>
                              <p className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-2">Bug description</p>
                              <p className="text-sm text-gray-400 whitespace-pre-wrap">{item.issue_description}</p>
                            </div>

                            {(item.history?.length ?? 0) > 0 ? (
                              <History events={item.history ?? []} />
                            ) : item.reviewer_note ? (
                              <div>
                                <p className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-2">Reviewer note</p>
                                <p className="text-sm text-gray-300 bg-gray-800/50 rounded-lg px-4 py-3">{item.reviewer_note}</p>
                              </div>
                            ) : null}

                            {item.draft_response ? (
                              <div>
                                <p className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-2">AI Draft Response</p>
                                <div className="bg-gray-800/50 rounded-lg p-4 max-h-[32rem] overflow-y-auto">
                                  <MD>{item.draft_response}</MD>
                                </div>
                              </div>
                            ) : (
                              <p className="text-xs text-gray-500">Details are hidden in the demo view.</p>
                            )}
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              </div>
            )}

          </div>
        )}
      </div>
    </main>
  )
}