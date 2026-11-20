"use client"

import { useCallback, useEffect, useState } from "react"
import Link from "next/link"
import { fetchApi } from "@/lib/api"
import { useAuth } from "@/contexts/auth-context"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { ROLE_LABEL, formatDateTime } from "@/lib/roles"
import { Loader2 } from "lucide-react"

const TABS = [["moderation", "Moderation queue"], ["users", "Users & roles"], ["analytics", "Pilot analytics"], ["feedback", "Feedback"]]

// ───────────────────────── moderation ─────────────────────────
function RecordRow({ rec, onDecided }) {
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [events, setEvents] = useState(null)

  const decide = async (action) => {
    setError("")
    if (action !== "approve" && !note.trim()) { setError("A note is required when rejecting or requesting changes."); return }
    setBusy(true)
    try {
      await fetchApi(`/api/admin/moderation/${rec.id}/decision`, { method: "POST", body: JSON.stringify({ action, note: note.trim() || null }) })
      onDecided(rec.id)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const loadTrail = async () => setEvents((await fetchApi(`/api/admin/moderation/${rec.id}`)).events)

  return (
    <li className="rounded-2xl border bg-card p-4 shadow-sm flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="font-semibold capitalize">{rec.content_type} #{rec.content_id}
          {rec.content_type === "problem" && <> · <Link className="text-primary underline" href={`/problem/${rec.content_id}`}>open</Link></>}
        </span>
        <span className="text-muted-foreground">by {rec.author?.name} · {formatDateTime(rec.created_at)}</span>
        <span className="rounded-full bg-amber-100 text-amber-900 dark:bg-amber-900/30 dark:text-amber-200 px-2.5 py-0.5 text-xs font-semibold">risk {Number(rec.risk_score).toFixed(2)}</span>
      </div>
      <pre className="whitespace-pre-wrap break-words rounded-lg bg-muted/40 p-3 text-sm max-h-48 overflow-auto font-sans">{rec.content_snapshot}</pre>
      <ul className="flex flex-wrap gap-2 text-xs">
        {(rec.reasons || []).map((r, i) => <li key={i} className="rounded bg-muted px-2 py-1" title={r.detail}><b>{r.rule}</b> {Number(r.weight).toFixed(2)} — {r.detail}</li>)}
      </ul>
      <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note to the author (required to reject / request changes)" aria-label="Moderator note" maxLength={2000} disabled={busy} />
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <div className="flex flex-wrap items-center gap-2 justify-between">
        <button type="button" className="text-xs text-primary underline" onClick={loadTrail}>{events ? "" : "Show audit trail"}</button>
        <div className="flex gap-2">
          <Button size="sm" disabled={busy} onClick={() => decide("approve")}>Approve</Button>
          <Button size="sm" variant="outline" disabled={busy} onClick={() => decide("request_changes")}>Request changes</Button>
          <Button size="sm" variant="destructive" disabled={busy} onClick={() => decide("reject")}>Reject</Button>
        </div>
      </div>
      {events && (
        <ol className="text-xs text-muted-foreground list-decimal pl-5">
          {events.map((e) => <li key={e.id}>{formatDateTime(e.created_at)} — {e.action} ({e.from_status || "–"} → {e.to_status}){e.note ? `: ${e.note}` : ""}</li>)}
        </ol>
      )}
    </li>
  )
}

function ModerationTab() {
  const [items, setItems] = useState(null)
  const [error, setError] = useState("")
  useEffect(() => { fetchApi("/api/admin/moderation?status=flagged").then(setItems).catch((e) => setError(e.message)) }, [])
  if (error) return <p role="alert" className="text-destructive text-sm">{error}</p>
  if (!items) return <Loader2 className="animate-spin" />
  return items.length === 0
    ? <p className="text-center py-10 text-muted-foreground border border-dashed rounded-2xl">Nothing is waiting for moderation.</p>
    : <ul className="flex flex-col gap-4">{items.map((r) => <RecordRow key={r.id} rec={r} onDecided={(id) => setItems((p) => p.filter((x) => x.id !== id))} />)}</ul>
}

// ───────────────────────── users & roles ─────────────────────────
function UsersTab({ me }) {
  const [users, setUsers] = useState(null)
  const [q, setQ] = useState("")
  const [error, setError] = useState("")
  const load = useCallback(() => fetchApi(`/api/admin/users?limit=100${q ? `&q=${encodeURIComponent(q)}` : ""}`).then(setUsers).catch((e) => setError(e.message)), [q])
  useEffect(() => { load() }, [load])

  const setRole = async (id, role) => {
    setError("")
    try { const u = await fetchApi(`/api/admin/users/${id}/role`, { method: "PUT", body: JSON.stringify({ role }) }); setUsers((p) => p.map((x) => (x.id === id ? u : x))) }
    catch (err) { setError(err.message) }
  }
  return (
    <div className="flex flex-col gap-3">
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or e-mail…" aria-label="Search users" maxLength={100} />
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {!users ? <Loader2 className="animate-spin" /> : (
        <div className="overflow-x-auto rounded-2xl border bg-card">
          <table className="w-full text-sm">
            <thead className="text-left text-muted-foreground"><tr><th className="p-3">Name</th><th className="p-3">E-mail</th><th className="p-3">Verified</th><th className="p-3">Role</th></tr></thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-t">
                  <td className="p-3">{u.name}</td><td className="p-3">{u.email}</td><td className="p-3">{u.is_email_verified ? "yes" : "no"}</td>
                  <td className="p-3">
                    {u.id === me.id ? <span className="text-muted-foreground">{ROLE_LABEL[u.role]} (you)</span> : (
                      <select value={u.role} onChange={(e) => setRole(u.id, e.target.value)} className="h-8 rounded-md border border-input bg-background px-2" aria-label={`Role of ${u.name}`}>
                        {Object.entries(ROLE_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                      </select>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-xs text-muted-foreground">Only administrators can make someone an expert or administrator. Users can never change their own role.</p>
    </div>
  )
}

// ───────────────────────── analytics & feedback ─────────────────────────
function Stat({ label, value }) {
  return <div className="rounded-xl border bg-card p-4"><div className="text-2xl font-bold">{value ?? "–"}</div><div className="text-xs text-muted-foreground">{label}</div></div>
}
const kv = (o) => Object.entries(o || {}).map(([k, v]) => `${k}: ${v}`).join(" · ") || "none"

function AnalyticsTab() {
  const [a, setA] = useState(null)
  const [error, setError] = useState("")
  useEffect(() => { fetchApi("/api/admin/analytics").then(setA).catch((e) => setError(e.message)) }, [])
  if (error) return <p role="alert" className="text-destructive text-sm">{error}</p>
  if (!a) return <Loader2 className="animate-spin" />
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <Stat label="Registered users" value={a.users.registered_total} />
        <Stat label="Active, last 7 days" value={a.users.active_last_7_days} />
        <Stat label="Problems submitted" value={a.problems.submitted_total} />
        <Stat label="Proposals submitted" value={a.proposals.submitted_total} />
        <Stat label="Proposals approved" value={a.proposals.approved} />
        <Stat label="Expert reviews" value={a.reviews.total} />
        <Stat label="Comments" value={a.engagement.comments_total} />
        <Stat label="Feedback responses" value={a.feedback.responses_total} />
      </div>
      <div className="rounded-xl border bg-card p-4 text-sm flex flex-col gap-1">
        <p><b>Users by role</b> — {kv(a.users.by_role)}</p>
        <p><b>Problems by moderation status</b> — {kv(a.problems.by_moderation_status)}</p>
        <p><b>Proposals by status</b> — {kv(a.proposals.by_status)}</p>
        <p><b>Moderation records</b> — {kv(a.moderation.records_by_status)}</p>
      </div>
      <p className="text-xs text-muted-foreground">Aggregate counts only — no names or e-mail addresses. {a.not_measured?.completed_projects}</p>
    </div>
  )
}

function FeedbackTab() {
  const [round, setRound] = useState("pilot-1")
  const [s, setS] = useState(null)
  const [error, setError] = useState("")
  useEffect(() => { fetchApi(`/api/admin/feedback/summary?round=${encodeURIComponent(round)}`).then(setS).catch((e) => setError(e.message)) }, [round])
  if (error) return <p role="alert" className="text-destructive text-sm">{error}</p>
  if (!s) return <Loader2 className="animate-spin" />
  return (
    <div className="flex flex-col gap-3">
      <Input value={round} onChange={(e) => setRound(e.target.value.replace(/[^A-Za-z0-9_.-]/g, ""))} aria-label="Feedback round" className="max-w-xs" maxLength={40} />
      <div className="grid grid-cols-3 gap-3">
        <Stat label="Responses" value={s.responses} /><Stat label="Mean SUS (0–100)" value={s.sus_mean} /><Stat label="Would use again (1–5)" value={s.would_use_again_mean} />
      </div>
      <p className="text-sm">By role — {Object.entries(s.by_role).map(([r, v]) => `${r}: n=${v.n}, SUS ${v.sus_mean}`).join(" · ") || "no responses yet"}</p>
      {s.comments.length > 0 && <ul className="list-disc pl-5 text-sm">{s.comments.map((c, i) => <li key={i}>{c}</li>)}</ul>}
      <p className="text-xs text-muted-foreground">{s.note}</p>
    </div>
  )
}

export default function AdminPage() {
  const { user, loading: authLoading } = useAuth()
  const [tab, setTab] = useState("moderation")
  if (authLoading) return <div className="py-20 flex justify-center"><Loader2 className="animate-spin" /></div>
  if (!user) return null
  if (user.role !== "admin") return <p className="py-12 text-center text-muted-foreground">Administrators only.</p>
  return (
    <div className="flex flex-col gap-5 pb-12">
      <h1 className="text-2xl font-bold">Administration</h1>
      <div className="flex flex-wrap gap-2" role="tablist">
        {TABS.map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`rounded-full border px-4 py-1.5 text-sm ${tab === k ? "border-primary bg-primary/10 font-semibold" : "border-input"}`}>{l}</button>
        ))}
      </div>
      {tab === "moderation" && <ModerationTab />}
      {tab === "users" && <UsersTab me={user} />}
      {tab === "analytics" && <AnalyticsTab />}
      {tab === "feedback" && <FeedbackTab />}
    </div>
  )
}
