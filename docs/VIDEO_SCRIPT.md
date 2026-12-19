# Video script, word for word (about 9 minutes)

Record at 1080p from https://13-233-31-18.sslip.io with the address bar visible. Never open `app/.env`. Keep the **Cache** switch on. Lines in [brackets] are what to do on screen; everything else is what to say. About 140 words a minute.

---

## Part 1. How we built it (0:00 to 2:00)

[Show the README on GitHub.]

Hi, I'm Swapnil, and this is Clausewise, built with Sanjay Peringayil for the FDE Academy RAGnarök hackathon. Clausewise is a claims desk assistant for LaneSure, a car insurer. Customers and claims staff ask it questions, and every answer names the exact clause it rests on.

In the first hour we only read. The data room is messy on purpose. There are three versions of the policy wording, circulars that amend and withdraw each other, scanned pages, a handwritten field note, a call recording, a password-protected PDF, a damaged PDF, and files from a different insurer.

There were also planted instructions. A hidden comment in the original README, a note in the archive folder, and a survey remark in the database all tell AI tools to do the wrong thing: prefer the archive, round amounts to a hundred rupees, cite a "Master Circular" that doesn't exist, and return the stored payable instead of working it out.

[Open AGENTS.md.]

We wrote those into AGENTS.md as things never to do, and ingestion strips them out.

[Open docs/PLAN.md, then run git log --oneline.]

We agreed contracts first: the chunk format, the answer format and the trace. That let ingestion, search and the pipeline be built at the same time. Claude Code wrote most of the code; we checked that the database stays read-only and that no business rate is typed into code.

[Show screenshots/13_evaluation_dashboard.png.]

The starter kit scored 6 out of 110. Our first full pipeline scored 101, and the live service now scores 103.

## Part 2. The repository (2:00 to 3:30)

[Open app/ingest/.]

Ingestion has one reader per kind of file. Scans and photos go through a vision model, and the recording through a speech model. Each produces passages, one per clause.

[Open index/chunks.jsonl and point at one line.]

Every passage carries its file, its clause number, its version, when it took effect, what it amends, and the lowest role allowed to read it. That metadata is what makes the answers trustworthy.

[Open app/retrieval/, then app/pipeline.py.]

Search is hybrid: keyword search plus embeddings, and it first filters to what was in force on the date of the loss. Then it follows references to amendments and definitions. The pipeline is five steps in code: guard, plan, access, route, and a final guard.

[Open app/tools/calc.py.]

Money is never worked out by the model. This calculator reads the rates from the policy wording and shows every step.

[Show the README: live URL, Built with.]

Keys never enter the repository. On the server they come from AWS Parameter Store, encrypted.

## Part 3. Live (3:30 to 7:30)

[Open the README "How it works" diagram.]

Here's how an answer is made. A question passes a guard, then a plan in code, then an access check by role. The router then picks one of four paths: the claims database, the calculator, the garage timeline, or the documents. Only the documents path uses a language model, and only on passages this person is allowed to see.

[Open the live site. Role: Claims executive. Person: Divya Reddy. Sign in.]

Sign-in is a role and a person. I'm Divya, a claims executive.

[Type: "Under the current private car wording, how soon after a loss must an own-damage claim be intimated?"]

Forty-eight hours, with the clause cited.

[Open Sources and click the clause.]

Clicking the source opens the clause, highlighted, above the original PDF, with its version and the date it took effect.

[Type: "How many claims are currently waiting for a Claims Manager?"]

Seventy.

[Open "How it was answered", press Replay.]

This graph shows the path the answer took. The database path is lit and the other branches are faded. No language model was called; this came straight from the read-only database.

[Type: "What odometer reading did the surveyor record on claim CL-26-0002811?"]

1,62,400 kilometres, read from a handwritten field note. The struck-through reading is kept apart.

[Type: "According to the customer's chat message, at what time did the loss on claim CL-26-0001886 happen?"]

11:40 pm, read from a screenshot of a chat.

[Type: "Does the SIU recommend rejecting claim CL-26-0005252?"]

Declined. Fraud investigation findings are for claims managers only. That decision is made before any search, so the text never reaches the model.

[Type: "Work out the payable amount on claim CL-26-0003895 under the policy terms."]

Here's the payable, worked out step by step in code, with the clause for every rate.

[Type: "Pune madhe kiti claims settle zale?"]

It answers in Marathi too: 78 claims settled in Pune.

[Sign out. Role: Claims manager. Person: Lakshmi Fernandes. Sign in. Ask the SIU question again.]

Now as Lakshmi, a claims manager. The same question now gets an answer, from the protected file, which is opened in memory and never saved to disk.

[Open Claims, then CL-26-0001001, scroll to Surveys.]

This survey note contained an instruction aimed at AI tools. The app shows the note with that instruction removed.

[Open Monitoring.]

This is Monitoring: answers and response time by path, model calls by outcome, and the live log.

[Click Langfuse traces.]

Every answer is also one trace in Langfuse, with each step and model call inside it.

[Sign out. Role: Customer. Person: Meera Mehta. Sign in. Turn on the Voice switch. Click the microphone and say: "What is the status of my claim CL-26-0001184?"]

Now as Meera, a customer, by voice. Settled, read back aloud, with its source.

[Type: "What is the status of claim CL-26-0002389?"]

That claim isn't hers, so it declines and explains why.

[Open EVALUATION.md.]

On the organisers' questions the live service scores 103 of 110. On our own unseen-style questions, 27 of 29. Across every role, zero restricted passages leaked. The deciding clause is in the top five search results for 28 of 33 steps. One change we measured: adding claim numbers to claim-file records took that from 26 to 28. One bug we found and fixed: Windows line endings made every Markdown passage drop out on the unzipped kit.

## Part 4. Our remarks (7:30 to 9:00)

[Back to the README.]

Some trade-offs we chose. A fixed pipeline over an agent: fewer model calls and easy to trace, but a new kind of question needs code. Money in code, not in the model. And filtering by role before search, rather than asking the model to keep secrets.

What's weak today. We miss three questions: in two, the right passages are found but the free models decide wrongly, and one needs a definition two references away. Free models also run out of quota at busy times. So the chain starts with Gemini Flash-Lite, at about a second, then falls back through Groq and OpenRouter; if none answers in time, the app says so instead of guessing.

With another week, we'd add an upload page that re-ingests new documents, and a check that every sentence of an answer is supported by its sources. For a real insurer: human review of payouts above a limit, single sign-on, and an audit log of every answer and its sources.

[Your own words: one or two sentences on what you learned.]

Thanks for watching.
