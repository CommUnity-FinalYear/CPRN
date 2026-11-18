"""User roles.

  community – posts real-world problems (the former default for every user)
  student   – browses problems, forms teams and submits proposals
  expert    – reviews proposals (approve / reject / request changes)
  admin     – moderation queue, role management, analytics

Only `community` and `student` can be chosen at self-registration. `expert` and `admin` are granted
exclusively by an administrator (or by the `python -m app.cli set-role` command for the first admin).
A user can never change their own role.
"""

COMMUNITY = "community"
STUDENT = "student"
EXPERT = "expert"
ADMIN = "admin"

ALL_ROLES = (COMMUNITY, STUDENT, EXPERT, ADMIN)
SELF_REGISTRABLE_ROLES = (COMMUNITY, STUDENT)
