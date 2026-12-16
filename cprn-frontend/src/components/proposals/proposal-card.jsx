"use client"

import { useState } from "react"
import Link from "next/link"
import { API_URL } from "@/lib/api"
import { PROPOSAL_STATUS, MODERATION_STATUS, formatDateTime } from "@/lib/roles"

const DECISION_LABEL = { approve: "Approved", reject: "Rejected", request_changes: "Changes requested" }

export function StatusChip({ status, map = PROPOSAL_STATUS }) {
  const s = map[status] || { label: status, cls: "bg-muted text-muted-foreground" }
  return <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${s.cls}`}>{s.label}</span>
}

function docUrl(url) {
  if (!url) return null
  return url.startsWith("/") ? `${API_URL}${url}` : url
}

/** One proposal with its full expert review history. `children` renders action buttons / forms underneath. */
export function ProposalCard({ proposal, showProblem = true, children }) {
  const [open, setOpen] = useState(false)
  const reviews = proposal.reviews || []
  const doc = docUrl(proposal.document_url)

  return (
    <article className="rounded-2xl border bg-card p-5 shadow-sm flex flex-col gap-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="font-bold text-[17px] leading-snug break-words">{proposal.title}</h3>
          <p className="text-sm text-muted-foreground">
            Team <span className="font-medium text-foreground">{proposal.team?.name}</span>
            {" · "}by {proposal.submitter?.name}
            {" · "}revision {proposal.revision}
            {" · "}updated {formatDateTime(proposal.updated_at)}
          </p>
          {showProblem && proposal.problem && (
            <p className="text-sm">
              For problem: <Link href={`/problem/${proposal.problem.id}`} className="font-medium text-primary hover:underline">{proposal.problem.title}</Link>
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusChip status={proposal.status} />
          {proposal.moderation_status && proposal.moderation_status !== "approved" && (
            <StatusChip status={proposal.moderation_status} map={MODERATION_STATUS} />
          )}
        </div>
      </div>

      <p className="text-[15px] leading-relaxed whitespace-pre-wrap">{proposal.summary}</p>

      <button type="button" onClick={() => setOpen((o) => !o)} className="self-start text-sm font-medium text-primary hover:underline" aria-expanded={open}>
        {open ? "Hide details" : "Show approach and details"}
      </button>
      {open && (
        <div className="flex flex-col gap-2 text-[15px]">
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Approach</h4>
            <p className="whitespace-pre-wrap leading-relaxed">{proposal.approach}</p>
          </div>
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-muted-foreground">
            {proposal.timeline && <span>Timeline: <b className="text-foreground">{proposal.timeline}</b></span>}
            {proposal.budget != null && <span>Budget: <b className="text-foreground">₹{Number(proposal.budget).toLocaleString()}</b></span>}
            {doc && <a href={doc} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">Open attached document</a>}
          </div>
        </div>
      )}

      {reviews.length > 0 && (
        <div className="border-t pt-3 flex flex-col gap-3">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Expert review history</h4>
          {reviews.map((r) => (
            <div key={r.id} className="rounded-xl bg-muted/30 p-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold">{DECISION_LABEL[r.decision] || r.decision} <span className="font-normal text-muted-foreground">on revision {r.proposal_revision}</span></span>
                <span className="text-muted-foreground">{r.reviewer?.name} · {formatDateTime(r.created_at)}</span>
              </div>
              <p className="mt-1 text-muted-foreground">
                Score <b className="text-foreground">{Number(r.overall_score).toFixed(2)}/5</b>
                {" — "}feasibility {r.feasibility}, technical {r.technical_quality}, impact {r.impact}, implementation {r.implementation}
              </p>
              <p className="mt-1 whitespace-pre-wrap">{r.feedback}</p>
            </div>
          ))}
        </div>
      )}

      {children}
    </article>
  )
}
