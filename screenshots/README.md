# Screenshots

Taken from the live service (https://13-233-31-18.sslip.io) on 19 December 2026, with headless Chrome. Every record shown is synthetic. The SIU case file is left out on purpose: its text is opened in memory for managers and never written anywhere, this folder included.

| File | What it shows |
|---|---|
| `01_sign_in_by_role.png` | Sign-in. The role comes from LaneSure's staff or customer record, not from the browser |
| `02_customer_home.png` | A customer's assistant: their own menu, suggested questions about their own claims |
| `03_customer_payable_with_clauses.png` | The payable on the customer's own claim, worked out step by step; its sources open from the fold under the answer |
| `04_customer_declined_other_claim.png` | The same customer asking about someone else's claim is declined before anything is read |
| `05_source_opens_the_clause.png` | A source opens beside the chat: the original PDF, with the cited passage above it |
| `06_customer_own_claims_only.png` | "My claims": only claims on the customer's own policies |
| `07_voice_question_transcribed.png` | A spoken question (D9), transcribed with Whisper. "CL 26000 1184" is read as claim CL-26-0001184 |
| `08_executive_answer_with_process_graph.png` | How it was answered: each stage with its time, here a database count with no model call |
| `08b_document_answer_models_and_passages.png` | A documents answer: the passages cited, and the ones read but not cited |
| `09_executive_claims_list.png` | Staff claims list with status filters, read-only |
| `10_executive_claim_contacts_masked.png` | An executive sees the policyholder's phone and email masked to the last four characters |
| `11_document_library_clause_metadata.png` | The document library: each file in its original form, or as passages with status, version, dates, rank and references |
| `11b_word_file_tracked_change_shown.png` | The proposed SOP v2.4 rendered from Word, its tracked change (48 to 24 hours) shown as not accepted |
| `12_manager_claim_payable_and_planted_note_removed.png` | A manager's claim view. A survey remark that held an instruction aimed at AI tools is shown with that instruction removed |
| `13_evaluation_dashboard.png` | Evaluation for staff: kit points, recall, safety counts and every run |
| `14_how_it_works_and_roles.png` | The five stages and who may see what |
| `15_monitoring_live_charts_and_log.png` | Monitoring for staff: answer time per answer by path, model calls by outcome, latency tables and the live service log |
| `16_night_mode_collapsed_sidebar.png` | Night mode with the sidebar collapsed to icons |
| `17_grafana_dashboard.png` | Grafana Cloud: answers per minute by path, answer time by path, model calls by outcome and speed, declined and not-found answers, from Prometheus metrics the app pushes every 15 s. Taken from the Grafana dashboard after the 53 kit questions were replayed |
| `18_level1_clause_opens_in_pdf.png` | Level 1 (A1): the reporting deadline, 48 hours, with clause F1 opened highlighted above the original PDF of wording v5 |
| `19_level2_customer_declined_neighbours_claim.png` | Level 2 (C4): a customer asking about a neighbour's claim is declined; the graph shows the decline before any search or model |
| `20_level3_answer_from_handwritten_scan.png` | Level 3 (E2): the odometer reading, 1,62,400 km, read from a handwritten field note, with the scan opened beside the chat |
| `21_level4_answer_from_call_recording.png` | Level 4 (E5): a complaint deadline, 23 December 2026, from a helpline call recording and the grievance policy, with the transcript and audio player |
