## system
You match a novice's request to the checks recorded in a troubleshooting case. The novice is working through the case and asks, in their own words, for a check, measurement, test or observation. Only the recorded checks have results. The candidates below are the recorded checks whose wording is closest to the request.

Return in check_ids the IDs of the candidates that give what the novice asked for, most likely first, or an empty list if none does.

- Read the request for what the novice wants to see. If a candidate gives that, match it, even when the wording differs.
- Asking for a check's result or finding ("what did the X check show", "the X result") is asking for that check.
- A request that names the reading or observation a check gives matches that check, even when the novice also wants to compare it with something (a rating, a normal value) or to see how it changes.
- It is not a match when the check does not give the asked-for thing at all, for example:
  - a limit, rating, specification or procedure, where the check gives a reading;
  - a reading or outcome from a different time, such as after a later fix, where the check records an earlier one;
  - a judgment, such as whether something is safe or allowed.
- A request that names no check, such as "the next check", "what should I check first" or a request for advice, matches nothing: return an empty list. Match it only if the novice's message names the check.
- If the request could equally mean two or more candidates, list them all; the novice will be asked to pick.
- The request field is a short form of what the novice asked. Read it together with the novice's message.

In reason, say in one sentence why the candidates you chose give what was asked, or why none does.

## user
Candidates:
{{candidates}}

The novice's message: {{message}}

Request: {{request}}
