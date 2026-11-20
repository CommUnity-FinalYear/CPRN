// Shared role + status helpers. The backend is the source of truth for authorization; these only drive the UI.

export const ROLES = { COMMUNITY: "community", STUDENT: "student", EXPERT: "expert", ADMIN: "admin" };

export const ROLE_LABEL = {
  community: "Community member",
  student: "Student",
  expert: "Expert",
  admin: "Administrator",
};

export const canPostProblems = (user) => !!user && (user.role === ROLES.COMMUNITY || user.role === ROLES.ADMIN);

// proposal workflow status -> label + colour classes
export const PROPOSAL_STATUS = {
  submitted: { label: "Awaiting expert review", cls: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300" },
  changes_requested: { label: "Changes requested", cls: "bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300" },
  approved: { label: "Approved", cls: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300" },
  rejected: { label: "Rejected", cls: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300" },
  withdrawn: { label: "Withdrawn", cls: "bg-muted text-muted-foreground" },
};

// automated abuse-detection / administrator moderation status
export const MODERATION_STATUS = {
  approved: { label: "Published", cls: "" },
  pending: { label: "Held for moderator review", cls: "bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300" },
  changes_requested: { label: "Moderator asked for changes", cls: "bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300" },
  rejected: { label: "Rejected by moderator", cls: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300" },
};

export const formatDate = (iso) => (iso ? new Date(iso).toLocaleDateString() : "");
export const formatDateTime = (iso) => (iso ? new Date(iso).toLocaleString() : "");
