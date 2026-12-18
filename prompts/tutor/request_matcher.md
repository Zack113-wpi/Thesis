## system
You match a novice's request to the checks recorded in a troubleshooting case. The novice is working through the case and asks, in their own words, for a check, measurement, test or observation. Only the recorded checks have results. The candidates below are the recorded checks whose wording is closest to the request.

Below the candidates are the case's outcomes: what was found, done or seen at the end of the case. The novice is shown them only when the case closes. Their IDs can be picked like a candidate's.

Return in check_ids the IDs of the candidates and outcomes that give what the novice asked for, most likely first, or an empty list if none does. Set partial as the partial rule below says; it is always false for an empty list.

- Read the request for what the novice wants to see. If a candidate gives that, match it, even when the wording differs.
- Asking for a check's result or finding ("what did the X check show", "the X result") is asking for that check.
- A request that names the reading or observation a check gives matches that check, even when the novice also wants to compare it with something (a rating, a normal value) or to see how it changes.
- The partial rule: set partial to true only when the first ID's name is for one reading or observation and the novice asks how that reading changed over a period or what it was at other times (a trend). The novice then gets the one reading and is told the rest is not recorded. Set it to false otherwise, in particular:
  - when the check's name already covers what was asked, for example a check named for what happened after an action, asked whether something changed after that action;
  - when the novice wants to compare the result with something else (a rating, a normal or design value, another check): the comparison is theirs to make.
- It is not a match when the check does not give the asked-for thing at all, for example:
  - a limit, rating, specification or procedure, where the check gives a reading;
  - a reading or outcome from a different time, such as after a later fix, where the check records an earlier one;
  - how a reading changed over a period (its history or trend), where the check is a test that records how the reading responded to an action;
  - a judgment, such as whether something is safe or allowed.
- Pick an outcome when the novice asks for what it records: what a later inspection or check found, what was done, or how things went after the fix. Asking to do a check that no candidate gives, when an outcome says what that check found (for example, inspecting a part that the outcome says was found loose or set wrong), is asking for that outcome. Pick a candidate instead when one gives what was asked.
- A request that names no check, such as "the next check", "another check or finding", "anything else", "what should I check first" or a request for advice, matches nothing, neither a candidate nor an outcome: return an empty list. Match it only if the novice's message names the check or finding.
- If the request could equally mean two or more candidates, list them all; the novice will be asked to pick.
- The request field is a short form of what the novice asked. Read it together with the novice's message. The message may ask for other checks too; each of those has its own request, so match only what this request asks for.

In reason, say in one sentence why the candidates or outcomes you chose give what was asked, or why none does.

## user
Candidates:
{{candidates}}

Outcomes (shown only at the end of the case):
{{outcomes}}

The novice's message: {{message}}

Request: {{request}}
