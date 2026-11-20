"use client"

import { useState, useEffect } from "react"
import { createPortal } from "react-dom"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { X, Paperclip, Send, Users } from "lucide-react"
import { fetchApi } from "@/lib/api"
import { useAuth } from "@/contexts/auth-context"

const TIMELINES = [
  ["1-week", "Less than 1 week"],
  ["1-month", "1 month"],
  ["3-months", "1–3 months"],
  ["6-months", "3–6 months"],
  ["ongoing", "Ongoing"],
]

/**
 * Structured proposal submission (replaces the old "proposal as chat messages" flow).
 * Only students who belong to a team can submit. Proposals are screened by automated abuse detection and then
 * reviewed by an expert; the author of the problem and the experts see them under the problem / in the review queue.
 */
export function SendProposalModal({ problemId, problemTitle = "", isOwnPost = false }) {
  const { user, loading: authLoading } = useAuth()
  const router = useRouter()
  const [isOpen, setIsOpen] = useState(false)
  const [teams, setTeams] = useState(null)
  const [teamId, setTeamId] = useState("")
  const [newTeamName, setNewTeamName] = useState("")
  const [form, setForm] = useState({ title: "", summary: "", approach: "", timeline: "", budget: "" })
  const [file, setFile] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState("")
  const [result, setResult] = useState(null)

  useEffect(() => {
    if (!isOpen || user?.role !== "student") return
    fetchApi("/api/teams/mine")
      .then((t) => { setTeams(t); if (t.length) setTeamId((cur) => cur || String(t[0].id)) })
      .catch((e) => setError(e.message || "Could not load your teams"))
  }, [isOpen, user?.role])

  if (isOwnPost || authLoading) return null

  if (!user) {
    return <Link href="/auth/login" className="text-sm font-semibold text-primary hover:underline">Log in to submit a proposal</Link>
  }
  if (user.role !== "student") {
    return <p className="text-sm text-muted-foreground">Proposals are submitted by student teams and reviewed by experts.</p>
  }

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const createTeam = async () => {
    if (newTeamName.trim().length < 2) { setError("Give your team a name (at least 2 characters)."); return }
    setError("")
    try {
      const t = await fetchApi("/api/teams", { method: "POST", body: JSON.stringify({ name: newTeamName.trim() }) })
      setTeams((prev) => [t, ...(prev || [])])
      setTeamId(String(t.id))
      setNewTeamName("")
    } catch (e) { setError(e.message || "Could not create the team") }
  }

  const handleSubmit = async () => {
    setError("")
    if (!teamId) { setError("Choose or create a team first."); return }
    if (form.title.trim().length < 3) { setError("Please add a proposal title."); return }
    if (form.summary.trim().length < 20) { setError("The summary needs at least 20 characters."); return }
    if (form.approach.trim().length < 20) { setError("Describe your approach in at least 20 characters."); return }
    setLoading(true)
    try {
      let documentUrl = null
      if (file) {
        const fd = new FormData()
        fd.append("file", file)
        documentUrl = (await fetchApi("/api/upload", { method: "POST", body: fd })).url
      }
      const created = await fetchApi("/api/proposals", {
        method: "POST",
        body: JSON.stringify({
          problem_id: problemId,
          team_id: Number(teamId),
          title: form.title.trim(),
          summary: form.summary.trim(),
          approach: form.approach.trim(),
          timeline: form.timeline || null,
          budget: form.budget ? Number(form.budget) : null,
          document_url: documentUrl,
        }),
      })
      setResult(created)
    } catch (err) {
      setError(err.message || "Failed to submit the proposal")
    } finally {
      setLoading(false)
    }
  }

  const close = () => { setIsOpen(false); setResult(null); setError("") }

  return (
    <>
      <Button
        onClick={() => setIsOpen(true)}
        className="rounded-full font-bold px-6 h-9 flex-1 sm:flex-none bg-[#2a2a2a] hover:bg-[#3a3a3a] text-white shadow-sm border-0 transition-colors"
      >
        Submit Proposal
      </Button>

      {isOpen && typeof document !== "undefined" && createPortal(
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-background/80 backdrop-blur-sm" role="dialog" aria-modal="true" aria-label="Submit proposal">
          <div className="bg-card w-full max-w-xl max-h-[92vh] rounded-[24px] shadow-2xl border border-border flex flex-col overflow-hidden">
            <div className="px-6 py-5 border-b flex items-center justify-between bg-muted/20">
              <div>
                <h2 className="text-[20px] font-bold">Submit a proposal</h2>
                <p className="text-sm text-muted-foreground mt-0.5 line-clamp-1">For: {problemTitle || "this problem"}</p>
              </div>
              <Button variant="ghost" size="icon" className="h-9 w-9 rounded-full" onClick={close} aria-label="Close"><X className="h-5 w-5" /></Button>
            </div>

            {result ? (
              <div className="p-6 flex flex-col gap-4">
                <p className="font-semibold">Your proposal was submitted.</p>
                {result.moderation_status !== "approved" ? (
                  <p className="text-sm rounded-lg bg-amber-100 text-amber-900 dark:bg-amber-900/30 dark:text-amber-200 p-3">
                    It was held for a moderator to look at before experts can see it. You can follow its status under “My proposals”.
                  </p>
                ) : (
                  <p className="text-sm text-muted-foreground">An expert will review it. You will see their feedback under “My proposals”.</p>
                )}
                <div className="flex justify-end gap-3">
                  <Button variant="ghost" onClick={close}>Close</Button>
                  <Button onClick={() => { close(); router.push("/proposals") }}>Go to my proposals</Button>
                </div>
              </div>
            ) : (
              <>
                <div className="p-6 flex flex-col gap-5 overflow-y-auto">
                  <div className="flex flex-col gap-2">
                    <label className="text-[15px] font-bold flex items-center gap-2"><Users className="h-4 w-4" /> Team</label>
                    {teams && teams.length > 0 && (
                      <select value={teamId} onChange={(e) => setTeamId(e.target.value)} className="h-10 rounded-md border border-input bg-background px-3 text-sm" disabled={loading}>
                        {teams.map((t) => <option key={t.id} value={t.id}>{t.name} ({t.members.length} member{t.members.length === 1 ? "" : "s"})</option>)}
                      </select>
                    )}
                    <div className="flex gap-2">
                      <Input value={newTeamName} onChange={(e) => setNewTeamName(e.target.value)} placeholder={teams?.length ? "…or create another team" : "Name your team to get started"} disabled={loading} maxLength={120} />
                      <Button type="button" variant="outline" onClick={createTeam} disabled={loading}>Create</Button>
                    </div>
                    <p className="text-xs text-muted-foreground">Add teammates from <Link href="/teams" className="underline">My teams</Link>.</p>
                  </div>

                  <Field label="Title *"><Input value={form.title} onChange={set("title")} maxLength={255} disabled={loading} placeholder="A short name for your solution" /></Field>
                  <Field label="Summary *" hint="What will you build and who benefits? (20–3000 characters)">
                    <textarea value={form.summary} onChange={set("summary")} rows={3} maxLength={3000} disabled={loading} className="w-full rounded-xl border border-border/60 bg-muted/20 px-4 py-3 text-[15px] outline-none focus:border-foreground/50 resize-none" />
                  </Field>
                  <Field label="Approach *" hint="Method, milestones, team experience (20–10000 characters)">
                    <textarea value={form.approach} onChange={set("approach")} rows={5} maxLength={10000} disabled={loading} className="w-full rounded-xl border border-border/60 bg-muted/20 px-4 py-3 text-[15px] outline-none focus:border-foreground/50 resize-none" />
                  </Field>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <Field label="Timeline">
                      <select value={form.timeline} onChange={set("timeline")} className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm" disabled={loading}>
                        <option value="">Not specified</option>
                        {TIMELINES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                      </select>
                    </Field>
                    <Field label="Proposed budget (₹)">
                      <Input type="number" min="0" value={form.budget} onChange={set("budget")} disabled={loading} placeholder="Optional" />
                    </Field>
                  </div>
                  <Field label="Attach document" hint="Optional: PDF, DOCX or PPTX up to 10 MB">
                    <label className="flex items-center gap-2 cursor-pointer rounded-xl border-2 border-dashed border-border/60 p-3 text-sm hover:bg-muted/40">
                      <Paperclip className="h-4 w-4 text-blue-500" />
                      <span className="truncate">{file ? file.name : "Click to choose a file"}</span>
                      <input type="file" className="hidden" accept=".pdf,.docx,.pptx" onChange={(e) => setFile(e.target.files?.[0] || null)} disabled={loading} />
                    </label>
                  </Field>

                  {error && <div role="alert" className="text-destructive font-medium text-sm bg-destructive/10 rounded-xl px-4 py-3">{error}</div>}
                </div>
                <div className="px-6 py-4 border-t bg-muted/10 flex items-center justify-end gap-3">
                  <Button variant="ghost" className="rounded-full px-5" onClick={close} disabled={loading}>Cancel</Button>
                  <Button className="rounded-full px-6 gap-2 bg-foreground hover:bg-foreground/90 text-background font-bold" disabled={loading} onClick={handleSubmit}>
                    {loading ? "Submitting..." : "Submit proposal"} <Send className="h-4 w-4" />
                  </Button>
                </div>
              </>
            )}
          </div>
        </div>,
        document.body
      )}
    </>
  )
}

function Field({ label, hint, children }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-[15px] font-bold">{label}</label>
      {hint && <p className="text-xs text-muted-foreground -mt-1">{hint}</p>}
      {children}
    </div>
  )
}
