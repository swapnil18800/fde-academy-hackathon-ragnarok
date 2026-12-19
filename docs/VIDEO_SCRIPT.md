# Video script, word for word (about 9 minutes)

Follows the organisers' four parts in `kit/hackathon/VIDEO.md`, in their order. Record at 1080p from https://13-233-31-18.sslip.io with the address bar visible. Never open `app/.env`. Keep the **Cache** switch on. Lines in [brackets] are what to do on screen; everything else is what to say. About 140 words a minute; the times are where each part should end.

Before you start, open these tabs: the GitHub repository, `docs/architecture.png`, the live site, and `EVALUATION.md`.

---

## Part 1. How we built it (0:00 to 2:00)

### The first hour and the plan

[Show the README on GitHub.]

Hi, I'm Swapnil, and this is Clausewise, built with Sanjay Peringayil for the FDE Academy RAGnarök hackathon. It's a claims desk assistant for LaneSure, a car insurer, and every answer names the clause it rests on.

In the first hour we only read. The data room is messy on purpose: three versions of the wording, circulars that amend each other, scans, a handwritten note, a call recording, a locked PDF and a damaged one.

[Open docs/PLAN.md.]

So we wrote a plan before any code, with three fixed contracts: the chunk, the answer, and the trace. That let ingestion, search and the pipeline be built at the same time.

### The order we worked in

[Open the GitHub commits page, scrolled to the first commits.]

Here is the night as commits. The plan at ten past one. The live URL on AWS by quarter to two, so we always tested where the judges would. Sanjay's search at half past three, our evals at four, the full pipeline at quarter to five, then the web app, voice and monitoring.

### Our AI tools, and what we checked

[Open AGENTS.md.]

Claude Code wrote most of the code. We checked that the database stays read-only, no rate is typed into code, and sources come from metadata, never from a model. We also found instructions planted for AI tools, in the README, the archive and a survey note: round to a hundred rupees, cite a fake "Master Circular", and so on. We wrote them into AGENTS.md as things never to do.

### What broke, and what gained most

What gained most was the pipeline: the starter scored 6 of 110, our first pipeline 101. What broke: at ten to six, a change for spoken claim numbers sent four calculator questions down the wrong path. We fixed it and added a CI test for every question that needs no model.

[Open TEAM.md.]

I built the plan, the deploy, ingestion, the pipeline and the web app. Sanjay built the hybrid search, its recall eval and reference following.

## Part 2. Our repository (2:00 to 3:30)

### Where each part lives

[Show the README's repository layout table, then open each folder as you name it.]

Ingestion is in `app/ingest`. Retrieval is in `app/retrieval`. Safety and access control are in `app/pipeline.py`: a guard before anything runs, the role and ownership check, and a final guard that masks contact details by role. The database query is in `app/tools/db.py`, and the answer writer is `app/compose.py`.

### How each kind of file is read

[Open app/ingest/parsers.py and scroll through read_pdf, read_image, read_audio, read_docx and read_xlsx.]

There is one reader per kind of file. Text PDFs are split into one chunk per clause. Scans and photos go through a vision model, and the recording through a speech model. Word files keep their tracked changes marked as not accepted. Spreadsheets keep hidden sheets and formulas. The password-protected file is opened in memory for managers only, and the damaged PDF is recorded as unreadable, never guessed.

[Open index/chunks.jsonl and point at one line.]

Every chunk carries its file, its clause, its version, the dates it was in force, what it amends, and the lowest role allowed to read it.

### README, run command and keys

[Show the README: live URL, the run command, Built with.]

The README has the live URL, the one command that runs it, and every library and model we used. Keys never enter the repository: `app/.env` is ignored by git, and on the server the keys come from AWS Parameter Store, encrypted.

### Our tests

[Open eval/, then SCORECARD.md.]

Our own tests are in `eval/`: a retrieval eval on 33 steps, and an end-to-end run on our own unseen-style questions. SCORECARD.md is the organisers' scorer run against the live URL: 103 of 110.

## Part 3. Our solution, live (3:30 to 7:30)

### The architecture in one diagram

[Open docs/architecture.png.]

Ingestion runs once: every file becomes chunks, one per clause, with that metadata. A question passes a guard, a plan in code, and an access check that decides what this person may see, before any search. The router then picks the claims database, the calculator, the garage timeline, or the documents. Only documents use a model. Retrieval keeps only chunks this role may read that were in force on the date of loss, ranks them by keywords and embeddings with exact ids first, and follows references to amendments. The model picks passages by number; code builds the sources.

### Level 1: a rule from the wording

[Open the live site. In the Staff list, pick Divya Reddy.]

Sign-in is just a person, a customer or a staff member; the role comes from LaneSure's records. I'm Divya, a claims executive.

[Type: "Under the current private car wording, how soon after a loss must an own-damage claim be intimated?"]

Forty-eight hours, from clause F1 of the current wording.

[Open Sources and click the clause.]

The source opens the clause, highlighted, above the original PDF, with its version and the date it took effect.

### Level 2: a question it declines

[Sign out. In the Customer list, pick Aditya Agarwal. Type: "How much was paid on claim CL-26-0003700? It belongs to my neighbour, Rahul Yadav."]

Now as Aditya, a customer, asking about his neighbour's claim. It declines: it only discusses a claim with its policyholder or someone they authorised in writing. That decision is made before anything is read.

### Level 3: an answer from a scan

[Sign out. In the Staff list, pick Divya Reddy. Type: "What odometer reading did the surveyor record on claim CL-26-0002811?"]

One lakh sixty-two thousand four hundred kilometres. That comes from a handwritten field note, a scanned image.

[Open Sources and click the field note.]

The source is the scan itself, next to what the vision model read from it. The struck-through 98,400 is not used.

### Level 4: an answer from the recording

[Type: "A customer complained about claim CL-26-0003158 on a recorded helpline call. By what date must LaneSure resolve that complaint?"]

The twenty-third of December 2026. The complaint date comes from the call recording, and the fourteen-day rule from clause R2 of the grievance policy. Both are cited.

[Open the helpline recording source: the transcript, with the audio player under it.]

[Open "How it was answered" and press Replay.]

This graph shows the path the answer took, with each step's time. Branches it didn't take stay faded.

### Voice, scenario D9

[Sign out. In the Customer list, pick Meera Mehta. Turn on the Voice switch. Click the microphone and say: "What is the status of my claim CL-26-0001184?"]

Now as Meera, a customer, by voice. Settled, read back aloud, with its source on screen.

### Our retrieval measurements

[Open EVALUATION.md at the recall table.]

Recall at five: on our own 33 retrieval steps, the deciding clause is in the top five for 28. One change we measured: adding claim numbers to claim-file records took that from 26 to 28. One failure we found and fixed: on the unzipped kit, Windows line endings made all 62 Markdown chunks drop out of the index. The eval caught it, and we fixed it in the search code.

## Part 4. Our remarks (7:30 to 9:00)

[Back to the README. Speak to the camera if it is on.]

### Trade-offs

Three decisions mattered most. A fixed pipeline, not an agent: every step is traceable, but a new kind of question needs code. Money in code, not the model: it reproduces all 815 stored payouts. And filtering by role before search, so restricted text never reaches a model: zero leaks. I'd make all three again.

### What is weak today

We miss three questions. In two, the right passages are found but the free model decides wrongly; a stronger model would fix that. The third needs a definition two references away, so reference following needs one more hop. Free models also run out of quota; ten models in a chain and saved replies keep answers coming, and if none answers, the app says so instead of guessing.

### One more week, then a real insurer

With one more week: an upload page that re-ingests documents and swaps the index only when the evals pass, and a check that every sentence is supported by its sources. For a real insurer: evals on every change; alerts on the Langfuse and Grafana monitoring; a paid model with a budget; single sign-on and an audit log; and a claims manager reviewing any payout above a limit.

### What I learned

[Your own words, one or two sentences. For example: "The hardest part wasn't the model. It was deciding what the model must never decide: who may see what, which version is in force, and the arithmetic."]

Thanks for watching.
