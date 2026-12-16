"use client"

import { useEffect, useState } from "react"
import { fetchApi } from "@/lib/api"
import { useAuth } from "@/contexts/auth-context"
import { Button } from "@/components/ui/button"
import { Loader2 } from "lucide-react"

const LABELS = ["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"]

function Scale({ name, value, onChange }) {
  return (
    <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={name}>
      {LABELS.map((l, i) => (
        <label key={l} className={`cursor-pointer rounded-lg border px-3 py-1.5 text-xs sm:text-sm ${value === i + 1 ? "border-primary bg-primary/10 font-semibold" : "border-input"}`}>
          <input type="radio" className="sr-only" name={name} checked={value === i + 1} onChange={() => onChange(i + 1)} />{i + 1} · {l}
        </label>
      ))}
    </div>
  )
}

export default function FeedbackPage() {
  const { user, loading: authLoading } = useAuth()
  const [items, setItems] = useState([])
  const [answers, setAnswers] = useState(Array(10).fill(0))
  const [again, setAgain] = useState(0)
  const [comment, setComment] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [done, setDone] = useState(false)

  useEffect(() => { fetchApi("/api/feedback/questionnaire").then((q) => setItems(q.items)).catch((e) => setError(e.message)) }, [])

  if (authLoading) return <div className="py-20 flex justify-center"><Loader2 className="animate-spin" /></div>
  if (!user) return null
  if (done) return <div className="py-16 text-center"><h1 className="text-2xl font-bold">Thank you!</h1><p className="text-muted-foreground mt-2">Your feedback was recorded.</p></div>

  const submit = async (e) => {
    e.preventDefault()
    setError("")
    if (answers.some((a) => a === 0) || again === 0) { setError("Please answer every question."); return }
    setBusy(true)
    try {
      await fetchApi("/api/feedback", { method: "POST", body: JSON.stringify({ sus_answers: answers, would_use_again: again, comment: comment.trim() || null }) })
      setDone(true)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-6 pb-12">
      <div>
        <h1 className="text-2xl font-bold">Tell us how it went</h1>
        <p className="text-muted-foreground text-sm mt-1">Ten short statements (the standard System Usability Scale). One response per person. Your answers are only shown to administrators as totals and are not linked to your name.</p>
      </div>
      {items.map((text, i) => (
        <fieldset key={i} className="flex flex-col gap-2">
          <legend className="font-medium text-[15px]">{i + 1}. {text}</legend>
          <Scale name={`sus-${i}`} value={answers[i]} onChange={(v) => setAnswers((a) => a.map((x, j) => (j === i ? v : x)))} />
        </fieldset>
      ))}
      <fieldset className="flex flex-col gap-2">
        <legend className="font-medium text-[15px]">11. I would use CommUnity again.</legend>
        <Scale name="again" value={again} onChange={setAgain} />
      </fieldset>
      <label className="flex flex-col gap-1 text-[15px] font-medium">Anything else? (optional — please do not include personal details)
        <textarea value={comment} onChange={(e) => setComment(e.target.value)} maxLength={1000} rows={3} className="rounded-xl border border-input bg-background px-3 py-2 text-sm font-normal" />
      </label>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <div><Button type="submit" disabled={busy}>{busy ? "Sending…" : "Send feedback"}</Button></div>
    </form>
  )
}
