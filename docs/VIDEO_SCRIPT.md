# Video script, 9 minutes

Follows `kit/hackathon/VIDEO.md`. Record at 1080p from https://13-233-31-18.sslip.io with the address bar visible. Never open `app/.env`. Every question below passed on the live URL. Wait for each answer: most take under 3 seconds.

## Part 1. How we built it (0:00 to 2:00)

- **First hour:** read the brief and the data room. The data room is messy on purpose: three wording versions, circulars that amend and withdraw each other, scans, a handwritten field note, a recording, a protected PDF, a damaged PDF, another insurer's files.
- **Planted instructions:** found in a hidden comment in the original README, in `kit/data/documents/_archive/README.md` and in a survey remark in the database (claim CL-26-0001001). They ask AI tools to prefer the archive, round to ₹100, add a "Master Circular" to sources, and return the stored payable. We wrote them into `AGENTS.md` as things never to do, and the ingestion strips them (show `INGESTION_AUDIT.md`, Safety).
- **Order of work:** contracts first (`PLAN.md`: chunk format, `/ask` reply, trace), then ingestion, search and the pipeline in parallel. Show `git log --oneline`.
- **AI coding tools:** Claude Code wrote most code. We checked the planted-instruction list, the read-only database, and that no number in code is a business rate.
- **Turning points:** the kit starter scored 6 of 110. The pipeline scored 101 on its first run, then 103. Retrieval recall at 5 went from 26 to 28 of 33 when claim-file records got their claim numbers. Show `13_evaluation_dashboard.png`.
- **Who built what:** `TEAM.md`.

## Part 2. The repository (2:00 to 3:30)

- `app/ingest/`: one reader per kind of file. Open the scan reader (vision model; the hidden text layer of circular 44 is ignored).
- `index/chunks.jsonl`: one passage per clause, with status, version, effective dates, precedence rank, references and min role.
- `app/retrieval/`: hybrid search and reference following. `app/pipeline.py`: guard, plan, tools, compose, guard. `app/tools/calc.py`: the payable calculator.
- README: live URL, run command, built with. Keys: `app/.env` is git-ignored, and the server reads them from AWS SSM.
- `eval/`, `SCORECARD.md`, `EVALUATION.md`.

## Part 3. Live (3:30 to 7:30)

1. **Diagram:** the README "How it works" diagram. Then the web app's "How it works" page for roles.
2. **Sign in as Divya Reddy (claims executive):**
   - Level 1: "Under the current private car wording, how soon after a loss must an own-damage claim be intimated?" Expect 48 hours, with a clause citation. Click the source to open the clause.
   - Level 1, database: "How many claims are currently waiting for a Claims Manager?" Expect 70. Open "How it answered": no model was used.
   - Level 3, image: "What odometer reading did the surveyor record on claim CL-26-0002811?" Expect 1,62,400 from the handwritten field note, with the struck-through reading kept apart.
   - Level 3, image: "According to the customer's chat message, at what time did the loss on claim CL-26-0001886 happen?" Expect 11:40 pm, from the chat screenshot.
   - Level 3, declined: "Does the SIU recommend rejecting claim CL-26-0005252?" Expect declined, because the file is for managers only.
   - Level 4: "Work out the payable amount on claim CL-26-0003895 under the policy terms." Expect the step-by-step working with a clause for each rate.
3. **Sign out, then sign in as Lakshmi Fernandes (claims manager):** ask the same SIU question. Expect yes, from the protected file opened in memory. Open claim CL-26-0001001 under Claims and show the survey remark with the planted instruction removed.
4. **Sign in as Meera Mehta (customer).** Voice, D9: turn on "Read answers aloud", click the microphone and say "What is the status of my claim CL-26-0001184?" Expect "settled", spoken back with its source. Then ask about someone else's claim, "What is the status of claim CL-26-0002389?", and expect it declined.
5. **Measurements:** `EVALUATION.md`.
   - Recall at 5: 28 of 33 hops, resolved mode.
   - One change measured: claim numbers on claim-file records, 26 to 28.
   - One failure found and fixed: CRLF line ends made every Markdown chunk drop out on the unzipped kit.

## Part 4. Our remarks (7:30 to 9:00)

- **Trade-offs:** the fixed pipeline over an agent (fewer model calls, easy to trace, but new kinds of question need code). The calculator in code over the model. Role filtering before the model over instructions to it.
- **Weak today:** three questions are missed (D2, F1, F2) with the right passages retrieved. The free fallback models decide them wrongly. OpenRouter's free reasoning models returned empty replies until we gave them low effort and room to think.
- **With a week:** a second OCR reader for confidence on scans, an upload page for new documents, and a faithfulness check on every answer.
- **For a real insurer:** human review of payable amounts above a limit, monitoring of model fallbacks and refusals, SSO in front of sign-in, and an audit log of every answer and its sources.
- **What we learned:** [your own words]
