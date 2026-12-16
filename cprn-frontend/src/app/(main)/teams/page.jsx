"use client"

import { useEffect, useState } from "react"
import Link from "next/link"
import { fetchApi } from "@/lib/api"
import { useAuth } from "@/contexts/auth-context"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Loader2, UserPlus, Users } from "lucide-react"

function AddMember({ team, onAdded }) {
  const [q, setQ] = useState("")
  const [results, setResults] = useState([])
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  const search = async (e) => {
    e.preventDefault()
    setError("")
    if (q.trim().length < 2) { setError("Type at least 2 letters of the student's name."); return }
    try {
      const found = await fetchApi(`/api/teams/student-search?q=${encodeURIComponent(q.trim())}`)
      setResults(found.filter((u) => !team.members.some((m) => m.user.id === u.id)))
      if (found.length === 0) setError("No student found with that name.")
    } catch (err) { setError(err.message) }
  }
  const add = async (userId) => {
    setBusy(true); setError("")
    try {
      const updated = await fetchApi(`/api/teams/${team.id}/members`, { method: "POST", body: JSON.stringify({ user_id: userId }) })
      setResults([]); setQ("")
      onAdded(updated)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="mt-3 border-t pt-3">
      <form onSubmit={search} className="flex gap-2">
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search students by name…" aria-label="Search students by name" maxLength={60} />
        <Button type="submit" variant="outline" size="sm"><UserPlus className="h-4 w-4 mr-1" />Find</Button>
      </form>
      {results.length > 0 && (
        <ul className="mt-2 divide-y rounded-lg border">
          {results.map((u) => (
            <li key={u.id} className="flex items-center justify-between px-3 py-2 text-sm">
              <span>{u.name}</span>
              <Button size="sm" disabled={busy} onClick={() => add(u.id)}>Add</Button>
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-destructive">{error}</p>}
    </div>
  )
}

export default function TeamsPage() {
  const { user, loading: authLoading } = useAuth()
  const [teams, setTeams] = useState(null)
  const [name, setName] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!user || user.role !== "student") return
    fetchApi("/api/teams/mine").then(setTeams).catch((e) => setError(e.message))
  }, [user])

  if (authLoading) return <div className="py-20 flex justify-center"><Loader2 className="animate-spin" /></div>
  if (!user) return null
  if (user.role !== "student") {
    return <p className="py-12 text-center text-muted-foreground">Teams are for students. Experts review proposals from the <Link href="/review" className="underline">review queue</Link>.</p>
  }

  const create = async (e) => {
    e.preventDefault()
    setError("")
    if (name.trim().length < 2) { setError("Give the team a name (at least 2 characters)."); return }
    setBusy(true)
    try {
      const t = await fetchApi("/api/teams", { method: "POST", body: JSON.stringify({ name: name.trim() }) })
      setTeams((prev) => [t, ...(prev || [])]); setName("")
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="flex flex-col gap-6 pb-12">
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2"><Users className="h-6 w-6" /> My teams</h1>
        <p className="text-muted-foreground text-sm mt-1">Create a team, add fellow students, then submit proposals to problems as that team.</p>
      </div>

      <form onSubmit={create} className="flex gap-2 rounded-2xl border bg-card p-4 shadow-sm">
        <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="New team name" aria-label="New team name" maxLength={120} disabled={busy} />
        <Button type="submit" disabled={busy}>{busy ? "Creating…" : "Create team"}</Button>
      </form>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}

      {teams === null ? (
        <div className="py-10 flex justify-center"><Loader2 className="animate-spin" /></div>
      ) : teams.length === 0 ? (
        <p className="text-center py-10 text-muted-foreground border border-dashed rounded-2xl">You are not in a team yet.</p>
      ) : teams.map((t) => (
        <section key={t.id} className="rounded-2xl border bg-card p-5 shadow-sm">
          <h2 className="font-bold text-lg">{t.name}</h2>
          <ul className="mt-2 flex flex-wrap gap-2">
            {t.members.map((m) => (
              <li key={m.user.id} className="rounded-full bg-muted px-3 py-1 text-sm">
                {m.user.name}{m.user.id === t.leader_id ? " (leader)" : ""}
              </li>
            ))}
          </ul>
          {t.leader_id === user.id && <AddMember team={t} onAdded={(upd) => setTeams((prev) => prev.map((x) => (x.id === upd.id ? upd : x)))} />}
        </section>
      ))}
    </div>
  )
}
