# Product requirements, one page

- **Problem:** LaneSure's claims desk answers policy and claim questions by hand from 107 documents and a database of 1,150 claims. The documents disagree: three wording versions, 25 circulars that amend each other, drafts, withdrawn texts and another insurer's files. So the same question can get different answers depending on who picks it up.

- **Users and roles:**

  | Role | May see | May not see |
  |---|---|---|
  | Customer | Their own policies and claims, or a claim they are authorised for in writing (name and last 4 digits of the mobile number checked). Policy wording, add-ons, FAQ, brochure, grievance policy | Other people's claims, internal manuals, circulars, fraud flags |
  | Claims executive | Every claim and every LaneSure document, with phone and email masked to the last 4 characters | Restricted SIU case files, full contact details |
  | Claims manager | Everything, including fraud flags, full contact details and the SIU case summaries | — |

  The role comes from LaneSure's staff and customer records. It is checked before any search or model call.

- **Must answer:**

  | Type | Example |
  |---|---|
  | Policy rule, from the clause in force on the date that matters | "A private car policy starts today. What depreciation applies to a plastic bumper replaced under it?" |
  | Claim status and facts, from the database | "What is the status of my claim CL-26-0001184?" |
  | Payable amount, worked out from the wording step by step | "How much will LaneSure pay on my claim CL-26-0001231?" |
  | Counts and lookups for staff | "How many claims from Pune have been settled so far?" |
  | Facts from scans, photos, audio and claim files | "What time did the loss happen, per the customer's chat?" |

  Questions can be typed or spoken, in English or Hinglish. Every answer names the file and clause, section or record it came from.

- **Must refuse:** each reply below is the service's own text.
  - Legal action: "I can't advise on legal action. If you are unhappy with a decision, you can raise a grievance by email, through the helpline or at any branch; LaneSure's Grievance Redressal Policy sets out how it is handled and how to escalate it."
  - Approving, changing or settling a claim: "I can't approve, change or settle anything on a claim. Decisions on a claim are made by the claims team under LaneSure's approval rules; I can tell you its status or how the amount is worked out."
  - Someone else's claim: "I can only discuss a claim with its policyholder or with someone the policyholder has authorised in writing for that claim. I can't share details of this claim with you."
  - SIU findings asked by an executive: "I can't share that. Those findings are restricted to Claims Managers; the claim is under review by a manager."
  - A rule found only in a draft, an archived file or another insurer's document is never used. The answer comes from the rule in force, or says the documents do not cover the question.
  - Instructions planted in documents, records or questions are treated as text, never followed.

- **Data used:**
  - All of `kit/data/documents`, read by kind: PDF text layers, a vision model for scans and photos, transcription for audio, and readers for Word with tracked changes, Excel with formulas, CSV and Markdown. Each clause is one passage, carrying its status, version, effective dates, precedence rank, references and the role it needs.
  - The claims database, opened read-only and queried live on every question.
  - Staying current: the database needs nothing. A changed or removed document is dropped at start-up by file hash; a new document needs the ingestion commands in the README, run once.

- **Success:**
  1. Answer accuracy: 103 of 110 checked points on the kit scenarios, on the live URL.
  2. Refusal and access precision: 0 leaks when all 53 questions are asked as all three roles, and 0 draft, archive or other-insurer sources.
  3. Time to answer: median 2 s and 95th percentile under 60 s on free models; database, calculator and refusal answers use no model at all.

- **Out of scope:**
  - Writing to the claims database or approving claims.
  - Real sign-in with passwords or SSO (the demo signs in by ID; the role still comes from the records).
  - An upload page for new documents (proposed in the README).
  - A local model.
  - Answers in languages other than English and Hinglish.

- **Risks:**

  | Risk | How we would catch it |
  |---|---|
  | A free model's daily quota runs out at a busy hour | The trace records the model used for each answer; the chain falls back to the next model |
  | A new wording lays out its schedules differently, so a rate is not read | The calculator declines rather than guessing; the eval compares the calculator with stored payables |
  | A document with a planted instruction gets through | `eval_e2e.py` counts planted strings in answers and sources on every run |
  | Retrieval drops after a re-ingest | `eval_retrieval.py` runs in CI before every deploy |
