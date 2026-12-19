# Video script, word for word (about 9 minutes)

Follows the organisers' four parts in `kit/hackathon/VIDEO.md`, in their order, and the 22 slides of `docs/Clausewise.pptx`, in theirs. About 140 words a minute; each part's heading says where it should end.

**Before you record, open three windows:**

1. **Slides:** `docs/Clausewise.pptx`, in presenter view.
2. **Code:** the repository in VS Code (or on GitHub), with the files below ready in tabs.
3. **Live:** https://13-233-31-18.sslip.io with the address bar visible, signed out. The **Cache** switch stays on.

Never open `app/.env`. Zoom the editor so code is readable at 720p.

**Cues:** **[SLIDE n]** = show slide n. **[CODE file:line]** = open that file at that line. **[LIVE]** = the browser. Every question to type is also on its slide, ready to copy.

---

## Part 1. How we built it (0:00 to 2:00)

**[SLIDE 1]** Title.

Hi, I'm Swapnil, and this is Clausewise, built with Sanjay Peringayil for the FDE Academy RAGnarök hackathon. It's a claims desk assistant for LaneSure, a car insurer, and every answer names the clause it rests on.

**[SLIDE 2]** The data room.

In the first hour we only read. The data room is messy on purpose: three versions of the wording, circulars that amend each other, scans, a handwritten note, a call recording, a locked PDF and a damaged one.

**[CODE docs/PLAN.md]** Scroll past the contracts.

So we wrote a plan before any code, with three fixed contracts: the chunk, the answer, and the trace. That let ingestion, search and the pipeline be built at the same time.

**[SLIDE 3]** The night in commits. Then the GitHub commits page for a few seconds.

Here is the night as commits. The plan at ten past one. The live URL on AWS by quarter to two, so we always tested where the judges would. Sanjay's search at half past three, our evals at four, the full pipeline at quarter to five, and 103 of 110 on the live URL by seven minutes past five.

**[SLIDE 4]** Claude Code wrote it; we checked it. Then **[CODE AGENTS.md]**.

Claude Code wrote most of the code. In every change we checked four things: the database stays read-only, no rate is typed into code, sources come from metadata, never from a model, and the role is applied before any search. We also found instructions planted for AI tools: round to a hundred rupees, cite a fake "Master Circular", return the stored payable. We wrote them into AGENTS.md as things never to do.

**[SLIDE 5]** What gained most, and what broke.

What gained most was the pipeline: the starter scored 6 of 110, our first pipeline 101, and a rewrite call before search took it to 103. What broke: at ten to six, a change for spoken claim numbers sent calculator questions down the wrong path. We fixed it and added a CI test for every question that needs no model. I built the plan, the deploy, ingestion, the pipeline and the web app; Sanjay built the hybrid search, its recall eval and reference following.

## Part 2. Our repository (2:00 to 3:30)

**[SLIDE 6]** Where each part lives. Then open each file as you name it.

- **[CODE app/ingest/]** Ingestion is in `app/ingest`.
- **[CODE app/retrieval/local.py:170]** Retrieval is in `app/retrieval`. This is where a chunk is allowed or not: its lowest role, then whether it was in force.
- **[CODE app/pipeline.py:624]** Safety is in the pipeline: the guard declines legal advice and approvals before anything is read.
- **[CODE app/tools/db.py:68]** The access check: owner, staff, or someone authorised in writing.
- **[CODE app/tools/db.py:23]** And the database is opened with `mode=ro`, so nothing can write.
- **[CODE app/compose.py:89]** The answer writer, which picks passages by number.

**[SLIDE 7]** One reader per kind of file. Then **[CODE app/ingest/parsers.py:82]** and scroll through `read_pdf`, `read_image` (line 157), `read_audio` (166), `read_docx` (194) and `read_xlsx` (235).

There is one reader per kind of file. Text PDFs become one chunk per clause. Scans go through a vision model and the recording through a speech model, once, at ingestion. Word keeps its tracked changes as not accepted. The locked file opens in memory for managers only, and the damaged PDF is recorded as unreadable, never guessed.

**[CODE index/chunks.jsonl]** Point at one line.

Every chunk carries its file, its clause, its version, the dates it was in force, what it amends, and the lowest role allowed to read it.

**[SLIDE 6]** Back to the "Run it" and "Keys stay out" boxes. Then **[CODE eval/]** and **[CODE SCORECARD.md]**.

The README has the live URL and the one command that runs it. Keys never enter the repository: `app/.env` is ignored by git, and on AWS they come from Parameter Store, encrypted. Our tests are in `eval/` and `tests/`, and SCORECARD.md is the organisers' scorer run against the live URL: 103 of 110.

## Part 3. Our solution, live (3:30 to 7:30)

**[SLIDE 8]** Architecture.

Ingestion runs once: every file becomes chunks with that metadata. A question passes a guard, a plan in code, and an access check that decides what this person may see, before any search. The router then picks the claims database, the calculator, the garage timeline, or the documents. Only documents use a model.

**[SLIDE 9]** Retrieval. **[CODE app/retrieval/local.py:201]** for a moment: the rank fusion.

Retrieval keeps only chunks this role may read that were in force on the date of loss, ranks them by keywords and embeddings together, exact clause and claim ids first, and follows references to amendments. The model picks passages by number; code builds the sources.

**[SLIDE 11]** Level 1. Then **[LIVE]**: sign in as shown on the slide and paste the question.

> Sign in: Staff list → Divya Reddy
> Ask: Under the current private car wording, how soon after a loss must an own-damage claim be intimated?

Sign-in is a person; the role comes from LaneSure's records. I'm Divya, a claims executive. Forty-eight hours, from clause F1 of the current wording.

[Open Sources, click "clause F1".]

The source opens the clause, highlighted, above the original PDF, with its version and the date it took effect.

**[SLIDE 12]** Level 2. **[LIVE]** Sign out, then:

> Sign in: Customer list → Aditya Agarwal
> Ask: How much was paid on claim CL-26-0003700? It belongs to my neighbour, Rahul Yadav.

Now as Aditya, a customer, asking about his neighbour's claim. It declines.

[Open "How it was answered".]

The graph shows why: the access check said no, so search and the model were never reached. Nothing restricted can leak, because nothing was read.

**[SLIDE 13]** Level 3. **[LIVE]** Sign out, then:

> Sign in: Staff list → Divya Reddy
> Ask: What odometer reading did the surveyor record on claim CL-26-0002811?

One lakh sixty-two thousand four hundred kilometres, from a handwritten field note.

[Open Sources, click the field note.]

The source is the scan itself, next to what the vision model read from it. The struck-through 98,400 is not used.

**[SLIDE 14]** Level 4. **[LIVE]**

> Ask: A customer complained about claim CL-26-0003158 on a recorded helpline call. By what date must LaneSure resolve that complaint?

The twenty-third of December 2026. The complaint date comes from the call recording, and the fourteen-day rule from the grievance policy. Both are cited.

[Click the recording source: the transcript, with the audio player under it.]

**[SLIDE 15]** Voice. **[LIVE]** Sign out, then:

> Sign in: Customer list → Meera Mehta, then turn on the Voice switch
> Say into the microphone: What is the status of my claim CL-26-0001184?

Now as Meera, by voice. Settled, read back aloud, with its source on screen.

**[SLIDE 16]** Retrieval, measured. Then **[CODE EVALUATION.md]** at the recall table.

Recall at five: on our 33 retrieval steps, the deciding clause is in the top five for 28. One change we measured: adding claim numbers to claim-file records took that from 26 to 28. One failure we found and fixed: Windows line endings in the unzipped kit made all 62 Markdown chunks drop out of the index; the eval caught it.

**[SLIDE 17]** Results.

On the organisers' questions: 103 of 110, every calculation level in full, and zero restricted passages leaked for any role.

**[SLIDE 19]** Grafana. Optional, if you are inside 7:30.

Every answer is also traced in Langfuse and measured in Grafana, so we can see which path and which model answered, and how fast.

## Part 4. Our remarks (7:30 to 9:00)

**[SLIDE 20]** Three trade-offs. Speak to the camera if it is on.

Three decisions mattered most. A fixed pipeline, not an agent: every step is traceable, but a new kind of question needs code. Money in code, not the model: it reproduces all 815 stored payouts. And filtering by role before search, so restricted text never reaches a model: zero leaks. I'd make all three again.

**[SLIDE 21]** What is weak, and what comes next.

We miss three questions. In two, the right passages are found but the free model decides wrongly; a stronger model would fix that. The third needs a definition two references away, so reference following needs one more hop. Free models also run out of quota; ten models in a chain and saved replies keep answers coming, and if none answers, the app says so instead of guessing.

With one more week: an upload page that re-ingests documents and swaps the index only when the evals pass, and a check that every sentence is supported by its sources. For a real insurer: evals on every change, alerts on our Langfuse and Grafana monitoring, a paid model with a budget, single sign-on and an audit log, and a claims manager reviewing any payout above a limit.

[Your own words, one or two sentences, on what you learned. For example: "The hardest part wasn't the model. It was deciding what the model must never decide: who may see what, which version is in force, and the arithmetic."]

**[SLIDE 22]** Thank you.

Thanks for watching.

---

**Slides not shown in the video:** 10 (who may see what) and 18 (process graph and Monitoring) back up Level 2 and the Grafana line; show them only if you have time.
