"use client"

import { useEffect, useState } from "react"
import Link from "next/link"
import { fetchApi } from "@/lib/api"
import { useAuth } from "@/contexts/auth-context"
import { Button } from "@/components/ui/button"
import { ProposalCard } from "@/components/proposals/proposal-card"
import { Loader2 } from "lucide-react"

function RevisionForm({ proposal, onSaved, onCancel }) {
  const [form, setForm] = useState({ title: proposal.title, summary: proposal.summary, approach: proposal.approach })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const save = async () => {
    setError("")
    const body = {}
    for (const k of ["title", "summary", "approach"]) if (form[k].trim() !== proposal[k]) body[k] = form[k].trim()
    if (Object.keys(body).length === 0) { setError("Change something before re-submitting."); return }
    setBusy(true)
    try { onSaved(await fetchApi(`/api/proposals/${proposal.id}`, { method: "PUT", body: JSON.stringify(body) })) }
    catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="border-t pt-3 flex flex-col gap-3">
      <input value={form.title} onChange={set("title")} maxLength={255} aria-label="Title" className="h-10 rounded-md border border-input bg-background px-3 text-sm" />
      <textarea value={form.summary} onChange={set("summary")} rows={3} maxLength={3000} aria-label="Summary" className="rounded-xl border border-input bg-background px-3 py-2 text-sm" />
      <textarea value={form.approach} onChange={set("approach")} rows={5} maxLength={10000} aria-label="Approach" className="rounded-xl border border-input bg-background px-3 py-2 text-sm" />
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <div className="flex gap-2 justify-end">
        <Button variant="ghost" onClick={onCancel} disabled={busy}>Cancel</Button>
        <Button onClick={save} disabled={busy}>{busy ? "Saving…" : "Re-submit for review"}</Button>
      </div>
    </div>
  )
}

export default function MyProposalsPage() {
  const { user, loading: authLoading } = useAuth()
  const [items, setItems] = useState(null)
  const [error, setError] = useState("")
  const [editing, setEditing] = useState(null)

  useEffect(() => {
    if (!user || user.role !== "student") return
    fetchApi("/api/proposals/mine").then(setItems).catch((e) => setError(e.message))
  }, [user])

  if (authLoading) return <div className="py-20 flex justify-center"><Loader2 className="animate-spin" /></div>
  if (!user) return null
  if (user.role !== "student") return <p className="py-12 text-center text-muted-foreground">This page lists proposals submitted by student teams.</p>

  const replace = (p) => { setItems((prev) => prev.map((x) => (x.id === p.id ? p : x))); setEditing(null) }
  const withdraw = async (id) => {
    if (!confirm("Withdraw this proposal? It will leave the review queue.")) return
    try { replace(await fetchApi(`/api/proposals/${id}/withdraw`, { method: "POST" })) } catch (e) { setError(e.message) }
  }

  return (
    <div className="flex flex-col gap-5 pb-12">
      <div>
        <h1 className="text-2xl font-bold">My proposals</h1>
        <p className="text-muted-foreground text-sm mt-1">Proposals submitted by your teams, with expert feedback. Find problems on the <Link href="/" className="underline">feed</Link>.</p>
      </div>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {items === null ? <div className="py-10 flex justify-center"><Loader2 className="animate-spin" /></div>
        : items.length === 0 ? <p className="text-center py-10 text-muted-foreground border border-dashed rounded-2xl">No proposals yet.</p>
        : items.map((p) => (
          <ProposalCard key={p.id} proposal={p}>
            {["submitted", "changes_requested"].includes(p.status) && p.moderation_status !== "rejected" && editing !== p.id && (
              <div className="flex gap-2 justify-end">
                <Button variant="outline" size="sm" onClick={() => setEditing(p.id)}>{p.status === "changes_requested" ? "Revise" : "Edit"}</Button>
                <Button variant="ghost" size="sm" onClick={() => withdraw(p.id)}>Withdraw</Button>
              </div>
            )}
            {editing === p.id && <RevisionForm proposal={p} onSaved={replace} onCancel={() => setEditing(null)} />}
          </ProposalCard>
        ))}
    </div>
  )
}
