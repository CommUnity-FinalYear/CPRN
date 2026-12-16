"use client"

import { useEffect, useState } from "react"
import { fetchApi } from "@/lib/api"
import { useAuth } from "@/contexts/auth-context"
import { Button } from "@/components/ui/button"
import { ProposalCard } from "@/components/proposals/proposal-card"
import { Loader2 } from "lucide-react"

const CRITERIA = [
  ["feasibility", "Feasibility"],
  ["technical_quality", "Technical quality"],
  ["impact", "Expected impact"],
  ["implementation", "Implementation strategy"],
]

function ReviewForm({ proposal, onDone }) {
  const [scores, setScores] = useState({ feasibility: 3, technical_quality: 3, impact: 3, implementation: 3 })
  const [decision, setDecision] = useState("request_changes")
  const [feedback, setFeedback] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  const submit = async () => {
    setError("")
    if (feedback.trim().length < 10) { setError("Written feedback is required (at least 10 characters)."); return }
    setBusy(true)
    try {
      await fetchApi(`/api/proposals/${proposal.id}/reviews`, { method: "POST", body: JSON.stringify({ decision, feedback: feedback.trim(), ...scores }) })
      onDone(proposal.id)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="border-t pt-3 flex flex-col gap-4">
      <h4 className="text-sm font-semibold">Your evaluation</h4>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {CRITERIA.map(([k, label]) => (
          <label key={k} className="flex items-center justify-between gap-3 text-sm">
            <span>{label}</span>
            <select value={scores[k]} onChange={(e) => setScores((s) => ({ ...s, [k]: Number(e.target.value) }))} className="h-9 rounded-md border border-input bg-background px-2" disabled={busy}>
              {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
        ))}
      </div>
      <p className="text-xs text-muted-foreground">1 = very weak, 5 = excellent. A proposal whose weighted score is below 3.0 cannot be approved.</p>
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Decision">
        {[["approve", "Approve"], ["request_changes", "Request changes"], ["reject", "Reject"]].map(([v, l]) => (
          <label key={v} className={`cursor-pointer rounded-full border px-4 py-1.5 text-sm ${decision === v ? "border-primary bg-primary/10 font-semibold" : "border-input"}`}>
            <input type="radio" className="sr-only" name={`decision-${proposal.id}`} checked={decision === v} onChange={() => setDecision(v)} />{l}
          </label>
        ))}
      </div>
      <textarea value={feedback} onChange={(e) => setFeedback(e.target.value)} rows={4} maxLength={5000} placeholder="Feedback for the team (required)" aria-label="Feedback" className="rounded-xl border border-input bg-background px-3 py-2 text-sm" disabled={busy} />
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <div className="flex justify-end"><Button onClick={submit} disabled={busy}>{busy ? "Saving…" : "Submit review"}</Button></div>
    </div>
  )
}

export default function ReviewQueuePage() {
  const { user, loading: authLoading } = useAuth()
  const [items, setItems] = useState(null)
  const [error, setError] = useState("")

  useEffect(() => {
    if (!user || user.role !== "expert") return
    fetchApi("/api/proposals/review-queue").then(setItems).catch((e) => setError(e.message))
  }, [user])

  if (authLoading) return <div className="py-20 flex justify-center"><Loader2 className="animate-spin" /></div>
  if (!user) return null
  if (user.role !== "expert") return <p className="py-12 text-center text-muted-foreground">Only experts can review proposals.</p>

  return (
    <div className="flex flex-col gap-5 pb-12">
      <div>
        <h1 className="text-2xl font-bold">Proposals awaiting review</h1>
        <p className="text-muted-foreground text-sm mt-1">Oldest first. Every review is kept in the proposal&apos;s history and shown to the team.</p>
      </div>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {items === null ? <div className="py-10 flex justify-center"><Loader2 className="animate-spin" /></div>
        : items.length === 0 ? <p className="text-center py-10 text-muted-foreground border border-dashed rounded-2xl">The queue is empty.</p>
        : items.map((p) => (
          <ProposalCard key={p.id} proposal={p}>
            <ReviewForm proposal={p} onDone={(id) => setItems((prev) => prev.filter((x) => x.id !== id))} />
          </ProposalCard>
        ))}
    </div>
  )
}
