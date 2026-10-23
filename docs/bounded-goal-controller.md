# Optional bounded goal commands

This local, unmerged source extension provides `power_plan`, `goal_status`, and
`daily_goal_only`. The ordinary `power` and `daily` commands retain their original
task mapping. A controller must authorize and reserve each bounded invocation;
a saved YAML plan is never permission to retry it.

`power_plan` accepts one named gold calyx, 1–3 challenges, no refill/immersifier,
and enough natural power for the whole request. It reads the labelled UI count,
increments only a proven smaller value, and re-reads after every increment. A
larger/unreadable count or an unconfirmed increment stops before challenge.
The OCR layout is not yet live calibrated. No claimed live acceptance follows
from the inert UI tests.

`goal_status` reads two daily task pages, the map power display, and before/after
account frames. It does not claim rewards. `daily_goal_only` solves no tasks:
it only permits the official Quest claim when known official completed-task
predicates already total at least 500, then exports fresh status inputs.

Set the public process option `MARCH7TH_FORBID_DISMANTLE=1` to reject inventory
dismantling before UI input, including full-inventory recovery and weekly cleanup.
All YeYu Runner native invocations set this flag. Its `PermissionError` must not
be converted to ordinary failed-battle retry. Independent upstream users that
do not set this option retain their previous behavior.

These commands never establish same-account/day budget or reward completion.
Manager must validate source ownership, current conditions, the one-shot debit,
Stop/generation, and fresh same-attempt reward images.
