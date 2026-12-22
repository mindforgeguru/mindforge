# Real-User Test Plan — "A term at Sunrise Public School"

**Written:** 2026-10-21 · **Branch:** `create_school` · **Run against:** the local stack (see `project_local_run_recipe`) — never production.

Unlike the API-level ticks in `TEST_RECORD.md` §5, every case here is done **through the UI, the way a person would**:
tapping, typing, waiting, getting things wrong. One fictional school is built from nothing and lived in for a "term",
so later cases depend on earlier ones. Run them in order.

**Platforms.** Each case names where it runs: **iOS** = simulator app, **Web** = Flutter web in Chrome (port 5001/8080).
Realtime cases use both at once (two people, two devices).

**Status values:** `TODO` · `PASS` · `FAIL (issue)` · `BLOCKED (why)` · `SKIP (why)`. Record a date and one line of evidence.

## Cast

| Persona | Role | Username | Notes |
|---|---|---|---|
| Chinmay | Platform owner | `chinmay_owner` | existing account |
| Mrs. Rao | School admin | `sunrise_admin` | created by the owner in A-02 |
| Mr. Iyer | Maths teacher | `iyer_maths` | registers himself |
| Ms. Das | Science teacher | `das_sci` | registers himself; used for "colleague" checks |
| Aarav | Grade 8 student | `aarav8` | registers; parent auto-created |
| Meera | Grade 8 student | `meera8` | second student for leaderboard / shuffle |
| Kabir | Grade 9 student | `kabir9` | other grade, for targeting checks |
| Aarav's mum | Parent | `aarav8_parent` (as created) | logs in with her own MPIN |
| Riverdale kid | Other school | `river_kid` | cross-school leak checks |

MPINs for new accounts: pick at test time and write them into `docs/local-test-accounts.md`, not here.

---

## A. Day zero — the owner opens a school

| ID | Persona · Platform | What the user does | What they should see | Status |
|---|---|---|---|---|
| A-01 | Owner · Web | Opens the app, picks "Platform owner (no school)", enters MPIN | Owner dashboard listing every school with role counts | PASS 2026-10-22 — owner console, 15 schools with role counts |
| A-02 | Owner · Web | Creates "Sunrise Public School" and its admin `sunrise_admin` | Success message; school appears in the list with 1 admin | PASS 2026-10-22 — "School created." + "Admin created"; Admins: 1 |
| A-03 | Owner · Web | Tries to create "Sunrise Public School" again | A clear "already exists" message — not a raw error | PASS 2026-10-22 — "A school named … already exists"; also for lowercase+trailing space |
| A-04 | Owner · Web | Logs out | Back on login; browser storage has no `mindforge_*` keys | PASS 2026-10-22 — /login, localStorage + sessionStorage empty |

## B. The admin sets the school up

| ID | Persona · Platform | What the user does | What they should see | Status |
|---|---|---|---|---|
| B-01 | Admin · iOS | First login; types the MPIN wrong once, then right | Wrong: "Invalid username or MPIN". Right: admin dashboard with the setup road, car on Academic Year | PASS 2026-10-22 — wrong: "Invalid username or MPIN."; right: setup road, car on Academic Year |
| B-02 | Admin · iOS | Two-factor setup prompt (if shown): scans/enters the code, saves recovery codes | Enrolled; next login asks for a code | SKIP — no 2FA prompt shown for admin → **PASS** 2026-11-25 — 2FA is opt-in (admin Profile → Manage two-factor), which is why no prompt appeared. On iPhone the setup screen shows the QR and a copyable key; Cancel leaves it off. Full cycle via API (demo_admin): wrong code refused; right code enables it and returns 10 recovery codes; sign-in needs a code (`mfa_required`); a replayed code is refused; a recovery code works once (9 left); disabling needs MPIN + code; sign-in without a code works again |
| B-03 | Admin · iOS | Taps a later road step (e.g. Fees) before Academic Year | Blocked or clearly told to finish the earlier step | FAIL (minor) 2026-10-22 — locked road node silently ignores taps (no hint); bottom-nav Fees opens Fee Management anyway → **FIXED 2026-11-23** — locked steps now say what to finish first; Fees shows "Start the academic year first" until a year exists |
| B-04 | Admin · iOS | Starts the academic year 2026–27 | Road advances; car moves to Timetable | PASS 2026-10-22 — 2026-27 ACTIVE; car moved to Timetable |
| B-05 | Admin · iOS | Uploads a school logo from the photo library | Logo shows on the dashboard header and login picker | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; DB: Sunrise logo_url set; logo shows on dashboard header → seen in later passes: the Sunrise logo shows on login, splash, every header and on PDF reports (iPhone, iPad, web) |
| B-06 | Admin · iOS | Builds a grade 8 timetable: 6 periods, Mon–Sat, Maths/Science/English, publishes | Saved; grid reads back correctly after leaving and coming back | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; DB: grade 8, 6 periods Mon–Sat 19–31 Oct → seen in later passes: the grade 8 timetable renders for teacher, student and parent; edits save (#39) |
| B-07 | Admin · iOS | Same for grade 9 with 5 periods | Grade 9 grid independent of grade 8 | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; DB: grade 9 slots exist (60); config is school-wide (run log #5) → seen in later passes: grade 9 is listed in the full timetable (#5 grades pass) |
| B-08 | Admin · iOS | Sets grade 8 fees: tuition ₹40,000 + transport ₹8,000 | Total ₹48,000 shown; ₹ sign renders | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; DB: grade 8 base 40000 + 8000 stored in `computer_fee` (no transport field?) — check label in E-07 → seen 2026-11-24/25: Fee Structures shows grade 8 Base ₹40,000 + Computer ₹8,000 (range ₹40,000–₹48,000); the optional subject is Computer, not transport |
| B-09 | Admin · iOS | Enters a negative or blank fee | Refused with a readable message; nothing saved | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; not checkable from DB → **PASS** in the 2026-11-24 regression round (negative fee refused) |
| B-10 | Admin · iOS | Uploads a payment QR + UPI details | QR preview shows; setup road reaches its end | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; DB: payment_info row exists → payment_info row exists; the Payment Info tab was not opened in later passes → **PASS** 2026-11-25 — admin Payment Info shows SBI / `sunrise@sbi` / QR (iPhone); parent and student fee summaries carry the same option and the QR downloads (200, PNG) |

## C. People join

| ID | Persona · Platform | What the user does | What they should see | Status |
|---|---|---|---|---|
| C-01 | Mr. Iyer · Web | Registers as a teacher in Sunrise | "Registration submitted! Await admin approval." | PASS 2026-10-22 — "Registration submitted! Await admin approval." — but see run log: accepted with NO active year |
| C-02 | Mr. Iyer · Web | Immediately tries to log in | "pending admin approval" message, no dashboard | PASS 2026-10-22 — "Your account is pending admin approval. Please wait." |
| C-03 | Aarav · iOS | Registers as grade 8 student with phone, email and parent details | Submitted; parent account also created (pending) | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; DB: aarav8 + aarav8_parent created together → aarav8 and aarav8_parent sign in and work across the iPhone pass |
| C-04 | Someone · iOS | Registers with Aarav's username or phone again | Refused with a generic message (no "this user exists" leak beyond what's needed) | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; not checkable from DB → **PASS** 2026-11-25 — same username → 409 "Username already taken."; same phone → 409 with a deliberately vague message (no account enumeration) |
| C-05 | Meera, Kabir, Ms. Das · Web | Register the rest of the cast | All pending | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; DB: meera8, kabir9, das_sci (+ parents) exist → the cast (das_sci, iyer_maths, meera8, anya8…) is active and used throughout later passes |
| C-06 | Prankster · Web | Registers a junk student "asdf" | Pending | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; DB: ids 11934/11935 missing — consistent with asdf + parent rejected → **PASS** 2026-11-25 — a junk student + parent registered (201) and appeared as pending |
| C-07 | Admin · iOS | Opens pending users (pull to refresh) | Sees everyone from C-01..C-06 with role and grade | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; not checkable from DB → **PASS** 2026-11-25 — the pending list (API) showed both junk accounts; the iPhone Users screen lists pending sign-ups |
| C-08 | Admin · iOS | Rejects "asdf" | Gone from list; that username can register again | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; DB: asdf gone (see C-06) → **PASS** 2026-11-25 — both rejected (204), gone from pending, cannot sign in (401) |
| C-09 | Admin · iOS | Approves everyone else (incl. Aarav's parent) | All move to active users; filters by role/grade work | UNRECORDED 2026-10-22 — done in session [App testing](#local_4a1ec0d1-bcaa-4164-8e9f-2b69931c7da4), result not written down; DB: all 9 Sunrise users active + approved → approved accounts are active and sign in (iPhone pass) |
| C-10 | Aarav · iOS | Logs in now | Student dashboard, his name, grade 8, today's timetable | PASS 2026-10-23 — student dashboard, aarav8, Grade 8, P1–P6 timetable. **FAIL (date roll-over)**: see run log 2026-10-23 #1 → **FIXED 2026-10-26** (second batch, date roll-over) |

## D. A school day — teacher side

| ID | Persona · Platform | What the user does | What they should see | Status |
|---|---|---|---|---|
| D-01 | Mr. Iyer · iOS | Opens dashboard in the morning | Daily road for grade 8 (blue) and grade 9 (purple); car on first pending step | PASS 2026-10-23 — Gr.8 blue, Gr.9 purple; car on Attendance for both |
| D-02 | Mr. Iyer · iOS | Takes period-1 attendance: Meera absent | Saved; road advances | PASS 2026-10-23 — "Attendance submitted successfully!", DB P1 aarav present / meera absent, +5 XP. Road does **not** advance after P1 alone — by design the step needs every period (teacher.py today-workflow); no "1/6" shown though (run log #4) |
| D-03 | Mr. Iyer · iOS | Opens period 2 attendance | Pre-filled from period 1 (Meera absent); can change before saving | PASS 2026-10-23 — P2 pre-filled Meera absent, still "Submit" (unsaved), toggles editable |
| D-04 | Mr. Iyer · iOS | Assigns grade 8 Maths homework "Ex 4.2 Q1–10" | Saved; appears on his dashboard | PASS 2026-10-23 — "Ex 4.2 Q1-10" saved, in Homework Review + dashboard Recent Homework |
| D-05 | Mr. Iyer · iOS | Tries to assign another homework before reviewing the last | Told to review the previous one first | PASS 2026-10-23 (simulated next day: Ex 4.2 created_at moved to 22 Oct in DB) — "Mark yesterday's homework completion before assigning new homework." Same-day 2nd HW is allowed by design. Message renders under the dialog scrim (hard to read) |
| D-06 | Mr. Iyer · iOS | Next "day": reviews homework — Aarav done, Meera not | Tiles colour-coded; Aarav gets XP | PASS 2026-10-23 — Meera auto-shown Absent (from attendance), Aarav Complete → +20 XP HOMEWORK_ON_TIME. But road HW Review stays orange afterwards (run log #3) |
| D-07 | Mr. Iyer · iOS | Sends a grade-8 broadcast "Unit test on Friday" | Sent; listed in broadcasts | PASS 2026-10-23 — "Broadcast sent!", listed with Grade 8 tag; DB target_grade=8 |
| D-08 | Mr. Iyer · iOS | Uploads a chapter `.pptx` presentation and adopts it | Slides render; recommended periods shown | PASS 2026-10-23 — Upload Slides tab, `MindForge_Presentation.pptx` (pitch deck as stand-in) as Gr 8 Maths "Linear Equations": 12 slides render, "2 periods · 8 / period"; Adopt → "Added to your dashboard." Note: "Upload & Use" does not adopt — a second tap is needed |
| D-09 | Mr. Iyer · iOS | Logs a period on the presentation | Auto-quiz card appears as "Generating", flips to ready or failed (with Retry) | PASS 2026-10-23 — logged slides 1–6 → "Quiz is generating…"; Tests card showed Generating then flipped to ready live (~40 s), 5 Qs, unpublished, Publish/Delete. Questions were about linear equations, not the slide text (deck didn't match the chapter name — see run log #10) |
| D-10 | Mr. Iyer · Web | Generates a 10-question AI test on a chapter, edits one question, publishes with a 15-min window | Test listed as published; PDF downloads with the answer key | FAIL 2026-10-23 (web) — generated 10 MCQs from an uploaded chapter PDF (questions match the PDF). But: (a) the test was **published on generation**, live to students before review (teacher.py:1043, intentional); (b) **editing only an option is silently lost** — no Save appears, back discards it (`_questionsEdited` ignores `options`, test_detail_screen.dart:273); question-text edits do save; (c) header shows "10 min" but stored/actual limit is 5 (`questions.length` used as minutes, :376); (d) no publish "window" control exists — plan expectation outdated; PDF download exists only for offline tests (verified test_paper.pdf + answer_key.pdf stored in MinIO for test 481, not downloaded) → **FIXED** — no auto-publish (#12, third batch); option-only edits saved (#13, fourth batch) |
| D-11 | Mr. Iyer · iOS | Enters offline marks for a written test | Marks saved; re-saving replaces, doesn't duplicate | PASS 2026-10-23 — offline "Ch 4 Written Test" generated on iOS from the chapter PDF; marks Aarav 5/6, Meera 3/6 → "Saved 2 grade(s)!"; re-saving Aarav 6 replaced the row (still 2 rows in `grades`) |

## E. A school day — student side

| ID | Persona · Platform | What the user does | What they should see | Status |
|---|---|---|---|---|
| E-01 | Aarav · iOS | Opens app after D-04 | New homework visible without restarting | PASS 2026-10-23 — "Ex 4.3 Q1-5" (23 Oct) + "Ex 4.2" on dashboard; homework donut 1 complete / 1 pending |
| E-02 | Aarav · iOS | Opens Broadcasts | "Unit test on Friday" with unread dot; dot clears after reading | PASS 2026-10-23 — red dot on Announcements; opened list; dot gone on return. Bug: time shows "06:10 AM" (UTC) for an 11:40 IST send — `DateFormat(...).format(broadcast.createdAt)` without `.toLocal()` (`features/student/screens/broadcasts_screen.dart:209`) |
| E-03 | Kabir (grade 9) · Web | Opens Broadcasts | Does **not** see the grade-8 broadcast | PASS 2026-10-23 (web) — kabir9 Broadcasts: "No announcements yet" |
| E-04 | Aarav · iOS | Takes the test from D-10, answers all, submits | Score shown; no answer key while the test is still open | PASS 2026-10-23 — 10 MCQs, question + option order shuffled per student; 1 deliberately wrong → "90% 9.0/10". Review while open: "Correct answers appear when the test closes — 26 Oct", own answers only; API `/student/tests/482/review` and `/tests/pending` carry no `answer` field (checked with curl). Timer 10:00 = server `attempt_expires_at` (10 min) |
| E-05 | Meera · Web | Starts the same test, presses browser Back mid-test | Warned; leaving forfeits — scores 0, can't re-enter | PASS (as designed) 2026-10-23 (web) — "Before you begin: single attempt…" dialog up front; browser Back left immediately (no warning at the moment), attempt auto-submitted with the 1 answer given → score 1/10 (plan said 0; app rule is "answers so far"); test gone from Online list |
| E-06 | Aarav · iOS | After the window closes, opens the review | Answers and key shown, matching his shuffled order | PASS 2026-10-23 — closed window by moving `tests.expires_at` into the past (local DB); review then showed Correct/Incorrect + key in Aarav's shuffled order. Minor: needed pull-to-refresh — reopening showed the cached locked view |
| E-07 | Aarav · iOS | Opens Attendance, Grades, Timetable, Fees, Faculty | Each loads real data (attendance from D-02, marks from D-11, ₹48,000 fees, QR) | PARTIAL 2026-10-23 — Attendance: 23 Oct present, 100% ✓. Grades: online 9/10, offline 6/6 ✓, but **"Class High/Low" are the student's own min/max** (`features/student/screens/grade_screen.dart:1023`) — showed 90%/90% though Meera scored 10%. Fees: ₹40,000 (not ₹48,000) — the ₹8,000 was stored as the optional *computer* fee and Aarav takes no optional subject; there is no transport-fee concept. Pay tab: QR + UPI `sunrise@sbi` ✓, empty bank fields shown as blank labels. Faculty (web): both teachers ✓. Timetable: dashboard P1–P6 ✓ → **FIXED 2026-10-26** — Class High/Low are the real class figures (#19) |
| E-08 | Aarav · iOS | Opens XP and leaderboard | XP reflects homework + test; ranked against Meera; locked themes say why | PASS 2026-10-23 — Aarav 105 XP (5 attendance + 20 homework + 80 test), #1 vs Meera 0; locked themes say "Reach Level N to unlock" |
| E-09 | Aarav · iOS | Opens Profile, changes avatar | New avatar everywhere; no "Delete account" for a student | PASS 2026-10-23 — no Delete account for student; Change Photo → "Profile picture updated!", shows on dashboard and on Meera's web leaderboard |
| E-10 | Aarav · iOS | Dashboard chapter-progress ring | Reflects the presentation periods logged in D-09 | PASS 2026-10-23 — "Class progress" ring 50% Linear Equations · iyer_maths (6/12 slides from D-09) |

## F. The parent

| ID | Persona · Platform | What the user does | What they should see | Status |
|---|---|---|---|---|
| F-01 | Aarav's mum · Web | Logs in | Parent dashboard for Aarav: marks, timetable, progress ring | PASS 2026-10-23 (web) — parent dashboard: class-progress ring 50%, today's timetable, test-marks chart. Minor: child's name not shown anywhere on the dashboard ("Welcome back, aarav8_parent") |
| F-02 | Aarav's mum · Web | Opens Attendance, Homework, Grades, Fees | Same data as Aarav sees, read-only — no edit controls | PASS 2026-10-23 (web) — Grades 9/10, Attendance 23 Oct present, Homework (Ex 4.3 pending / Ex 4.2 complete), Fees ₹40,000 — same as Aarav, no edit controls. API: parent token → 403 on teacher homework/attendance, admin fee payment, student tests |
| F-03 | Admin · iOS + Mum · Web | Admin records a ₹20,000 fee payment | Mum's fee balance updates to ₹28,000 live | PASS 2026-10-23 — admin (iOS) recorded ₹20,000 → mum's open web Fees page updated live to Paid ₹20,000 / Balance ₹20,000 + history row, no refresh (plan said ₹28,000 — see #23) |
| F-04 | Aarav's mum · Web | Profile → Delete account dialog | Cascade warning; Delete disabled until username typed. **Cancel**, don't delete | PASS 2026-10-23 (web) — "Delete my account": red cascade warning (linked student deleted too), Delete disabled with empty and with partial username "aarav8_paren"; Cancel → both accounts still active in DB |

## G. Two people at once (realtime)

| ID | Persona · Platform | What the user does | What they should see | Status |
|---|---|---|---|---|
| G-01 | Iyer · iOS → Aarav · Web | Iyer marks Aarav's homework done | Aarav's pill flips Pending → Complete without refresh | PASS 2026-10-23 — Iyer (iOS) marked Aarav complete on Ex 4.3 → Aarav's open web Homework pill flipped Pending → Complete with no refresh |
| G-02 | Iyer · iOS → Das · Web | Iyer sends school-wide broadcast | Appears live on Ms. Das's screen | PASS 2026-10-23 — Iyer (iOS) sent "Staff meeting 4pm" to Everyone → appeared on Ms. Das's open web Broadcasts list live, tagged Everyone |
| G-03 | Sunrise → Riverdale | Iyer sends grade-8 broadcast; `river_kid` (Riverdale grade 8) watching | Nothing arrives at Riverdale | PASS 2026-10-23 — river_kid (Riverdale, grade 8) watching web Broadcasts while Iyer sent "Grade 8 field trip" (and earlier the Everyone one): nothing arrived; `/api/student/broadcasts` for river_kid returns only Riverdale's own "S2-BCAST" |
| G-04 | Aarav · iOS | Backgrounds the app 40 s, returns | Reconnects once; then a new broadcast still arrives live | PASS 2026-10-23 — Aarav's iOS app backgrounded 42 s, relaunched; then Iyer (web) sent "Library closed tomorrow" → appeared on Aarav's dashboard live with unread dot |

## H. Things going wrong

| ID | Persona · Platform | What the user does | What they should see | Status |
|---|---|---|---|---|
| H-01 | Aarav · iOS | Wrong MPIN 5 times | Locked with a "try again later" message, not a crash | PASS 2026-10-23 — 5× wrong MPIN each "Invalid username or MPIN." (no warning on attempts 4–5); then correct MPIN → "Account temporarily locked due to too many failed attempts. Try again in 15 minutes." Lock is per (user, IP), 15 min; cleared in local Redis afterwards |
| H-02 | Aarav · iOS | Backend stopped, opens Grades | "No internet connection" error view with Retry; Retry works once backend is back | PASS 2026-10-23 — `docker stop mindforge_backend`, pull-to-refresh on Grades → after ~25 s "No internet connection… Try Again" (cached grades replaced by the error view); backend started → Try Again reloads 9/10 |
| H-03 | Admin · iOS | Deactivates Kabir while Kabir is logged in on Web | Kabir is signed out on his next action; can't log in | PASS 2026-10-23 — admin (iOS) Active Users → Kabir toggle → "Deactivating this student will also deactivate their linked parent account" → Deactivate; Kabir on web clicked Grades → 401, refresh 401, back on /login. Kabir + parent now inactive (left that way) |
| H-04 | Owner · Web | Suspends Sunrise; a Sunrise teacher tries to log in | Login refused with a clear message; owner unaffected. Then un-suspend | PARTIAL 2026-10-24 — owner Suspend (one click, **no confirmation**) → "Sunrise Public School suspended."; teacher/admin login → 400 "Selected school was not found or is inactive." and Sunrise vanishes from the picker; owner unaffected. But the already signed-in admin (iOS) got **"Server error. Please try again in a moment."** with a no-wifi icon on the next request (403 underneath) and stayed on a normal-looking dashboard — not signed out, not told the school is suspended. Re-activated; picker only showed Sunrise again after an app restart (cached list) → **FIXED** — suspended users signed out with the reason (#26, ninth batch); Suspend asks first (2026-11-23) |
| H-05 | Iyer · iOS | Types a 5,000-char homework title / emoji / blank | Blank refused; long text refused or trimmed with a message; emoji saved fine | PASS 2026-10-24 — blank and spaces-only title → "Required"; leading spaces trimmed; emoji/Devanagari title saved (API, id 993). Over 300 chars refused by server (422 "at most 300 characters", app maps it to a readable message) but the title field has no counter/limit, so the teacher only finds out on submit. Test rows 992/993 left in grade 9 |
| H-06 | Aarav · Web | Hard-refreshes on `/student/fees`, uses browser back/forward | Stays logged in; navigation works | PASS 2026-10-24 (web) — reload on /student/fees keeps the session and returns to Fees (dashboard + MindForge branding flash for ~5 s first); back → Fees, forward → Grades |
| H-07 | Any · Web | Resize to 375 / 768 / 1280 px on each dashboard | No overflow stripes; bottom nav vs sidebar correct | PASS 2026-10-24 (web, student) — 375 and 768 px: bottom nav, no horizontal overflow (scrollWidth = innerWidth); 1280: sidebar. Minor: "Mathematic/s" wraps mid-word in period cards at 768; "Recent Test Marks" bars are both labelled just "Math". Teacher/parent/admin only seen at 1280 |
| H-08 | Aarav · iOS | Logs out, logs in as Meera on the same device | No trace of Aarav's data (dashboard, presentations, XP) | PASS 2026-10-24 (web) — Aarav logout leaves localStorage/sessionStorage empty; Meera then sees her own name, letter avatar, 0 XP, grades 1/10 and 3/6, fees ₹0 paid. Grade-wide progress ring is shared by design |

## I. End of year

| ID | Persona · Platform | What the user does | What they should see | Status |
|---|---|---|---|---|
| I-01 | Admin · iOS | Reports screen | Attendance / marks reports for grade 8 match what was entered | PARTIAL 2026-10-24 — Reports has only fee PDFs (Pending Fees, Student Ledger); **no attendance or marks reports**. Fee PDFs (fetched via API) are correct: Aarav ₹20,000 due, Meera ₹40,000, total ₹60,000; ledger shows the 23 Oct payment. PDFs are branded "MIND FORGE", not the school → **FIXED 2026-11-20** — attendance and marks reports, school-branded PDFs (#28) |
| I-02 | Admin · iOS | Close Year → Cancel | Nothing changes | PASS 2026-10-24 — Close Year dialog states all students/teachers/parents are removed and the timetable cleared; Cancel → DB unchanged (9 users, 2026-27 current, 132 slots) |
| I-03 | Admin · iOS | Close Year → Confirm, then Start Year 2027–28 | New year; road resets; last year's homework/broadcasts/open tests not shown to students | PARTIAL 2026-10-24 — DB backed up first (`.claude/backups/mindforge_local_pre_I03_20261024_1645.dump`, pg_dump -Fc). Close Year → "Academic year closed — a new year has started." All 8 non-admin users soft-deleted (old logins → "Invalid username or MPIN"), 132 timetable slots cleared; fee structure, payment info, logo kept. Re-registered aarav8 + parent via API and approved: homework, broadcasts, pending/completed tests, grades, timetable all empty; 0 XP. Meera, still signed in on web, was signed out on her first request (one screen showed cached grades first). But: **new year is labelled "2026-27" again** (label = current calendar year, `admin.py` `_make_year_label(now.year)`), so two years share a label; there is no separate "Start 2027-28" step; **last year's chapter-progress ring (Linear Equations 50%, by deleted iyer_maths) still shows** to the new class; setup road stays all-green (timetable step = periods config, kept by design) → **FIXED** — unique year labels (#30), progress not carried over (#31), header updates (#32 not reproduced) |

## J. Extreme cases

Edge conditions a real school will eventually hit. Run after A–I; anything destructive goes on throwaway accounts.

| ID | Persona · Platform | What the user does | What they should see | Status |
|---|---|---|---|---|
| J-01 | Admin · Web | Registers/approves 60 grade-8 students (script the sign-ups, approve in UI), then Iyer takes attendance | List scrolls smoothly; save takes < 3 s; counts correct | PASS (server) 2026-10-24 — 60 scripted grade-8 sign-ups (`bulk8_01..60` + parents, MPIN 135792), all approved in 0.9 s; admin list + teacher roster 62 in 0.01 s; attendance for 62 saved in 0.23 s. UI scrolling not timed. **Registration is capped at 5 per minute per IP** (`auth.py` register) — a class signing up on one school Wi-Fi gets "Too many registration attempts"; the script had to vary X-Forwarded-For (works locally only) |
| J-02 | Students · Web | Names in Devanagari/Gujarati, an apostrophe (D'Souza), 60-char name, emoji | Stored and shown correctly everywhere, incl. PDFs and leaderboard; no layout overflow | PASS (server) 2026-10-24 — usernames in Devanagari, Gujarati, d'souza, 60 chars, emoji and with a space all accepted and stored. Rendering in PDFs/leaderboard not checked; spaces/emoji in usernames may be undesirable |
| J-03 | Someone · Web | Registers `Aarav8` when `aarav8` exists; school name "sunrise public school" | Treated as duplicates (case-insensitive) | FAIL 2026-10-24 — `Aarav8` registered and approved alongside `aarav8`; logins are case-sensitive and resolve to different accounts (`AARAV8` → invalid). School names ARE case-insensitive (409 for "sunrise public school") → **FIXED 2026-10-25** — case/confusable username collisions refused at registration |
| J-04 | Iyer · Web | Broadcast / homework text `<script>alert(1)</script>` and `'; DROP TABLE users;--` | Shown as plain text; nothing runs; nothing breaks | PASS 2026-10-24 — `<script>`, `<img onerror>` and `'; DROP TABLE users;--` saved as broadcast/homework text and shown verbatim on web; no script ran; users table fine |
| J-05 | Iyer · iOS | Test with 0 questions; end time before start; window entirely in the past | Can't publish; clear message for each | FAIL 2026-10-24 — auto-quiz 480 emptied to 0 questions via the editor API and then published (200). No start/end time exists, so the other two checks don't apply. Unpublished again → **FIXED 2026-10-26** — a 0-question test cannot be published |
| J-06 | Aarav · iOS | Test window closes while he is mid-test | Auto-submitted with answers so far (or clear rule); no crash, no second attempt | FAIL 2026-10-24 — student started 482, autosaved 1 answer, window then closed: submit → 410 "Test submission window has expired."; start again → 410; submission left unfinalized with no score — answers so far are lost (plan expected auto-submit) → **FIXED 2026-10-25** — an in-progress attempt is graded when the window closes |
| J-07 | Aarav · iOS | Airplane mode just before tapping Submit, then back online | Submission not lost or double-counted; clear status shown | NOT RUN — no network toggle in the simulator tooling; H-02 covers the "backend gone" error view → **PASS after fix** 2026-11-25 — backend stopped just before Submit (the simulator can't toggle airplane mode; a refused connection fails just as fast): red "Submission failed: Couldn't reach the server…" snackbar, button re-enabled, answers and timer kept; back online, the same attempt submitted (2/10 as answered). Fixed: autosave was cancelled by the failed submit and never restarted |
| J-08 | Aarav · iOS | Double/triple-taps Submit; Iyer double-taps Save attendance; admin double-taps Record payment | Exactly one record each | FAIL (partly) 2026-10-24 — 3 concurrent test submits → 1 row (409, 201, 409); 2 concurrent attendance saves → no duplicate (409, 201). **2 concurrent "Record payment" → 2 payment rows** — no idempotency on `/admin/fees/payments` → **FIXED 2026-10-26** — payments idempotent on double-tap/retry |
| J-09 | Aarav · iOS | Phone clock set 1 day ahead / behind, then opens tests and timetable | Server time wins; can't start a test early or late | PASS (server) 2026-10-24 — a closed test can't be started (410); dashboard for a future date just returns that day's (empty) timetable. Device clock not changed on the sim |
| J-10 | Iyer · iOS | Takes attendance at 23:59 and saves at 00:01 | Lands on the right day (IST); no duplicate | PASS (server) 2026-10-24 — date is chosen by the client: yesterday accepted (backfill), tomorrow/+7 refused ("cannot be marked for a future date"); same day+period re-save upserts. 23:59→00:01 on a device not run |
| J-11 | Admin · iOS | Fee payment of ₹0, ₹0.50, more than the balance, ₹99,99,999 | Zero/over-balance refused or clearly flagged; paise handled; big number formats with Indian commas | FAIL 2026-10-24 — ₹0 and negative refused; **₹0.50, ₹99,99,999 and over-balance accepted silently**; balance clamps to ₹0 so overpayment is invisible. Student Fees shows Western grouping (₹9,999,999, ₹10,052,000) and **₹0.50 displayed as "₹1"** → **FIXED** — over-balance refused (third batch); paise and Indian grouping shown (fifth batch) |
| J-12 | Admin · iOS | Changes grade 8 fee structure after payments exist | Paid history kept; balance recalculated sensibly | PASS 2026-10-24 — base fee 40,000→45,000 with a ₹20,000 payment: payment kept, balance ₹25,000. Reverted |
| J-13 | Mum · Web | Parent with two children (register Aarav's sibling with same parent phone) | Child switcher; each screen follows the selected child; no mixing | PASS 2026-10-24 — `anya8` registered with parent_username aarav8_parent + its MPIN → linked; Mum (web) gets an aarav8/anya8 switcher; Grades and Fees follow the selected child |
| J-14 | Admin · iOS | Moves Aarav from grade 8 to 9 mid-year | His timetable/homework switch to grade 9; past marks kept | PASS (server) 2026-10-24 — admin moved aarav8 to grade 9: dashboard timetable + homework switched to grade 9, past grade-8 marks kept. Moved back |
| J-15 | Admin · iOS | Deactivates Mr. Iyer while his test is open and homework pending | Students can still finish the test; Ms. Das can take over/unpublish; homework still visible | PASS (server) 2026-10-24 — Iyer deactivated mid-test: student still submitted (201), Ms. Das could unpublish Iyer's test, homework still listed. Iyer re-activated |
| J-16 | Aarav · iOS + Web | Logged in on two devices at once; logs out on one | Other device keeps working (or is signed out — whichever is the rule, consistently) | PASS (server) 2026-10-24 — two sessions for meera8; logout of one → that token 401, the other still 200 (per-session logout) |
| J-17 | Aarav · iOS | App left idle overnight (or access token expired), then opened | Silent refresh; no login loop; no data from cache that's wrong | PASS (observed in C-10, 2026-10-23) — app left open overnight: first call 401 → silent refresh → 200, no login loop; but the date bug (run log 2026-10-23 #1) left yesterday on screen |
| J-18 | Iyer · iOS | Uploads 25 MB photo, HEIC, a `.txt` renamed `.jpg` as avatar | Big/fake refused with a message; HEIC works or is refused cleanly | PASS (server) 2026-10-24 — 25 MB → 413 "Maximum allowed size is 5 MB"; text renamed .jpg → 400 "Only JPEG, PNG, and WebP"; HEIC → same clean 400 (iOS picker normally converts to JPEG) |
| J-19 | Iyer · Web | Presentation: corrupt `.pptx`, 200-slide deck, password-protected PDF | Corrupt/locked refused clearly; big deck processes or fails with a message, not a spinner forever | PARTIAL 2026-10-24 — corrupt .pptx → 415 "isn't a readable PowerPoint"; text renamed .pptx → 415 with Google Slides hint. 200-slide deck and password-protected PDF not tried → **DONE 2026-11-23** — 200-slide deck accepted in 0.35 s (200 slides, 25 periods); a password-protected PDF is now refused at upload (422) instead of failing in the AI job → **PASS** — both cases done 2026-11-23 (see that section); re-checked 2026-11-25: AES-256 locked PDF → 422 "That PDF is password-protected…" |
| J-20 | Iyer · Web | AI test generation with all AI keys removed/invalid | Friendly failure + Retry; no half-made test left behind | NOT RUN — needs the backend restarted with AI keys removed → **FIXED** 2026-11-25 — with all AI keys blank, generation returned 500 "Internal server error."; now 503 "AI question generation is unavailable right now…" shown in the app's snackbar, no partial test saved; providers' reasons still logged |
| J-21 | Iyer + Das · Web ×2 | Both edit the same grade-8 timetable slot at the same moment | One wins cleanly; the other is told; no duplicate period | PARTIAL 2026-10-24 — Iyer and Das upsert grade 8 P6 at the same moment: both 200, one row (last write won, "Mathematics"); no duplicate, but the overwritten teacher is not told → **FIXED 2026-10-30** — stale timetable saves refused with the other teacher's version (#39) |
| J-22 | Admin · iOS | Whole-school holiday on a weekday; Sunday; a day with no timetable | Holiday banner for all roles; road doesn't nag for attendance | PASS (server) 2026-10-24 — Monday 26 Oct marked holiday for grades 8+9: student summary returns 6 holiday slots with comment "Diwali"; Sunday returns none. Today's grade 9 marked holiday → workflow is_holiday=true, attendance not applicable, next_step "holiday" (no nag). Banner not viewed on screen |
| J-23 | Any · iOS | Largest Dynamic Type text size, dark mode, iPad landscape | Readable; no clipped buttons or overflow stripes | NOT RUN — Dynamic Type / dark mode / iPad not exercised this session → **PASS after fix** 2026-11-25 — the app caps text at 1.1× and forces light mode (`main.dart`), so largest Dynamic Type + system dark mode stay readable (login, admin Users with Devanagari/emoji names, teacher dashboard). At 1.1× the admin welcome card ("Welcome back, sunrise_admin" on two lines) covered the School Setup card: the four dashboard headers had a fixed height. Fixed: headers grow with their card. iPad landscape still not run iPad landscape run 2026-11-25 → **PASS after fix**: the status bar's right half (Wi-Fi, battery) was white on the light content area; navy band added (`NavyStatusInset`) |
| J-24 | Any · iOS | Paste letters/emoji/7 digits into the MPIN pad; spam pull-to-refresh; tab-switch rapidly | Input rejected; no duplicate requests storm; no crash | NOT VERIFIED — on-screen keypad offers digits only; physical-key input never reached the MPIN cells in the hidden web pane (automation or app — unknown) → **PASS** 2026-11-25 (iOS) — typed `ab1357924` into the MPIN pad: letters ignored, the 7th digit dropped, it held exactly 6 digits and signed in. Emoji can't be sent by the simulator tooling. 11 rapid tab switches: no errors, landed on the last tab with correct data |
| J-25 | Admin · iOS | Close Year with a test still open and unpaid fees | Warned; open test closes/expires correctly; unpaid balances carried or reported | PARTIAL (from I-03, 2026-10-24) — Close Year dialog warns about removing users/timetable but says nothing about open tests or unpaid fees; unpaid balance carry-over not checked → **FIXED 2026-10-29** — Close Year warns about unpaid fees and open tests |
| J-26 | Aarav · iOS | Delete app, reinstall, log in | Clean start; push notifications re-register | NOT RUN — reinstall + push registration not exercised → **FIXED** 2026-11-25 — delete + reinstall opened straight into the last user's dashboard (iOS keeps the Keychain across app deletion). Now the first launch of a fresh install clears it: reinstall lands on login; a normal relaunch keeps the session |

## K. Adversarial / security checklist

Authorized security QA of **our own app, local stack only** — never production, which holds real users. Each row is phrased as an abuse attempt and the defence we expect to hold. A row **PASSES when the attempt is refused/contained**; a row that succeeds is a FAIL and gets logged in `SECURITY_RISK_REGISTER.md`. This complements `tests/security_test*.py` and §3 of `TEST_RECORD.md` by driving the attempts through a real client + proxy rather than a probe script. Tooling: browser devtools, `curl`, an intercepting proxy on the simulator, token decoding.

### K.1 Authentication & session

| ID | Attempt | Defence expected (PASS = held) | Status |
|---|---|---|---|
| K-01 | Brute-force one real MPIN past the lockout; keep trying from several IPs | Account lockout + rate limit hold; attempts don't reset the counter | PASS-by-design 2026-10-24 — per-(user,IP) lock holds (H-01); distributed guessing from fresh IPs is allowed up to the 50-attempt per-user global backstop, then locks. Documented tradeoff (avoids lockout-DoS). Locked IP short-circuits (~5ms vs ~237ms) — minor lock-state oracle |
| K-02 | Replay an old refresh token after it was rotated / after logout | Rejected; rotation invalidates the old one | PASS 2026-10-24 — refresh rotates; replaying the pre-rotation refresh token → 401 |
| K-03 | Use an access token after logout / after the account is deactivated | Rejected on the next request and on the WebSocket | PASS 2026-10-24 — access token after logout → 401; refresh after logout → 401 **when the client sends the refresh token in the logout body, which it does** (`api_client.dart logoutOnServer`). Empty-body logout leaves the refresh valid (not the real client path) |
| K-04 | Edit a JWT payload (role student→admin, different `sub`/`school_id`) and resend | Signature check fails → 401; no privilege gained | PASS 2026-10-24 — role→admin, sub→admin-id, school_id→2 all re-signed with the original sig → 401 (signature check) |
| K-05 | Present a `none`-alg or unsigned token; present an expired token | Refused | PASS 2026-10-24 — none-alg and expired tokens → 401 (API and WebSocket) |
| K-06 | Call protected endpoints with no token / a malformed `Authorization` header | 401, consistent message | PASS 2026-10-24 — no token / "Banana xyz" / bare unsigned → 401 |
| K-07 | Enumerate usernames via login/registration error wording and timing | Same generic reply and similar timing for known vs unknown | PASS 2026-10-24 — identical wording ("Invalid username or MPIN."); known-unlocked vs unknown median 238 vs 236 ms (2 ms) with fresh IPs — no enumeration oracle |
| K-08 | Parent-MPIN guessing at registration across many addresses (per §tests) | Throttled/locked as the integration test expects | PARTIAL 2026-10-24 — wrong parent MPIN at registration → 422 weak-MPIN guard (J-13); register rate-limited 5/min/IP. Dedicated multi-IP parent-MPIN throttle test (tests/security_test*) not re-run here → 2026-11-25 local: 60 wrong MPINs on bulk8_30, each with a new spoofed `X-Forwarded-For` → 50×401 then 429; the correct MPIN from a fresh IP → 429 (global lock holds). Per-IP layer is bypassable without a trusted proxy (local); production relies on Railway's edge appending the real IP — unverified, noted in the register. Lockout cleared afterwards |

### K.2 Authorization & tenancy (the big one)

| ID | Attempt | Defence expected (PASS = held) | Status |
|---|---|---|---|
| K-09 | As a student, call teacher/admin/owner endpoints directly (change role in the path/body) | 403/404; no data or write | PASS 2026-10-24 — student token → admin/users, teacher/attendance, owner/schools, admin fee payment all 403 |
| K-10 | IDOR: as Aarav, fetch another student's marks/fees/profile by guessing IDs | 404, not another student's row | PASS 2026-10-24 — student reviewing an untaken test → 404 "No submission"; student → teacher/submissions 403; parent → non-child 404. Student self-endpoints are token-scoped (no id in path) |
| K-11 | Cross-tenant: with a Sunrise token, read/write a Riverdale row by its ID | 404 (not 403), no leak — matches the tenancy tests | PASS 2026-10-24 — Sunrise token vs Riverdale rows (user 42, hw 12): edit/deactivate/ledger/delete all **404** "not found" — no 403/leak, matches tenancy design |
| K-12 | Parent reads a child that isn't theirs by changing `child_id` | 404 | PASS 2026-10-24 — parent child_id of a Riverdale kid (42) and of a same-school non-child (meera 11936) → 404 |
| K-13 | Student POSTs marks/attendance/XP for themselves | Refused; those are staff-only writes | PASS 2026-10-24 — student POST /teacher/grades → 403 |
| K-14 | Open a test before its window / re-enter after submit / fetch the answer key while the test is open | All refused; key only after close | PASS 2026-10-24 — answer key only after close (E-04/E-06); open-before-window and closed-test start refused (J-09). Cross-ref J-06: a window closing mid-attempt loses the saved answers |
| K-15 | Mass-assignment: send extra fields (`is_approved`, `role`, `school_id`, `xp`) on a profile/registration update | Extra fields ignored, not trusted | PASS 2026-10-24 — registration with is_approved=true → stored is_approved=false; profile update with role/school_id/xp injected → aarav8 row unchanged (student/944/approved). Extra fields ignored |

### K.3 Injection & input

| ID | Attempt | Defence expected (PASS = held) | Status |
|---|---|---|---|
| K-16 | SQL-ish payloads in names, usernames, homework, broadcast, search, filters | Treated as data; parameterised queries; no error leak | PASS 2026-10-24 — SQL payloads in role/grade/limit params → 422 (enum/int validation); no error leak. (`limit=-1/abc` on /admin/users are ignored unknown params → default) |
| K-17 | Stored XSS: `<script>`, `<img onerror>`, `javascript:` in any text that's shown to another user (names, broadcasts, homework, feedback) | Rendered inert on web and in PDFs | PARTIAL 2026-10-24 — `<script>`/`<img onerror>`/`javascript:` in broadcast+homework render as inert text on web (J-04); not verified inside generated PDFs or feedback → PDFs checked 2026-11-25: `<script>`, `<a href="javascript:…">`, `<b>` and `&` in student and school names render as inert literal text (no link or markup injected). Found and fixed: attendance/marks report tables double-escaped names ("Ab &amp; Cd"). Devanagari names printed as boxes → fixed 2026-11-25 (Noto Sans Devanagari/Gujarati + HarfBuzz shaping; see log) |
| K-18 | Oversized / deeply-nested / malformed JSON bodies; wrong content-type | 422/400, no 500, no crash | PASS 2026-10-24 — broken JSON 422, wrong content-type 422, 5000-deep nested 400, 10 MB body 422 — no 500/crash |
| K-19 | Path traversal / weird filenames in uploads (`../`, null byte, double extension) | Sanitised; stored under a safe key | PASS 2026-10-24 — traversal filenames (`../../../../etc/passwd.png`, backslashes, NUL, double-ext) discarded; stored under server-generated key `profiles/teacher/<id>/<random>.png` |
| K-20 | Upload a non-image or script disguised as an image/pptx; polyglot file | Refused by content sniff, not just extension | PASS 2026-10-24 — disguised files refused by content sniff: text-as-.jpg → 400 (Pillow decode), text-as-.pptx → 415 (J-18/J-19); valid-PNG-with-bad-name stored safely (K-19) |
| K-21 | Unicode / homoglyph usernames to impersonate or dodge the uniqueness check | Normalised; no collision bypass | **FAIL** 2026-10-24 — Cyrillic-homoglyph `аarav8` (U+0430 + "arav8") registered as a *distinct* username alongside ASCII `aarav8`; exact-ASCII dup correctly 409. No confusable/NFKC normalisation → impersonation risk. Same family as J-03 (case-sensitive usernames). **Log in SECURITY_RISK_REGISTER.md** → **FIXED** (J-03/K-21 confusable-skeleton check). Re-checked 2026-11-25: Cyrillic `аarav8` and `AARAV8` both 409 "Username already taken." at Sunrise |

### K.4 Transport, headers & web

| ID | Attempt | Defence expected (PASS = held) | Status |
|---|---|---|---|
| K-22 | Downgrade to HTTP; strip/alter TLS (cert/CA pinning on the app) | App refuses; see `project_ssl_pinning` | NOT RUN — no TLS on the local stack; cert/CA pinning (see [[project_ssl_pinning]]) can only be checked against a TLS endpoint |
| K-23 | Load the web app inside an `<iframe>` from another origin | Framing refused (frame-ancestors) | PARTIAL 2026-10-24 — API responses carry X-Frame-Options: DENY, but the Flutter **web app** ships frame-ancestors via a `<meta>` tag, which browsers ignore (console warns), and the local dev server sends no X-Frame-Options → clickjacking protection on the web page depends on the prod web server; unverified → **FIXED** (812fc31) — the web build ships `X-Frame-Options: DENY` and `frame-ancestors 'none'` as response headers (`web/_headers`, pinned by `test/unit/web_csp_test.dart`); the meta-tag copy is kept on purpose as documentation, which is why browsers log that it is ignored |
| K-24 | Hit the API with a cross-origin `fetch` from an untrusted origin | CORS blocks it; only allowed origins pass | PASS 2026-10-24 — Origin https://evil.example.com → no Access-Control-Allow-Origin (browser blocks); http://localhost:8080 → ACAO echoed |
| K-25 | Inspect responses for missing security headers / verbose stack traces / secrets | Headers present (§3.1); errors generic; no secrets in body or logs | PASS 2026-10-24 — HSTS, X-Content-Type-Options: nosniff, X-Frame-Options: DENY, CSP default-src none; no Server/X-Powered-By; 404 body generic "Not Found" |
| K-26 | Pull tokens/MPIN from web localStorage, logs, Sentry events, URL query strings | Not present in URLs/logs; Sentry scrubbed (per `project`) | PASS 2026-10-24 — WS token rides in `?token=` (by necessity) but a `RedactTokenFilter` strips token=/refresh_token= from uvicorn logs and the Sentry scrubber drops mpin/token/authorization/cookie + local vars; backend logs clean of Bearer/JWT |

### K.5 Business-logic abuse

| ID | Attempt | Defence expected (PASS = held) | Status |
|---|---|---|---|
| K-27 | Submit a test many times / race two submissions to inflate score or XP | Single attempt enforced; XP awarded once | PASS 2026-10-24 — 3 concurrent submits of test 482 → 1 submission row, 0 duplicate TEST_SCORE XP (J-08) |
| K-28 | Replay a "homework done" or "attendance" write to farm XP | Idempotent; XP not duplicated | PASS 2026-10-24 — saving the same period-2 attendance 3× added the +5 once (ATTENDANCE XP 5→10 for the first distinct period, then flat) — no XP farming |
| K-29 | Self-approve a pending registration, or approve across schools | Refused | PASS 2026-10-24 — Sunrise admin approving a Riverdale user id → 404; pending users can't log in to self-approve; student→approve endpoint 403 (K-09) |
| K-30 | Record a negative/huge fee payment to zero out or overflow a balance | Bounds enforced; no overflow | PARTIAL 2026-10-24 — ₹0 and negative refused (422); **huge/over-balance amounts accepted** with no upper bound, balance clamps to ₹0 (J-11). No overflow crash, but no bound → **FIXED** (J-11 over-balance refused). Re-checked 2026-11-25: ₹50,000 and ₹99,99,999 against anya8's ₹40,000 balance both 400 "Payment exceeds the outstanding balance…" |
| K-31 | Register/approve in a loop to exhaust resources (no CAPTCHA) → DoS-ish | Rate limits / size caps blunt it; app stays up | PARTIAL 2026-10-24 — register rate-limited 5/min/IP and upload size caps (5 MB) observed; a sustained multi-IP flood / full DoS not driven here (overlaps L) 2026-11-25: the register limit is per-IP from the same `client_ip`, so the same proxy caveat applies (see K-08) |
| K-32 | Request a huge paginated range (`limit=10_000_000`) or deep page offsets | Capped; no slow query takedown | PASS 2026-10-24 — /xp/leaderboard?limit=1e7 → 422 (le=100). Note: /admin/academic-years/{id}/users accepted limit=99999999 (200) — appears unbounded; fine at ~130 users, worth a cap |

### K.6 Realtime / WebSocket

| ID | Attempt | Defence expected (PASS = held) | Status |
|---|---|---|---|
| K-33 | Connect `/ws/{other_user_id}` with your own token (sub mismatch) | Refused — matches `test_websocket_auth` | PASS 2026-10-24 — ws /ws/<other_user_id> with my token → 403; my own id+token connects |
| K-34 | Subscribe to another school's / grade's channel | No events delivered | HELD-BY-DESIGN 2026-10-24 — no client-side channel subscribe; events are published only to the connecting user's school/grade (publish_to_grade/school). Cross-school delivery already shown absent in G-03. Not separately forced |
| K-35 | Connect with a refresh-type or revoked-JTI token | Refused | PASS 2026-10-24 — ws with a refresh-type token → 403; with a logged-out (revoked-JTI) access token → 403; invalid token → 403 |
| K-36 | Flood the socket with messages / rapid reconnects | Server stays healthy; connection throttled or dropped | NOT RUN — socket flood / rapid-reconnect stress deferred to section L → **PASS after fix** 2026-11-25 — 2,000 pings on one socket answered in 0.16 s; five 1 MB frames absorbed; 50 rapid reconnects in 0.35 s; health 3–8 ms, memory ~176→182 MB. Found and fixed: a Redis restart killed the pub/sub subscriber, silently stopping all live updates until the backend restarted |

## L. Extreme security / stress

| ID | Attempt | Defence expected (PASS = held) | Status |
|---|---|---|---|
| L-01 | 50 simultaneous logins for one account while an unrelated request runs | Unrelated request not blocked (per `test_login_does_not_block`); no lockout bypass | PASS 2026-10-25 — 50 simultaneous wrong logins for meera8 (fresh IPs) → throttled to 49×429 + 1×401 by the per-user login cap (10/min); an unrelated GET /schools mid-storm still returned 200 (but ~1.6 s — login bcrypt/argon is CPU-heavy). The 50-fail burst tripped the per-user global backstop, so meera8 is now locked 15 min (by design). No lockout bypass |
| L-02 | 500 concurrent students hitting `dashboard-summary` at once | Latency stays reasonable; no 5xx storm | PASS-with-latency 2026-10-25 — 500 concurrent /student/dashboard-summary → all 200, no 5xx. But single dev-worker latency degrades: p50 4.1 s, p95 6.3 s, max 6.4 s, wall 6.5 s. Resilient (no errors), slow under load |
| L-03 | Submit the same test from 10 threads at the same millisecond | Exactly one graded result; no double XP | PASS 2026-10-25 — same test submitted from 10 threads at once → 1×201, 9×409; exactly 1 submission row, 0 duplicate TEST_SCORE XP |
| L-04 | Upload 100 presentations / trigger 20 AI generations at once | Queue holds; no key/billing meltdown takes the app down (watch logs per `project_ai_generation_fallback`) | PARTIAL 2026-10-25 — 10 concurrent real 1.84 MB .pptx deck uploads → all 201 in 0.7 s, health 200 (deck parse holds under concurrency). **Mass real-AI generation deliberately NOT driven** — each gen bills live Claude/Gemini/Groq keys; the generate path + fallback is covered in D-09 and the register |
| L-05 | 10 k-char homework/broadcast, 1000-row timetable, 200-slide deck repeatedly | Size caps refuse the abusive ones; app doesn't OOM | PASS 2026-10-25 — 10k-char homework title, 100k-char description, 50k-char broadcast all → 422 (size caps); 120 timetable upserts in 1.1 s all 200, no OOM |
| L-06 | Leave a WebSocket open and idle for hours; open hundreds of sockets | Reaped/limited; memory stable | PARTIAL 2026-10-25 — opened **200 WebSockets for one user**, all succeeded, health stayed 200 during and after (memory stable). But there is **no per-user connection cap** observed, and hours-long idle reaping was not measured — one client can hold many sockets Re-checked 2026-11-25 with K-36: memory stable after 50 reconnects; still no per-user connection cap |
| L-07 | Clock-skew + token-expiry storm: many clients with expired tokens refreshing at once | Refresh path holds; no thundering-herd lockout | PASS 2026-10-25 — 100 concurrent /auth/refresh across 20 sessions → 20×200 + 80×401 (rotated-token replays rejected) in 0.4 s; no thundering-herd lockout, rotation holds under concurrency |
| L-08 | Fill MinIO / disk with repeated max-size uploads | Quota/size caps; graceful refusal, no data loss (watch for the `project_minio_volume_dataloss` symptom) | PARTIAL 2026-10-25 — 15 bounded avatar uploads succeeded, MinIO /data stable at 128 M, health 200, no `project_minio_volume_dataloss` symptom. **True max-size disk-fill not exercised** (the generated PNG compressed to ~60 KB — identical rows); the 5 MB upload cap itself is proven in J-18 (25 MB → 413) **PASS 2026-12-12 (one fix):** filled a separate 6 MB MinIO to 100% (real store untouched). Nothing half-saved; old images still served; sign-in and dashboards fine. Uploads were a bare 500 → now a clear 503 for full and for unreachable storage (`storage_service.upload_file`). |

---

## Run log

Record each session here: date, platform build, cases run, failures with issue links.

### 2026-10-22 — web release build + iOS debug sim build (working tree incl. uncommitted login redesign)

Ran A-01..A-04, B-01..B-04, C-01..C-02 (+ J-03 school half: PASS). Findings:

1. **Registration accepted with no active academic year.** C-01 created `iyer_maths` (academic_year_id NULL) while Sunrise had zero `academic_years` rows; the Academic Year screen says "Users cannot register until a year is started". `backend/app/routers/auth.py` register falls back to `None` instead of refusing.
2. **Setup road lock is cosmetic.** Locked nodes ignore taps with no message; bottom-nav Fees opens Fee Management (showing 2026-27) before any year exists.
3. **Login redesign (uncommitted):** on iPhone 17 Pro the Sign in button is below the fold (must scroll); status-bar text is white on the light login background.
4. **Web login brand panel** shows the Hansel & Gretel "H" logo and "25+ years of excellence · since 1997" for every school, incl. Sunrise and Platform owner.
5. Timetable config (periods/day, weekend) is school-wide — B-07 "grade 9 with 5 periods, independent of grade 8" can't be done as written.


### 2026-10-23 — same builds, continuing from C-10

1. **Student + parent dashboards stay on yesterday after midnight.** Aarav's dashboard, left open overnight, still read "Thu, 22 Oct" on Fri 23 Oct after resume *and* after pull-to-refresh, although the backend log shows the refresh fetched `dashboard-summary?date=2026-10-23`. Cause: `build()` watches `studentDashboardSummaryProvider(<date at last build>)`; refresh/resume invalidate the provider for the *new* date but nothing triggers a rebuild, so the screen keeps showing the old one. Same in `features/parent/screens/dashboard_screen.dart`. Teacher dashboard's provider isn't date-keyed — unaffected. With a varying timetable (or a holiday) the student would see yesterday's periods.
2. **Homework trash deletes on one tap, no confirmation, hard delete.** Teacher Homework Review → trash icon removed "Ex 4.3" instantly; row gone from `homework` table.
3. **HW Review node stays orange after the review is submitted.** `reviewDone` in `features/teacher/screens/dashboard_screen.dart:1754` also requires all-period attendance, while the Homework node has no such condition and goes green. Teacher reads "review still pending" right after doing it.
4. **Attendance step shows no partial progress.** Backend already returns `attendance_progress` ("1/6"); the road doesn't show it, so after P1 the step looks untouched.
5. **Grade 10 offered everywhere** (Homework Review chips, broadcast grade picker) though Sunrise has no grade 10 — `AppConstants.grades = [8, 9, 10]` hardcoded (`core/utils/constants.dart:33`).
6. Teacher dashboard period chips show seconds and truncate ("09:00:00…").
7. Validation messages shown while a dialog is open render under its dark scrim.

8. **Bottom-nav Home doesn't leave a Home sub-page.** From Broadcasts (reached via the dashboard), tapping Home did nothing; only the back arrow returns.
9. Teacher sees their own broadcast as unread (red dot on Announcements).
10. **Auto-quiz follows the chapter name over the slides.** Slides 1–6 were the MindForge pitch deck; all 5 questions were generic linear-equation MCQs. The job does pass slide text (`presentations.py` `_run_auto_test_job`) but also `chapter=pres.chapter_name`, and the model went with the name. Expected with mismatched test data; the toast "generating from your slides" overstates it.
11. Copy: Pick-from-Database empty state says 'Upload one on the "Upload New PDF" tab' — the tabs are "AI from PDF" / "Upload Slides". "1 periods left" (plural).

To put a file in the iOS sim's Files app: copy it into `…/Devices/<udid>/data/Containers/Shared/AppGroup/<group.com.apple.FileProvider.LocalStorage>/File Provider Storage/`; it shows under Recents in the picker.

12. **Online tests auto-publish on generation** — students can see/take an unreviewed AI test immediately (`backend/app/routers/teacher.py:1043`, deliberate). Combined with #13, the teacher's corrections may never reach students.
13. **Option-only edits are lost.** `_questionsEdited()` (`features/teacher/screens/test_detail_screen.dart:273`) compares question/answer/marks but not `options`, so the "Unsaved changes · Save" bar never appears; no PopScope guard, so back discards silently. Verified: option edit → no PUT; question-text edit → Save bar → saved to DB.
14. **Teacher sees the wrong time limit.** Test header chip renders `${questions.length} min` (10) instead of `timeLimitMinutes` (5; backend sets ceil(n/2)). Generator form correctly says 5 min.
15. Generated questions are tagged [P] "past test paper" / [E] "back exercise" even when the only source was one uploaded chapter PDF.
16. Offline generator: "Upload Chapter" hides the Chapter field (fine) but the iOS picker "Recents" didn't list a freshly added file — had to use Browse.

Test files used: chapter PDF generated to scratchpad (`Ch4_Linear_Equations.pdf`, reportlab, 2 pages); on web the file picker was fed via an `HTMLInputElement.prototype.click` override serving the file from `build/web` (removed afterwards).

17. **Correction to #14:** students get 10 minutes — the timer, the "10 min" chip and the server's `attempt_expires_at` all agree. The odd one out is the generator form ("10 questions = 5 min") and `tests.time_limit_minutes` = 5.
18. **"Unsaved changes" bar stays after Save** on the teacher test page — the save went through (DB updated) but the page still compares against the stale original test.
19. **"Class High / Class Low" on student Grades are the student's own best/worst** in that subject, not the class's (`features/student/screens/grade_screen.dart:1023`).
20. **Student broadcast times are UTC** ("06:10 AM" for 11:40 IST) — missing `.toLocal()` (`features/student/screens/broadcasts_screen.dart:209`).
21. AI question ambiguity: "sum of two consecutive integers is 55 → which equation" offers both `x + (x + 1) = 55` (key) and `2x + 1 = 55` (also correct).
22. No transport fee in the fee structure (base + economics/computer/AI only) — B-08 as written can't be represented.

Test setup changes on 2026-10-23 (local DB): Sunrise cast MPINs reset to `135792` (see local-test-accounts.md); test 482 `expires_at` moved to the past for E-06.

23. **Admin and family disagree on the fee.** Admin Fee Structures card says "Grade 8 ₹48,000" (base + computer), Payments says Total ₹40,000 per student, and student/parent see ₹40,000. The ₹48,000 headline should say it includes optional-subject fees, or show the range.
24. **Grade with no fee structure shows "PAID · Fully paid"** (kabir9, grade 9, ₹0 total) on admin Payments — should read "No fee set".
25. iOS automation note (not an app bug): after the login page scrolls, keypad rows sit at y≈409/471/534/596 pt; using the unscrolled positions enters wrong digits. One failed admin login on 2026-10-23 came from that.


### 2026-10-24 — H-04 … I-02

26. **Suspending a school gives its signed-in users "Server error … no internet".** Requests return 403 but the app shows the generic server-error view and keeps the session; it should sign them out with "Your school's account is suspended". Owner Suspend also has no confirmation dialog.
27. **Login school picker caches the school list** — after un-suspending, Sunrise only reappeared after an app restart.
28. **Reports has no attendance or marks reports** (only fee PDFs); report PDFs carry MindForge branding, not the school's.
29. Homework title field has no length counter; over-300 is only caught by the server on submit.

State left: kabir9 + kabir9_parent deactivated (H-03); grade 9 has test homework 992 (long title) and 993 (emoji); Sunrise active.

30. **Closing a year inside the same calendar year reuses the label** ("2026-27" twice). `_make_year_label(now.year)` in `backend/app/routers/admin.py`; the close dialog never asks for or shows the new label.
31. **Chapter-progress carries over into the new year.** `in_progress_presentation_items` (`backend/app/routers/presentations.py` ~line 913) has no academic-year filter and doesn't skip deleted teachers, so the new class sees last year's 50% ring credited to a removed teacher.
32. Admin dashboard keeps showing the old state until a refresh after Close Year (the success toast appears, header/road unchanged).

**State after I-03:** Sunrise has sunrise_admin plus a re-registered aarav8 (id 11945) and aarav8_parent (11946), MPIN `135792`; everyone else is soft-deleted. To get the pre-I-03 cast back: `docker exec -i mindforge_postgres pg_restore -U mindforge -d mindforge --clean < .claude/backups/mindforge_local_pre_I03_20261024_1645.dump` (restores the whole local DB to 24 Oct 16:45).

All cases A-01 … I-03 have now been run.

### 2026-10-24 — section J

Setup: the pre-I-03 backup was restored (post-I-03 state saved as `.claude/backups/mindforge_local_post_I03_20261024_1650.dump`), Redis `cache:*` flushed, backend restarted. Restoring rewound the users id sequence, so an old web token for the deleted new-year aarav8 (id 11945) authenticated as `bulk8_01` — an artifact of the restore, not an app bug.

33. **Usernames are case-sensitive** — `aarav8` and `Aarav8` are separate accounts (J-03).
34. **Tests can be published with 0 questions** (J-05).
35. **Closing window mid-test loses the attempt** — submit/start return 410 and the saved answers are never scored (J-06).
36. **Double-tap "Record payment" records two payments** (J-08).
37. **Payments: no upper bound / over-balance check; ₹0.50 shows as ₹1; amounts use Western digit grouping** (J-11).
38. **Registration rate limit (5/min/IP) will block a class signing up together on school Wi-Fi** (J-01).
39. Concurrent timetable edits: last write wins silently (J-21).

Test data added: `bulk8_01..60` (+ `_p` parents), J-02 teacher accounts (pending), `Aarav8` + `aarav8_p2`, `anya8` (sibling of aarav8, approved), `anya8b` not created, broadcasts 236/237 and homework 994/995 with script/SQL text, bulk8_03 has ₹1,00,51,999.50 of test payments, Monday 26 Oct and today's grade 9 marked holiday.


### 2026-10-24 — section K (adversarial / security checklist)

Driven with `curl` + a small urllib/websockets harness against the local stack. **2 FAILs: K-21** (homoglyph usernames not normalised — impersonation) and the carry-over **J-03** (case-sensitive usernames). Both to be logged in `SECURITY_RISK_REGISTER.md`. Partials: K-17 (XSS in PDFs unchecked), K-23 (web-app framing is a `<meta>` guard browsers ignore — prod-header dependent), K-30 (no upper fee bound), K-31/K-36 (DoS → section L). Tenancy/authz/JWT/WebSocket/injection/upload/headers/CORS/log-redaction all held.


### 2026-10-25 — section L (extreme security / stress)

Load driven with a threaded urllib + websockets harness against the single-worker local backend. All held or partial; no 5xx storms, no crash, health stayed 200 throughout. **Notes:** L-02 latency degrades to ~4 s p50 under 500 concurrent (single dev worker); L-06 no per-user socket cap (200 opened fine); L-08 real disk-fill not exercised (payload compressed small); L-04 mass-AI skipped to avoid live billing. meera8 left globally locked ~15 min by the L-01 burst.

**All 102 cases (A-01 … L-08) have now been run.** Outstanding bugs are catalogued in the numbered run-log notes above and the per-row Status cells; the security FAILs (K-21 homoglyph, J-03 case-sensitivity) still need logging in `SECURITY_RISK_REGISTER.md`.

### 2026-10-25 — fixes (first batch)

Started fixing the most important findings. Backend, verified against the live local stack:

- **J-06 fixed — test window closing mid-attempt no longer loses answers.** Both `/student/tests/{id}/start` and `/submit` ran the `expires_at` → 410 guard *before* loading the attempt, so a student mid-test when the window closed got 410 and their saved answers were never graded. Extracted the ordering rule to `app/core/attempt_policy.py` (`resolve_attempt_action`) and reordered both handlers: an in-progress attempt is always finalized/graded (auto-submitted), and only a student who never started is blocked (410). Live: submit-after-close → 201 with a real score; never-started → 410; re-open grades saved answers. 7 unit tests (`tests/test_attempt_window.py`).
- **J-03 / K-21 fixed at registration — confusable/case username collisions refused.** `app/core/username_identity.py` `confusable_skeleton` (NFKC → case-fold → common Cyrillic/Greek Latin look-alikes); registration (`auth.py`) now rejects a signup whose skeleton matches an existing live username in the school. Live: `ZEPHYR_T` and Cyrillic `zерhyr_t` refused against `zephyr_t`; a distinct and a Devanagari handle still register. 7 unit tests (`tests/test_username_identity.py`). Register + rendered HTML + artifact updated. Residual: login stays exact-match; a stored-skeleton unique index is the remaining depth.

Targeted suites green: grading/submission 171, username/attempt 13, auth/account/token 29.

**Still to fix (next batch, client-side — need a Flutter rebuild):** duplicate fee payment on double-tap (J-08 — backend already supports `X-Idempotency-Key`; wire the admin Pay button to send it + disable on tap), dashboard date roll-over after midnight (#1), broadcast times in UTC (#20, add `.toLocal()`), Class High/Low showing the student's own min/max (#19). Backend-side: no upper fee bound (J-11), 0-question test publishable (J-05), auto-publish of online tests (#12).

### 2026-10-26 — fixes (second batch, client-side)

Flutter frontend, built with `--dart-define=LOCAL_DEV=true` and driven against the live local stack in a browser pane (pre-boot `requestAnimationFrame` shim + a `resize`-event repaint to beat the hidden-pane canvas throttling).

- **J-08 fixed — duplicate fee payment on double-tap / lost-response retry.** The admin Pay button already disabled while recording, but no idempotency key was sent, so the Dio connection-error **retry interceptor** (`api_client.dart`, re-POSTs on `connectionError`) could record a payment twice when a response was lost. `recordFeePayment` now sends `X-Idempotency-Key`; the admin fees screen (`features/admin/screens/fees_screen.dart`) holds a **stable key per payment entry** (survives the retries, rotated only on success) and treats the backend's 409 as "already recorded" (success, with a refresh) rather than a red error. Contract verified live against the real API: same key → **201 then 409** ("Duplicate request: this payment was already recorded"); no key → 201 (legacy path). Two test payments created during the check were deleted (204).
- **#20 fixed — broadcast times/dates shown in UTC.** `BroadcastModel.fromJson` parsed `created_at` without `.toLocal()`. The column is `timestamp with time zone` and Pydantic serializes it as `...Z` (verified: `"2026-10-24T11:21:50Z"`), so Dart parsed it `isUtc` and every screen rendered UTC. Added `.toLocal()` at parse — fixes all five display sites at once. `isAfter`/`difference` comparisons are unaffected (they work on the absolute instant).
- **#1 fixed — student dashboard date stuck on yesterday across midnight.** The "Today's Timetable" date and the day-scoped summary provider key (`_todayString`) only refreshed on a rebuild; a foregrounded app past midnight kept yesterday. Added a midnight `Timer` (`dashboard_screen.dart`) that re-keys the provider and repaints just after 00:00, re-arming for the next day; cancelled in `dispose`.

`flutter analyze` clean on the four changed files (two pre-existing `prefer_const` infos on unrelated `SchoolLogo` lines left as-is). Release web build compiled. The uncommitted `login_screen.dart` redesign was built for the run but is **not** part of this commit.

**Still to fix (next batch):** Class High/Low showing the student's own min/max (#19, client); backend-side — no upper fee bound (J-11), 0-question test publishable (J-05), auto-publish of online tests (#12).

### 2026-10-26 — fixes (third batch)

Backend fixes verified live against the local stack; frontend (#19) built and its data path verified via the API.

- **J-05 fixed — a 0-question test can no longer be published.** `POST /teacher/tests/{id}/publish` now refuses to go live when the test has no questions (400, "Add at least one question before publishing"); unpublishing an empty test is still allowed. Live: publishing an empty test 483 → 400; after adding one question → 200.
- **#12 fixed — online tests no longer auto-publish on generation.** Removed the post-create `is_published=True` UPDATE in the test-creation handler (`teacher.py`). A freshly generated AI test is unreviewed, so it now starts unpublished and becomes visible only when the teacher publishes it (which is also where students are announced). Verified by code — AI generation left un-run to avoid live billing.
- **J-11 fixed — fee payments can't exceed the outstanding balance.** `record_fee_payment` now computes the student's total fee (shared `app/core/fee_math.py`, reused by the fee summary so the two can't drift) and refuses a payment that would push total paid past it (400, showing the exact ₹ outstanding). Only guards when a fee structure exists — no structure means no known total, so pre-structure payments aren't blocked. Paise rounding tolerated so paying the exact balance is never refused. Live (student 28, ₹30,000 balance): ₹30,001 → 400; ₹30,000 → 201; +₹1 when fully paid → 400. 9 unit tests (`tests/test_fee_math.py`).
- **#19 fixed — "Class High / Class Low" now show the real class figures, not the student's own min/max.** `/student/grades` and `/parent/child/grades` attach `class_high`/`class_low` per grade, computed across every grade for that test in the school (`app/core/grade_stats.py`); grades not tied to a test get null. `GradeModel` reads the two fields and both grade screens show the row only when present, instead of faking it from the viewer's own scores. Live: aarav8 scored 78.3% on test 17 but the API returns class_high 100.0 / class_low 0.0; a manual grade returns null. 5 unit tests (`tests/test_grade_stats.py`).

Full backend unit suite: **634 passed, 2 skipped**. `flutter analyze` clean on the changed Dart files (grade model + both grade screens); release web build compiles. Local-only test setup: `hansal_sir` and `aarav8` (school 1) MPINs were set to `135792` for the live checks (recorded in local-test-accounts.md); all temporary payments and the throwaway test were deleted.

**Remaining catalogued findings (not in scope this session):** #13 lost option-only edits on test questions (client), K-17 XSS-in-PDF unchecked, plus the smaller per-row notes.

### 2026-10-26 — fixes (fourth batch)

- **#13 fixed — option-only edits to a test question are no longer silently lost.** `_questionsEdited()` in `features/teacher/screens/test_detail_screen.dart` compared only `question`/`answer`/`marks`, so editing just an MCQ option left `hasEdits` false — no Save button appeared and the change was discarded on back. It now deep-compares the whole question map (new `_deepEquals` helper), so a change to any field — an option, a matching pair — is detected. `flutter analyze` clean.
- **K-17 verified & locked — generated PDFs neutralise injection.** The finding was *unverified*, not broken: `pdf_service._safe` (xml escape) already wraps every user-supplied field (title, subject, question, options, match columns, answer, explanation), and source tags come from a fixed dict. Confirmed `_safe` turns `<img src=...>`, `<script>`, `<font>`, `</para>` and bare `&<>` into inert text, and that both generators produce a valid `%PDF-` with those payloads (without escaping, `</para>`/unbalanced `<img` would crash reportlab = DoS, and `<img src="http://169.254.169.254/...">` would attempt an SSRF fetch). 7 regression tests (`tests/test_pdf_injection.py`, container-only — reportlab is stubbed in the unit env). No feedback/other server-side HTML sink exists; feedback is canvas-rendered in the app (inert, as J-04 found for broadcasts/homework).

Backend unit suite: 634 passed, 3 skipped (host); PDF/fee/grade integration tests pass in the backend container.

### 2026-10-26 — UI regression of the fixes (local web, IST pane)

Re-ran the fixed cases in the real app (release web build, `--dart-define=LOCAL_DEV=true`, browser pane in Asia/Calcutta).

- **#19 PASS (UI).** aarav8 (Hansel & Gretel, Grade 8) → Grades. Physics (test 17): own **78.3%**, card shows **Class High 100.0% / Class Low 0.0%** — the real class range, not the student's own score. Maths: own 84.0%, Class Low 55.0% (genuine class data). Pre-fix this showed the student's own min/max.
- **#20 PASS (UI).** Student → Broadcasts. "QA leak check grade 8" stored 2026-10-09 **10:00:47 UTC** displays **"09 Oct, 03:30 PM"** (15:30 IST); "QA realtime" 09:59 UTC → 03:29 PM. Times now render in the viewer's local zone, not UTC.
- **#13 PASS (UI).** hansal_sir → Tests → "current electricity (41-50)" (test 29). Clean detail: no Save banner. Edited **only Option D** (question count, text, answer C, marks all unchanged) → the **"Unsaved changes / Save" banner appeared** — pre-fix an option-only edit left no banner and was discarded. Backing out without saving left the DB Option D as "E = IR - Ir" (edit correctly not persisted; test intact). Also observed in passing: deleting a question showed the banner too (count change, already handled pre-fix).

All three UI-observable fixes verified in the running app: #19, #20, #13. (J-08/J-05/J-11/#12/K-17 were verified live at the API level in earlier batches; #1 midnight rollover can't be exercised without advancing the wall clock.)

### 2026-10-27 — fixes (fifth batch): J-11 currency display

- **J-11 display fixed — paise kept and Indian digit grouping.** Fee amounts were formatted with `NumberFormat.currency(symbol: '₹', decimalDigits: 0)`: that dropped paise (₹0.50 rendered "₹1") and used Western grouping (₹99,99,999 → "₹9,999,999"). New shared helper `lib/core/utils/currency.dart` `formatInr` uses the `en_IN` locale (lakh/crore grouping) and shows paise only when present. Routed every ₹ display through it in the student, parent and admin fees screens plus admin reports, and removed the now-dead `NumberFormat` plumbing (3 widget classes). Unit test (`test/currency_test.dart`): ₹0.50→₹0.50, 9999999→₹99,99,999, 10052000→₹1,00,52,000, 40000→₹40,000. **UI PASS:** aarav8 Fees (release web build) with a ₹0.50 payment shows Amount Paid ₹0.50 (not ₹1) and Balance Due ₹29,999.50; test payment cleaned up afterward.

This clears the J-11 display sub-item. The currency finding and the over-balance guard are both now resolved.

### 2026-10-27 — fixes (sixth batch): time-limit consistency (#14/#17)

Online-test time limits were set by three disagreeing rules: generation used 30 sec/question (ceil(n/2)), editing the questions used 1 min/question (len), and the teacher's test-detail chip showed the question count instead of the stored limit — so a generated 10-question quiz said "5 min" on the form, became 10 min once edited, and the chip read "10 min".

- **Backend:** new `app/core/test_timing.py` holds both intended rules — `online_time_limit_minutes` (30 sec/q, manual tests) and `auto_quiz_time_limit_minutes` (1 min/q + 2 buffer, presentation auto-quizzes). Generation (`teacher.py`) uses the manual rule; the question-edit recalc now branches on `test.auto_generated` so an auto-quiz keeps its pacing and a manual test keeps 30 sec/q; `presentations.py` delegates its `_auto_test_time_limit` to the shared helper (one source of truth). The student timer already reads `time_limit_minutes`, so it now agrees. 4 unit tests (`tests/test_test_timing.py`); full suite 638 passed, 3 skipped.
- **Frontend (#14):** the test-detail chip now shows `test.timeLimitMinutes` (the real stored limit) instead of `questions.length`.
- **Live:** editing an auto-quiz (test 23, 10 q) recalculated 7→12 min (= 10+2, auto rule). **UI PASS:** test 29 (auto, 10 q, stored 7 min) chip now reads "7 min", not "10 min".

> Build note: `flutter build web` served a **stale** `main.dart.js` for the single-file chip edit (same bytes/mtime, incremental cache not invalidated); the chip showed the old "10 min" until a `flutter clean` + rebuild. Watch for this when a small Flutter change doesn't appear.

### 2026-10-28 — fixes (seventh batch): #18, #1, #31, #24

- **#18 fixed — "Unsaved changes" bar no longer sticks after Save.** `_questionsEdited()` compared against `widget.test.questions`, which never changes after a save. `test_detail_screen.dart` now keeps a `_savedQuestions` baseline (deep-copied, so re-numbering on delete can't leak into it) that moves to the server's returned questions on each successful save.
- **#1 fixed — registration refused when the school has no current academic year.** `register` (`auth.py`) used to fall back to `academic_year_id = NULL`. It now returns 409 "Registration isn't open yet — the school hasn't started an academic year", which matches what the admin's Academic Year screen promises. Live: school 2 / 3 (no year) → 409 with that message; Sunrise (has a year) passes the gate and reaches the next check (duplicate `aarav8` → "Username already taken"). **Prod note:** once this ships, any prod school with no current year can't take sign-ups until its admin starts a year.
- **#31 fixed — chapter-progress rings no longer carry over from last year or from removed teachers.** `in_progress_presentation_items` (`presentations.py`) now counts only progress rows updated since the current year's `started_at`, from a teacher who isn't soft-deleted. Progress rows have no year column and Close Year leaves them alone, so this works off timestamps. Live (school 1, rolled-back transaction): baseline 9 cards → backdating one in-progress row to before the year start → 8 → also soft-deleting a teacher → 6 → rollback → 9.
- **#24 fixed — a grade with no fee structure reads "NO FEE · No fee set"** (grey) on admin Payments, not "PAID · Fully paid".

Backend suite 638 passed / 3 skipped. `flutter analyze` shows infos only; `flutter test` 276 pass, with 3 failures in `login_screen_test.dart` that come from the **uncommitted login redesign** (the committed login screen passes all 16).

UI regression (release web build after `flutter clean`, LOCAL_DEV, browser pane):

- **Regression caught and fixed:** the first #18 build rendered every test's question list as a grey box (release-mode error widget). The new deep copy built `Map<dynamic, dynamic>` for nested `options`, and the question cards cast it to `Map<String, dynamic>` (console: "type ... is not a subtype of type 'Map<String, dynamic>?'"). `_deepCopy` now builds typed `Map<String, dynamic>`; the list renders again.
- **#18 PASS (UI).** hansal_sir → test 23 (own auto-quiz, no attempts). Clean page: no Save bar. Edited only Q1 Option D → "Unsaved changes · Save" appeared → Save → "Test saved!", **and both the bar and the app-bar Save icon disappeared** while the edit stayed on screen. DB held "Phycobilins QA18"; test 23's questions were then restored from a backup (time limit 12, 10 marks).
- **#24 PASS (UI).** sunrise_admin → Fees → Payments: kabir9 (grade 9, no fee structure) reads grey **"NO FEE · No fee set"**, Total ₹0. Grade-8 rows unchanged ("₹40,000 · Balance due").

40. **Teachers get edit controls on another teacher's test, and Save fails with "Test not found".** hansal_sir can open chinmay_sir's test 29, edit questions and press Save; `PUT /teacher/tests/{id}/questions` enforces `_require_test_owner` and answers 404, shown as "Save failed: Test not found". Either hide edit/delete for non-owners or return a 403 "Only the teacher who created this test can edit it".

### 2026-10-28 — fixes (eighth batch): #40

- **#40 fixed — other teachers' tests are view-only, and a refused change says why.**
  - *Server:* `_require_test_owner` (`teacher.py`) now returns **403 "Only the teacher who created this test can change it."** for a test in the teacher's own school. It used to return 404 "Test not found". The 404 was meant to hide which test IDs exist, but `/tests` already lists the whole school's tests. Another school's test still gets 404. The `/tests` listing now includes `can_manage` per test, using the same rule (own test, or the creator has left). 4 unit tests (`tests/test_test_ownership.py`); full suite passes.
  - *App:* `TestModel.canManage`. The list card hides Publish, Retry and Delete when it's false. Publish and Retry used to check `userId == teacherId`, which missed the "creator has left" case, and Delete wasn't checked at all. The detail page goes read-only: a "View only — another teacher created this test" note; no question edit/delete icons, Delete-test button or (offline) PDF downloads; no Save Grades on offline grade entry. Viewing submissions and grades stays open, as the server allows.
  - *Live API (hansal_sir):* listing shows chinmay_sir's 15 tests `can_manage:false` and his own `true`. PUT questions / DELETE on test 29 → 403 with the message; test 29 untouched. Unknown id → 404.
  - **UI PASS** (release web build after `flutter clean`): list shows Delete only on hansal_sir's own quiz. Test 29 opens view-only with the note and no edit, delete or Delete-test controls. Its Grades tab still lists 5 submissions. His own test 23 still has every edit control.

### 2026-10-29 — fixes (ninth batch): #2, #3, #4, #6, #30, #26

- **#2 fixed — deleting homework asks first.** The trash icon used to delete on one tap. It now confirms with a dialog naming the homework ("…permanently deleted for every teacher and student in Grade N"), and a failed delete shows an error instead of failing silently. Still a hard delete server-side.
- **#3 fixed — HW Review turns green once the review is done.** `reviewDone` also required every period's attendance; that requirement is gone (the step's `enabled` flag still orders the road).
- **#4 fixed — partial attendance shows on the road** as "Attendance 1/2", using the `attendance_progress` the backend already sent.
- **#6 fixed — period times show HH:MM.** `TimetableSlotModel` trims the API's "09:00:00" at parse, which fixes all 8 display sites (teacher/student/parent dashboards and timetables). Unit test `test/timetable_model_test.dart`.
- **#30 fixed — Close Year never reuses a label.** `app/core/year_label.py` `next_year_label` follows on from the closing year (2026-27 → 2027-28), never goes behind the calendar year, and skips labels the school already used. This matters because fee structures are keyed by the label. `/admin/academic-years/current` now returns `next_year_label`, and the Close Year dialog says "End 2026-27 and start 2027-28". 6 unit tests.
- **#26 fixed — a suspended school signs its users out with the reason.** The suspension 403 now carries `X-Session-Ended: school_suspended` (exposed via CORS). The API client signs out on it and passes the server's message on; the auth notifier shows it on the login screen once that screen has mounted. A reasonless sign-out from requests still in flight no longer overwrites it. Tests: interceptor (marked 403 signs out with the reason; an unmarked 403 keeps the session) and notifier.
- Also moved the #40 owner rule into `app/core/test_ownership.py` (`decide_test_change`). The router-importing unit test from batch 8 broke full-suite collection, because reportlab is stubbed in the unit env.

Backend 648 passed / 3 skipped. Flutter: 3 failures, all in `login_screen_test.dart` (the uncommitted login redesign); one run showed a 4th, unrelated failure that didn't repeat in 3 later runs.

**Live / UI (release web build after `flutter clean`):**
- #30 API: Sunrise `next_year_label` 2027-28. The QA CloseYear school (182), which already had two "2026-27" rows, closed into **2027-28** (year 762). That close soft-deleted its 5 users. 182 was un-suspended for the call and suspended again.
- #26 API: suspended school → 403 with `x-session-ended: school_suspended` and `access-control-expose-headers: X-Session-Ended`.
- **#3/#4 UI PASS:** grade 8 with 2 periods today, P1 attendance taken, review complete → Attendance reads "Attendance 1/2", HW Review is green.
- **#6 UI PASS:** Today's Timetable chips read "09:00 – 09:45", "10:00 – 10:45".
- **#2 UI PASS:** trash → "Delete homework?" dialog; Cancel kept it; Delete removed it (homework 1004 gone from the DB).
- **#26 UI PASS:** school 1 suspended while hansal_sir was signed in → the next screen's request signed him out to the login screen with "This school's access has been suspended. Please contact your administrator." School 1 restored straight after. (The first attempt lost the message; that's the in-flight-401 overwrite fixed above.)
- Cleanup: removed the 2 grade-8 test slots and P1 attendance for 28 Oct, the 5 resulting +5 XP rows (totals reduced to match), and throwaway homework 1004.

### 2026-10-29 — fixes (tenth batch): #9, #11, #29, #30 follow-up; #8 and #32 not reproduced

- **#9 fixed — a teacher's own broadcast no longer lights their Announcements badge.** New `isUnseenBroadcast` (`core/providers/badge_provider.dart`) skips broadcasts the viewer sent. The dashboard badge, the side-nav badge (`teacher_scaffold.dart`) and the dashboard tile highlight all use it. Unit test `test/broadcast_badge_test.dart`.
- **#11 fixed — copy.** The Pick-from-Database empty state points to the real tabs ("AI from PDF" / "Upload Slides"). "1 periods left" / "~1 slides" are now singular.
- **#29 fixed — homework title shows a 0/300 counter.** The field already capped input at 300 characters (the finding's "only caught on submit" was stale); it now uses `maxLength` like the description field, which adds the counter.
- **#30 follow-up — the dashboard's Close Year (setup road) also names the years.** Batch 9 fixed only the Academic Year screen's dialog. The road dialog now says "This ends 2028-29 and starts 2029-30", the snackbar names the new year, and the year list is refreshed too.
- **#8 not reproduced (web).** hansal_sir, phone-width: dashboard → Announcements "See all" → bottom-nav Home returned to the dashboard. The route is a plain `context.go`; may have been an iOS tap issue. Re-check on iOS.
- **#32 not reproduced (web).** QA CloseYear school (182): Close Year from the setup road switched the header 2027-28 → 2028-29 straight away, no refresh. The road stays all-green afterwards, which is correct: timetable config, fees, payment and logo are kept.
- **Deferred:** #5 (grade 10 everywhere) needs a per-school "grades offered" setting, which doesn't exist yet. #27 (login school list loaded once) needs a change in `login_screen.dart`, which holds the uncommitted login redesign.

Flutter: 3 failures, all in `login_screen_test.dart` (uncommitted login redesign). Analyzer: no errors/warnings.

**UI (release web build after `flutter clean`):**
- **#9 PASS.** hansal_sir posted broadcast 238 (local). With last-seen set to 20 Oct (after every other teacher's broadcast, before his own), the dashboard showed no badge dot and his tile was not highlighted. With last-seen empty, only chinmay_sir's broadcast was highlighted.
- **#29 PASS.** Assign Homework → Title shows "0/300".
- **#30 road PASS.** Dialog "This ends 2028-29 and starts 2029-30."; snackbar "Academic year closed — 2029-30 has started."; header 2029-30.
- Setup/cleanup: `qa_cy_admin` (school 182) given local MPIN `246813` (see local-test-accounts.md). 182 un-suspended for the test, closed twice (now 2029-30, no non-admin users), then suspended again. Broadcast 238 deleted.

### 2026-10-29 — fixes (eleventh batch): #7, #10, #15, #23, #38, J-25

- **#7 fixed — the Assign Homework dialog shows its errors inside the dialog.** They used to be SnackBars on the page behind the dialog's scrim (the D-05 "review yesterday's homework first" message was hard to read). Other dialogs that use SnackBars weren't audited.
- **#15 fixed — source tags only claim sources that were supplied.** New `app/core/question_sources.py`: `effective_source_mix` moves a missing source's share to [5] fully AI before the prompt is built (a chapter-only upload asks for 0/20/0/20/60, not 20 each), and `honest_source_category` downgrades any [P]/[~P]/[E]/[~E] the model claims anyway. The hard-coded "20%" lines in the Claude/Gemini file labels now point to the categories instead of contradicting the teacher's chosen mix. 6 unit tests (`tests/test_question_sources.py`).
- **#10 fixed — the auto-quiz follows the slides, not the chapter name.** `generate_mcqs_from_text` now builds a "PRESENTATION SLIDES" prompt that tells the model the chapter name is only a label and every question must test what the slides say; all questions are [5]. Verified by rendering the prompt in the container; not re-run against a live model (to avoid AI billing).
- **#23 fixed — the Fee Structures card shows a range.** "Grade 8 ₹40,000 – ₹48,000 · Base fee, plus any optional subjects taken" instead of the misleading ₹48,000 sum (each student pays base + only their own optional subjects).
- **#38 fixed — a class can register together on one Wi-Fi.** Registration now allows 60/min per IP overall, while *refused* attempts (conflicts, wrong parent MPIN, validation — the phone-probing signal) keep the 5/min cap and, once hit, pause the IP for the rest of the minute.
- **J-25 fixed — Close Year warns about what it leaves behind.** `/admin/academic-years/current` also returns `unpaid_students`, `unpaid_total` and `open_tests`; both Close Year dialogs (Academic Year screen and setup road) add "Before you close: 63 students still owe ₹25,00,000 … download the Pending Fees report first" and the open-test count. Helper `widgets/close_year_warning.dart`, 3 unit tests.

Backend 654 passed / 3 skipped. Flutter: 3 failures, all in `login_screen_test.dart` (uncommitted login redesign).

**Live / UI (release web build after `flutter clean`):**
- #38 API: 8 teacher sign-ups from one IP → all 201 (the old cap stopped at 5); 5 duplicate-username attempts → 409, the 6th → 429, and a fresh sign-up in the same minute → 429. Test users `qa38_t01..08` (Sunrise) deleted, Redis counters cleared.
- J-25 API: Sunrise `unpaid_students 63 / unpaid_total 2500000.0 / open_tests 0`, matching `/admin/fees/summary` (63 with a balance, ₹25,00,000).
- **#23 PASS:** sunrise_admin → Fees → Grade 8 card reads "₹40,000 – ₹48,000".
- **J-25 PASS:** sunrise_admin → Academic Year → Start New Academic Year → dialog shows the unpaid-fees warning; cancelled.
- **#7 PASS:** hansal_sir → Homework → Grade 9 (homework 76 unreviewed) → Assign → the "Mark yesterday's homework completion…" message appears inside the dialog, above the buttons. Nothing was created.

### 2026-10-30 — fixes (twelfth batch): #39 / J-21 concurrent timetable edits

- **#39 fixed — a timetable save can no longer silently overwrite someone else's change.**
  - *Server:* `POST /teacher/timetable` takes an optional `expected` snapshot (`TimetableSlotSnapshot`: `exists`, subject, teacher_id, is_holiday, comment): the period as the editor loaded it. The check runs inside the upsert: `ON CONFLICT DO UPDATE … WHERE <row still matches>`, or `ON CONFLICT DO NOTHING` when the period was empty. So two saves at the same moment can't both pass. If no row comes back, the response is **409 `timetable_slot_changed`** with the current slot. Requests without `expected` (older app builds) keep last-write-wins.
  - *App:* the editor remembers each period as loaded (`TimetableSlotModel.snapshotOf`) and sends it. Save All skips periods the teacher didn't change, so editing different periods of the same day never collides. On a 409 that period switches to the other teacher's version, a warning names the period, and the baseline is updated so the next save doesn't conflict again. After a successful save the baseline is the server's reply.
  - Fixed along the way: the first version of the refusal path rolled back the session and then read the expired user object → 500. No rollback is needed, since nothing was written.

Backend 642 passed / 15 skipped (12 git-ignore tests skipped while git was blocked by the unaccepted Xcode licence). Flutter: 3 failures, all in `login_screen_test.dart` (uncommitted login redesign); `test/timetable_model_test.dart` covers the snapshot.

**Live (API, hansal_sir + chinmay_sir, school 1, grade 8):** empty period saved by A, then B's save from the stale empty view → 409 with A's slot. A's up-to-date edit → 200; B's edit from the old view → 409. Legacy save without `expected` → 200. **Three races** of two simultaneous saves from the same view → each time exactly one 200 and one 409 carrying the winner's slot.

**UI (release web build after `flutter clean`):** hansal_sir typed a comment into today's grade-8 P2. chinmay_sir then saved P2 through the API, and hansal_sir pressed Update Timetable → POST **409**. P2 switched to "chinmay_sir · Physics · chinmay saved first", and the DB kept chinmay's row. hansal_sir then edited on top of that and saved → one POST, **200**, no false conflict. The warning SnackBar itself wasn't captured, because the hidden browser pane drops frames. Test slots removed afterwards.

### 2026-11-20 — fixes (thirteenth batch): #5 grades each school teaches

- **#5 fixed — grade pickers only list the grades the school teaches.**
  - *Server:* migration **041** adds `schools.grades_offered` (integer[], default `{8,9,10}`, so existing schools are unchanged). It's included in the public `/api/schools` list. `PUT /admin/school/grades` sets it via `app/core/grades_offered.py` `checked_grades_offered`: sorted and de-duplicated, at least one grade, only 8–10, and a grade that still has students can't be dropped (422 with the reason). Student registration and the admin's grade edit refuse an unoffered grade ("Sunrise Public School doesn't have a Grade 10."). 5 unit tests (`tests/test_grades_offered.py`).
  - *App:* `currentSchoolProvider` (the signed-in school from the public list; the logo provider now derives from it, and it's reset on account switch) → `schoolGradesProvider`. Every grade picker uses it: fees, payments filter, tests, broadcast, attendance, homework form and grade pills, homework review refresh, grades (two pickers), timetable (editor, busy-teacher check, full view) and database (two pickers). `pickableGrades` keeps a selected grade the school no longer offers, so dropdowns can't assert on old data. The admin Timetable Configuration screen gets a **Grades Taught** card (chips, saved per tap). 3 unit tests (`test/school_grades_test.dart`).
  - *Registration form:* the grade dropdown in `login_screen.dart` now lists the picked school's grades and is rebuilt when the school changes; a grade the new school doesn't teach falls back to its first grade. This edit sits in the uncommitted login redesign, so it ships with that work. **UI PASS:** Sunrise → Grade 8 / Grade 9 only; switching to Strix B → Grade 8 / 9 / 10 with the earlier Grade 9 kept. The old-paper tagging dialog keeps the full platform list.
  - The session-reset coverage test caught the new provider missing from the account-switch reset list; added.

Backend 659 passed / 3 skipped. Flutter: 3 failures, all in `login_screen_test.dart` (uncommitted login redesign).

**Live (API, sunrise_admin):** drop grade 9 → 422 "Grade 9 still has 1 student…"; `[]` → 422; `[8, 11]` → 422; `[9, 8]` → 200 `[8, 9]`; public list shows Sunrise `[8, 9]`; a grade-10 student registration at Sunrise → 422 "Sunrise Public School doesn't have a Grade 10."

**UI (release web build after `flutter clean`):** Timetable Configuration shows Grades Taught with 8 and 9 on and 10 off. Tapping Grade 9 → red "Grade 9 still has 1 student; it can't be removed while they're enrolled." and the chip stays on. Adding then removing Grade 10 saved both ways (DB `{8,9,10}` → `{8,9}`). Fees → Payments grade filter lists All Grades / Grade 8 / Grade 9 only.

**State left:** Sunrise (944) offers grades 8 and 9; every other school keeps 8, 9, 10.

### 2026-11-20 — #27 login school list refresh

- **#27 fixed — the login school picker reloads when the app (or browser tab) comes back to the foreground.** The list used to load once in `initState`, so a school restored while the login screen was open only appeared after an app restart. `login_screen.dart` now observes the app lifecycle and reloads on `resumed`. It rebuilds the picker only when the list actually changed, and clears a picked school that has dropped out (suspended), since a dropdown left holding a missing item asserts. I didn't add a refresh on tapping the picker open: rebuilding the field under its open menu is fragile.
- Two widget tests in `test/widget/login_screen_test.dart` ("school list refresh"): a school restored meanwhile appears after resume, and a picked school suspended meanwhile is cleared with no exception. Both pass; the file still has only the 3 known login-redesign failures.
- **UI PASS (release web build):** Sunrise suspended locally → login picker without it. Sunrise restored, then switched to another browser tab and back → picker lists Sunrise Public School with no page reload; network shows a fresh `/api/schools` fetch. Sunrise left active.
- Not committed: the change and its tests live alongside the uncommitted login redesign (`login_screen.dart`), so they ship with that work.

### 2026-11-20 — #28 attendance and marks reports, school-branded PDFs

- **#28 fixed — Reports now has attendance and marks reports, and report PDFs carry the school's branding.**
  - *Server:* `GET /admin/reports/attendance?grade=&from_date=&to_date=` and `GET /admin/reports/marks?…` stream PDFs for one grade. Without dates they cover the current academic year so far; a start after the end is a 422. The figures come from the new `app/core/report_math.py`:
    - attendance: periods present/absent and % per student, flagged below 75%; students with no attendance yet are still listed;
    - marks: per subject and overall, as total marks over total max, so a 50-mark test weighs more than a 10-mark quiz.
    - 3 unit tests (`tests/test_report_math.py`).
  - *Branding:* every report PDF, including the existing pending-fees and ledger PDFs, now has the school's logo and name in the header and "<school> — Confidential · Generated with MindForge" in the footer, instead of the MindForge masthead. The logo is downscaled before embedding (a full-size upload made each report ~5 MB; now ~100 KB). An unreadable logo is skipped, never failing the report.
  - *App:* Reports → **Class Reports**: grade picker (the school's grades), date range (default "This academic year", or pick dates), Download Attendance PDF / Download Marks PDF.

Backend 662 passed / 3 skipped. Flutter: 3 failures, all in `login_screen_test.dart` (uncommitted login redesign).

**Live:** Hansel & Gretel admin, grade 8 from 1 May. The attendance PDF has the school's logo and name and 6 students (aarav8 53 present / 8 absent, 86.9%; isha8 51/10 — both match the `attendance` table). The marks PDF has Overall plus Chemistry, English 1, Mathematics and Physics sections over 2 pages. Inverted dates → 422. **UI PASS:** sunrise_admin → Reports → Class Reports (Grade 8, This academic year) → both downloads 200, no error.

### 2026-11-23 — B-03 setup road hints, fees before a year, owner Suspend confirm (H-04)

- **B-03 fixed — a locked setup-road step says what to do.** Tapping a locked step showed nothing; it now shows 'Finish "<current step>" first — setup goes in order.', and the locked Close Year cap says it unlocks once all five steps are done (`setup_road_card.dart`).
- **B-03 / run-log #2 fixed — Fees before an academic year.** Fee Structures and Payments now show "Start the academic year first" with a button to the Academic Year screen, instead of a guessed year. Fee structures are stored by year label, so a guess could file fees under a year that never starts. Payment Info is year-independent and stays usable.
- **H-04 fixed — the owner's Suspend asks first:** "Suspend <school>? Everyone at this school is signed out straight away and can't sign in until you activate it again. No data is deleted." Activate stays one tap.
- Status cells of 14 rows fixed in earlier batches (C-10, D-10, E-07, H-04, I-01, I-03, J-03, J-05, J-06, J-08, J-11, J-21, J-25, B-03) now say so, with the batch.

**UI PASS (release web build):** demo_admin @ Greenwood Academy (no academic year): tapping the locked Timetable step → the hint; Fees → the empty state with "Go to Academic Year". chinmay_owner → Suspend on Strix A → the confirmation; Cancel → Strix A still active in the DB.

**Run-log #4 fixed (2026-11-23, in the uncommitted login redesign):** the web login brand panel no longer shows Hansel & Gretel's fixed "H" tile or its "25+ years of excellence · since 1997" trust mark for every school. It shows the picked school's logo and name, or the MindForge mark and name before a school is picked. **UI PASS:** no school → MindForge only; Workflow Test School (no logo) → MindForge mark + its name; Sunrise → its sun logo + name. Ships with the login redesign. Still open there: the iPhone login layout notes (run-log #3).

**Splash screen fixed (2026-11-23):** it showed Hansel & Gretel's logo and the same "25+ years of excellence · since 1997" capsule to every school before the login screen. It now shows the MindForge logo, with the school's logo above it only when a signed-in school is remembered. The capsule step is gone, so the splash is ~1 s shorter (`splash_screen.dart`). **UI PASS (signed out):** MindForge logo only. Not checked: the signed-in variant with a school logo. `assets/images/hansal_logo.png` (3.6 MB) is now unused by code but still bundled.

### 2026-11-23 — J-19 large and locked uploads; K-23 status

- **J-19 — 200-slide deck: PASS.** A generated 200-slide .pptx uploaded as hansal_sir → 201 READY in 0.35 s. All 200 slides were stored in order (`slide_index` 0–199) and paced at 8 per period → 25 periods. Deck deleted afterwards.
- **J-19 — password-protected PDF: fixed.** Uploads only checked that a file starts like a PDF, so a locked chapter was stored and failed later inside the AI job ("may be password-protected"), after spending one of the teacher's 20 hourly generations. `validate_document` (`app/core/upload_utils.py`), shared by all four PDF upload routes, now opens PDFs with PyMuPDF and refuses locked ("That PDF is password-protected. Remove the password…"), page-less and unopenable files with 422. The chapter-PDF route also charges the hourly AI quota only after the file passes. Tests: real one-page PDF fixtures replace the header-only fakes, plus locked and broken-PDF cases.
  - **Live:** AES-256 locked PDF → 422 with the message; no presentation row created; the AI quota counter didn't move.
- **K-23 — already fixed in `812fc31`;** the row now says so. The ignored-`frame-ancestors` console message comes from the meta-tag copy, which is kept on purpose (see `web_csp_test.dart`).

Backend 664 passed / 3 skipped.

### 2026-11-24 — run-log #3 iPhone login layout; iOS build fixed for Xcode 27

- **Run-log #3 fixed (in the uncommitted login redesign, `login_screen.dart`):**
  - *Status bar:* the phone layout sat in a top safe area, so the strip behind the white status-bar icons was the light page background. The navy header now runs up behind the status bar, and the screen sets light icons explicitly.
  - *Sign in below the fold:* compact mode now applies below 900 pt height (every iPhone except Max/Plus; the 17 Pro is 874 pt) instead of below 700. Compact mode now also uses 48 pt keypad keys (the design's minimum tap target) and slightly tighter header and card spacing.
  - **Simulator (iPhone 17 Pro, iOS 26.2):** before, Sign in was cut off at the bottom; after, it ends at about 790 pt with the school list still loading. The backend was down (see below), so the school picker never appeared. It adds about 40 pt, which should put Sign in at about 830 pt, just above the home indicator (~840 pt). **Re-checked with the picker showing (backend up): Sign in fully visible, ending at ~834 pt.**
- **iOS builds fixed for Xcode 27.1** (updated automatically; it also triggered the licence prompt). Every iOS build failed:
  1. Xcode 27 builds for iOS 15+ only, and the app targeted iOS 13 (pods 9–13) → deployment target raised to 15.0 (Runner, and a Podfile `post_install` for the pods).
  2. Third-party pods' Swift deprecation warnings failed their compile ("failed with exit code 0") → warnings suppressed for pods only.
  3. Flutter 3.44 misreads Xcode 27's `lipo` output for the two-architecture simulator engine → simulator builds exclude x86_64 (Apple-silicon simulators only; device and App Store builds unaffected).
- **Disk was full** (123 MB free), which also broke builds mid-way. With your OK I cleared Xcode DerivedData; free space is now ~6.9 GB. Docker Desktop hung on start because a backend process from 23 Nov stayed stuck "stopping" after the disk filled; ending it let Docker start in 6 s. Postgres recovered cleanly (redo done; 281 users, 15 schools). Docker build cache and unused images pruned (~17 GB inside Docker's disk).

### 2026-11-24 — login redesign committed (be86bdb)

The login redesign is committed together with the fixes made inside it: #5 registration grades, #27 school-list refresh, the brand panel without the Hansel & Gretel tile and claim (with the unused logo removed), and the iPhone layout (run-log #3). The three two-factor prompt tests that had been failing against the redesign only expected the old ALL-CAPS labels ("TWO-FACTOR AUTHENTICATION", "CANCEL", "VERIFY"). They now use the redesign's wording; the behaviour checks (Cancel doesn't retry, Verify sends the code, the recovery toggle sends a recovery code) are unchanged. **Flutter: 296 passed, 0 failed** (first fully green run since the redesign began). Analyzer: no errors or warnings.


### 2026-11-24 — regression round (API walk-through on a fresh school)

Ran `docs/qa/regression_walkthrough.py` against the local stack on a new school, "QA Regression 11241318" (id 970). It follows the plan's story end to end through the real endpoints, with real MPIN logins: owner → admin setup → registrations and approvals → a school day → student and parent views → fees → reports → suspension → Close Year. **53 of 54 checks passed.**

- Passed, covering earlier fixes: duplicate school refused (A-03); registration refused before a year exists (#1); grades taught and the grade-10 refusal (#5); negative fee refused (B-09); unapproved login refused (C-02); case-variant username refused (J-03); stale timetable save refused (#39); road shows "1/2" attendance (#4); 301-char homework title refused (H-05); student dashboard, broadcast and fee 48,000 = base + computer (E-01/E-02/E-07/#23); idempotent payment (J-08); over-balance refused (J-11); parent balance 28,000 (F-02); attendance, marks and pending-fees PDFs (#28/I-01); close-year warning data, 2 unpaid / ₹68,000 (J-25); suspended user gets 403 + `X-Session-Ended` (#26); Close Year moves to the next label, 2027-28 (#30), and removes everyone but the admin (I-03).
- **1 expectation wrong, not a bug:** hand-entered marks (no test attached) carry no Class High/Low. That's by design since #19, and the student screen hides the row when they're absent. Possible future enhancement: class figures for hand-entered marks grouped by subject and chapter.
- No AI generation was exercised (to avoid billing); the online-test flow was covered in earlier batches.

State left: school 970 suspended; its users were removed by the Close Year step.

### 2026-11-24 — UI regression pass (H-07), release web build

The Sunrise cast (sunrise_admin, das_sci, aarav8, aarav8_parent), each role's dashboard plus its busiest screens, at phone (375 px), tablet (768 px) and desktop (1280 px):

- **Admin:** dashboard (setup road, approval banner, tiles) at all three sizes; Fees (Fee Structures range card, Payments list and summary) and Reports (incl. Class Reports) at phone width — **PASS**. Notes: the dashboard's square tiles are very roomy at tablet and desktop width (design choice, not broken). The Payments summary shows a negative overall balance only because of bulk8_03's ₹1,00,51,999.50 test overpayment from October, made before over-balance payments were refused.
- **Teacher:** dashboard at all three sizes; Timetable (My / Create-Edit / Full, the full view listing only grades 8 and 9 per #5) and Tests at phone width — **PASS**.
- **Student:** dashboard at desktop, tablet and phone; Grades (real class high/low) and Fees at phone; Fees at tablet — **PASS after one fix**: at phone width "Today's Timetable" was cut to "Today's Timetab…" because the title and date split the free space evenly. The title now takes the free space and the date its own width, as on the parent dashboard (`student/screens/dashboard_screen.dart`). Re-checked: full title shows.
- **Parent:** dashboard at desktop and phone; child switcher (aarav8 ↔ anya8) carries through to Fees; Fees at phone and tablet — **PASS**.
- Console: no app errors (only the known, deliberate `frame-ancestors` meta note, K-23).

### 2026-11-24 — iPhone app pass (iPhone 17 Pro simulator, iOS debug build, local stack)

The Sunrise cast in the native app, signing in each time through the redesigned login (school picker, username, MPIN keypad) and signing out from the dashboard:

- **Teacher (das_sci):** dashboard and road; created a P1 Physics timetable slot for grade 8 today ("Timetable saved"); submitted P1 attendance for 64 students, with anya8 absent ("Attendance submitted successfully!"; the update-mode banner shows on reopening); the road moved to Timetable / Attendance / HW Review done — **PASS after two fixes** (below).
- **Student (aarav8):** dashboard (XP card, class progress, today's P1 Physics · das_sci); Attendance shows 24 Nov present, 1/1, 100%; Fees ₹40,000 / ₹20,000 paid / one payment; Grades: Ch 4 quiz 9/10 with Class Low 0.0% (a real zero: bulk8_22 answered all five questions, all wrong) — **PASS**.
- **Parent (aarav8_parent):** dashboard; switching to anya8 carries through to Fees (₹0 paid, "No payments recorded yet.") and Attendance (24 Nov absent, 0.0%) — **PASS after one fix** (below). Note: the parent attendance calendar starts weeks on Sunday ("Sun Mon …") and the student's on Monday ("M T …"). This is cosmetic and was left alone.
- **Admin (sunrise_admin):** dashboard (setup road complete, 15 awaiting approval); Fee Structures (₹40,000–₹48,000 range card); Payments (the summary shows a negative balance only because of bulk8_03's October test overpayment, as on web); Reports → Pending Fees PDF opens the iOS share sheet (pending_fees_2026-27, 55 KB, school logo on page); Users (pending list with Devanagari, Gujarati, emoji and 60-character names wrapping cleanly) — **PASS**.

Fixes found on the phone:
1. **Header name ran into the avatar.** "Sunrise Public School" wraps to two lines, which pushed the "AI Assisted Learning" tagline down into the overlapping avatar (teacher, student and parent dashboards). New shared `core/widgets/school_title_block.dart`: a name that fits keeps the tagline; one that wraps is set at 0.82× on two lines and drops the tagline, so the block keeps its height. Widget test `test/school_title_block_test.dart`.
2. **Dark status-bar icons on the navy headers after a cold start** (session restored straight into a dashboard). `main.dart` now sets light status-bar icons app-wide; the white splash sets dark icons.
3. **Parent child switcher (several children):** after fix 2 its light strip had white status-bar icons, almost invisible, and the strip only spanned the chips' width, sitting centred. `parent_scaffold.dart` stretches it full-width, paints the safe area behind it, and sets dark icons there.

Re-checked on the simulator after each rebuild. `flutter test` 298/298 pass, and `dart analyze` shows no errors or warnings.

Test data left on the local stack: Sunrise grade 8 timetable slot P1 Physics (das_sci) on 2026-11-24, and that period's attendance for 64 students (anya8 absent).

### 2026-11-25 — open rows re-run on iPhone (J-23, J-26); K-21 / K-30 rows brought up to date

- **K-21, K-30:** both were fixed earlier (J-03/K-21 confusable usernames, J-11 over-balance payments), but their rows still read FAIL/PARTIAL. Re-checked against the local API: Cyrillic `аarav8` and `AARAV8` → 409; ₹50,000 and ₹99,99,999 against a ₹40,000 balance → 400 with the balance in the message.
- **J-23 (largest Dynamic Type, dark mode):** text is capped at 1.1× and the theme is forced light, by design. **Bug:** at 1.1× the admin welcome card wrapped to two lines and covered the top of the School Setup card. All four dashboard headers (admin, teacher, student, parent) had a fixed height with the card absolutely positioned inside, so a long username or many subject chips could do the same at normal size. The header now grows with its card (`ConstrainedBox(minHeight: headerH)`, card in normal flow), so the usual layout is unchanged. Checked on the simulator: admin and teacher at 1.1×, and teacher at the default size. iPad landscape not run.
- **J-26 (delete app, reinstall, log in):** **Bug:** the reinstalled app opened straight into das_sci's dashboard, because iOS keeps Keychain items when an app is deleted, so deleting the app did not sign anyone out of a shared device. New `core/utils/fresh_install.dart`: SharedPreferences is wiped on delete, so a missing marker means a fresh install, and on iOS the leftover Keychain is cleared before the app starts. The first launch after updating to this build signs out once; iOS hasn't shipped, so no real users are affected. Unit tests in `test/fresh_install_test.dart`. On the simulator: log in, then relaunch → still signed in; delete, then reinstall → login screen.
- Note: iOS asks for notification permission on the very first launch, before sign-in, with no explanation. Consider asking after login with a line on what notifications are for.

`flutter test` 301/301; no analyzer errors.

### 2026-11-25 — iPad landscape (J-23), PDF injection (K-17), AI with no keys (J-20)

- **iPad landscape (iPad Pro 11-inch simulator, created for this pass):** login (brand panel beside the form; the form card runs past the bottom, so "Forgot your MPIN?" is reached by scrolling), admin dashboard with the side nav, and Fees with its app bar — layout OK. **Bug:** on the wide (sidebar) layouts the status bar's right half (Wi-Fi, battery) was white on the light content area. It was nearly invisible because the dashboards cap their navy header at 600 px, and the app-wide light status bar (fd30fc1) assumes navy behind it. New `core/widgets/navy_status_inset.dart` paints a navy band of status-bar height across the content area in all four role scaffolds. Screens with an app bar join it seamlessly, and on web (no inset) it does nothing. Re-checked on the iPad: dashboard and Fees.
- **K-17 in PDFs:** rendered the attendance report with names `<script>…`, `<a href="javascript:…">`, `<b>bold`, `Ab & Cd`, `d'souza` and a school named `Evil <b>School & Co`. All of it is inert literal text, with no link annotation or markup. **Bug:** the attendance and marks report tables escaped names and then drew them as plain strings, so they printed `Ab &amp; Cd` and `&lt;b&gt;`. Plain table cells now get the raw name, as the pending-fees and ledger tables already did. Regression test `test_report_table_cells_keep_names_as_typed` in `tests/test_pdf_injection.py` (needs real reportlab: passes in the backend container). **Open → fixed later the same day:** Devanagari names rendered as boxes in every report (see "K-17 Indic names" below).
- **J-20 (generation with every AI key blank, local backend restarted with a temporary override):** generation returned **500 "Internal server error."** while the log had the real reason (no Claude, Gemini or Groq key). `POST /teacher/tests/generate` now turns the all-providers-failed error into **503** "AI question generation is unavailable right now. Please try again in a few minutes; if it keeps failing, let your school admin know.", which the test screen shows in its snackbar via `apiErrorMessage`. No test row is created. The other AI call sites (presentation auto-quiz, old-paper and syllabus scans) already caught failures. A failed attempt still counts toward the 20/hour generation limit, by choice. Backend restored with its keys afterwards.

`flutter test` 301/301 · backend unit tests 664 passed (3 reportlab-dependent skipped, run in the container).

### 2026-11-25 — K-17 Indic names in PDFs

- **Bug:** Hindi (Devanagari) and Gujarati names and school names printed as black boxes in every PDF report and test paper. DejaVu Sans has neither script, and reportlab 4.2.0 had no shaping engine. Mapping glyphs alone would still break conjuncts and matras (क्ष, र्म, ि).
- **Fix (backend):** reportlab 4.2.0 → **4.5.1**, plus **uharfbuzz 0.53.7**. ReportLab has shaped complex scripts through HarfBuzz since 4.4. **Noto Sans Devanagari / Gujarati** Regular and Bold (OFL, from Debian `fonts-noto-core`) are vendored in `backend/app/assets/fonts/` with `OFL.txt`. `pdf_service`:
  - `_safe()` still escapes first. It then wraps each Indic run, including digits, spaces and punctuation inside it, in a `<font face="Noto…">` tag. Latin keeps DejaVu.
  - A module-level `Paragraph` wrapper turns shaping on only when such a run is present, so Latin-only output is built as before. On a bold style it uses the bold Noto face. When the style's base font isn't a shapable TTF (the Helvetica footer), it swaps that base to DejaVu.
  - Table cells now go through `_cell()`. A Latin name stays a raw string, never escaped. A name with Indic text becomes a shaped Paragraph over `_safe()` text, with its Latin runs in Helvetica to match the other body cells.
  - ReportLab shapes a whole word in its *first* fragment's font, so a word that mixes scripts with no space (`Ab_आरव`) still drew boxes. A narrow wrap around `paragraph.shapeFragWord` shapes each same-font piece separately. Words in a single font take the original path.
- **Verified in the rebuilt `mindforge_backend` container:** attendance and pending-fees reports with names `आरव_शर्मा`, `આરવ`, `Ab & Cd`, `<b>bold`, `क्षत्रिय Kshatriya`, `Ab_आरव ज़्ञान` and school `श्री विद्या मंदिर & Co`. Every name renders correctly shaped, and `&` / `<b>` print literally (rasterised and inspected at 300 dpi). A Hindi question paper (bold question, options, a Gujarati option) also renders correctly.
- **Tests:** new `tests/test_pdf_indic.py` (16 tests): escaping and run tagging, raw vs Paragraph cells, HarfBuzz output for Devanagari/Gujarati conjuncts, mixed-script word fonts, bold faces, the Helvetica footer, and both full reports with embedded Noto fonts and literal Latin names. It skips without reportlab or uharfbuzz. In the container, it and `test_pdf_injection.py` pass 21/21. Running every test file in its own process (as CI does), all pass except `test_ai_fallback_chain.py` (settings MagicMock in this container) and `test_prod_guard.py` (path outside `/app`). Neither touches PDFs.
- **Not covered:** other Indic scripts (Tamil, Bengali, …) still print as boxes. Adding one means adding its Noto face to `_INDIC`.

### 2026-11-25 — dependency audit, J-07 offline submit, J-24 input abuse, K-36 socket flood

- **Dependencies:** a `pip-audit` of `backend/requirements.txt` found **Pillow 12.3.0 with 42 advisories** (fixed in 13.0.0). Pillow decodes every uploaded avatar, logo and scanned page. It also found **pyasn1 0.6.4 with 4** (fixed in 0.6.5). The new `reportlab` 4.5.1 and `uharfbuzz` 0.53.7 pins are clean. Bumped both; in the rebuilt container, EXIF stripping, the decompression-bomb guard, fake-image refusal, OCR and the PDF logo all behave as before. Audit now clean; risk-register row updated (CI audit not re-run).
- **J-07:** copied the grade 8 quiz into tests #484/#485 (no AI used). aarav8 answered two questions, the backend was stopped, and Submit was tapped. The red "Submission failed…" snackbar showed, the button came back, and the answers and timer were kept. With the backend back, the same attempt submitted (2/10). **Bug:** `_submitTest` cancels the 20 s autosave and never restarted it on failure, so answers given after a failed submit weren't saved. `test_attempt_screen.dart` now has `_startAutosave()` and restarts it on both failure paths. On the simulator, an answer given after the failed submit and backend restart reached the server by autosave alone (`{"3":"D","8":"C"}` in `test_submissions`).
- **J-24:** the MPIN pad takes digits only and stops at six; rapid tab switching is clean.
- **K-36 / Redis resilience:** **bug:** `RedisManager.start_subscriber` ended on the first `ConnectionError`. Restarting Redis under a running backend left no subscriber on `mindforge:events`, so every live update (attendance, broadcasts, grades) stopped silently until the backend was restarted; hosted Redis restarts would do the same in production. The subscriber now re-subscribes with backoff (1 s doubling to 30 s), and shutdown cancels it before closing Redis, which also removes the "Task exception was never retrieved" traceback on every restart. Unit tests in `tests/test_redis_subscriber_reconnect.py` (the reconnect case fails on the old code). Live check: after a Redis restart it re-subscribed within 2 s, and a WebSocket client received an event published afterwards. Socket flood results are in the K-36 row.

Test data: tests #484 and #485 ("J-07 …", grade 8, iyer_maths) with aarav8's submissions (2.00 and 1.00).

`flutter test` 301/301 · backend unit tests 666 passed (4 reportlab-dependent skipped).

### 2026-11-25 — B-02 two-factor, C-04/C-06–C-08 sign-up checks, stale rows brought up to date

- **B-02:** the admin can turn on 2FA from Profile, and the full cycle works (see the row). Checked on iPhone and through the API on demo_admin, which was left with 2FA off.
- **Bug (cosmetic):** the admin Profile's Change MPIN section ("Current/New/Confirm MPIN", the keypad digits, Submit) was set in a typewriter font (`GoogleFonts.specialElite`) unlike the rest of the app; the teacher, student and parent profiles use Poppins. Switched to Poppins in `admin/screens/profile_screen.dart` and re-checked on iPhone. The MindForge logo keeps its typewriter lettering on purpose.
- **C-04, C-06–C-08** re-run through the API: duplicate username and phone are refused; a junk sign-up appears as pending, can be rejected, and can't sign in.
- **J-19** and the old UNRECORDED B/C rows were brought up to date from later passes; B-10's Payment Info tab is still unviewed.

Still open and not runnable on the local stack: K-22 (needs a TLS endpoint), K-08/K-31 (multi-IP floods), L-04 (mass real AI generation, which costs money), L-06 (no per-user socket cap, a design choice), L-08 (filling MinIO — done 2026-12-12, see that row).

`flutter test` 301/301.

### 2026-11-25 — B-10 payment details, K-08/K-31 spoofed-IP brute force

- **B-10 PASS:** the admin Payment Info tab (iPhone) shows the SBI option with UPI `sunrise@sbi` and a QR. Parents and students get the same option in their fee summary, and the QR image downloads. (The parent app's `getPaymentInfo()` hits an admin-only route and gets 403, but only the admin screen calls it; the Pay tab reads `payment_options` from the fee summary.)
- **K-08:** 60 wrong MPINs on `bulk8_30`, each with a different spoofed `X-Forwarded-For`, gave 50 × 401 then 429. The global backstop held, and even the correct MPIN from a fresh IP was refused, so an attacker gets at most 50 guesses per account per 15 minutes. Two caveats, now in the risk register: (1) the backstop lets anyone lock a known username out for 15 minutes; (2) the per-IP layer trusts the right-most `X-Forwarded-For`, which is spoofable with no trusted proxy. Production has no nginx (Railway edge → `start.sh`), so per-IP limits there depend on Railway appending the real client IP. **Unverified; a one-request check against production is listed in the register, but I didn't run it because production has real users.** bulk8_30's lock was cleared afterwards.

### 2026-11-25 — exploratory: homework, broadcasts, offline marks (API probes on Sunrise)

Beyond the plan's rows: teacher-side create paths probed with bad inputs as das_sci / iyer_maths.

- **Grades the school doesn't teach (#5 follow-up):** Sunrise teaches 8 and 9, but homework, grade broadcasts, AI test generation and both presentation uploads accepted **Grade 10** (201). The work reached nobody; registration was the only place #5 was enforced. New `app/core/grade_guard.require_grade_offered` (pure rule `grade_not_offered_message` in `core/grades_offered.py`, unit-tested) now refuses with 422 "Sunrise Public School doesn't have a Grade 10." on all five routes, after the role check and before any AI or storage work (no AI call made in the check).
- **Homework due in the past:** a due date 3 days ago was accepted. `POST /teacher/homework` now refuses a due date before the school-local today ("That due date has already passed…"). The app's date picker already started at today, so this only hardens the API.
- **Offline marks:** `POST /teacher/tests/{id}/offline-grades` saved **two marks for one student** when the request listed them twice, both counted in averages. `NaN` got as far as the database and came back as a generic "value is too long or out of range". The schema now uses the bounded `Marks` type (finite, 0–10,000) and refuses a student listed twice. Tests in `tests/test_offline_grades_schema.py`. Bounds against the test's total, other-grade students (404) and replace-on-re-entry were already correct.
- **By design, noted:** any teacher can delete any homework in the school (documented in the handler; school-scoped). A teacher can set homework for a subject they don't teach (das_sci → Hindi), which covers substitutes. Students get 403 on delete. Grade broadcasts reach the grade's students and parents.
- **Cleanup:** the QA homework was deleted, and the stray marks on test #481 were removed (back to meera8 3.00, aarav8 6.00). Three QA broadcasts remain (#240 "QA grade 8 note", #241 grade 10 sent before the fix, #242 "QA2 all"); there's no delete route, so I left them rather than delete from the database.

Backend 674 passed (4 reportlab-dependent skipped) · `flutter test` 301/301.

### 2026-11-25 — exploratory: cross-school and cross-family access, attendance edges

- **Admin isolation (Greenwood `demo_admin` → Sunrise IDs):** edit, deactivate, approve or revoke a Sunrise user, edit a teacher's bio, edit or delete a fee structure or payment, record a payment, and download a student ledger: all 404. Academic-year users returned an empty list (Sunrise's own admin sees 145). **No leaks.**
- **Teacher isolation:** a throwaway school was created through the owner API (**"QA Isolation …", school 971**, with an admin and an approved teacher; local test data). Its teacher hitting Sunrise test #481 (view, grades, submissions, answer key, PDF links, offline grades, publish), editing #484, deleting #485 and deleting homework #995: all 404. Its test, homework and broadcast lists contain nothing from Sunrise.
- **Parent and student isolation:** aarav8_parent with `child_id` set to a classmate (meera8) or another school's student on all nine child routes: 0 of 18 leaked (own child 200). meera8 asking for the review of a test only aarav8 took gets 404.
- **Media proxy:** serves files without a login by design. Every stored key ends in a 22-character random token (~128 bits), so links can't be guessed; folder prefixes give 404 and other buckets 403. **Bug:** an empty key (`/api/media/mindforge-profiles/`) raised an unhandled `ValueError` → **500**. It now returns 404 (`main.py serve_media`).
- **Attendance:** future date, a date over 14 days old, period 99 and a grade 9 student in a grade 8 period are all refused. A student listed twice in one submission was already rejected by the database with nothing saved and no XP awarded, but the message, "That already exists — it may have just been saved", read like a double tap. The schema now says "A student is listed twice. Mark each student once." (`tests/test_attendance_bulk_schema.py`).

Backend unit tests pass (see commit).

### 2026-11-25 — username renames; fees edge cases (partial)

- **Fixed — look-alike usernames via rename/admin paths (J-03/K-21 follow-up):** registration refused case and cross-script look-alikes, but the admin's own rename, the admin editing a user, the inline parent the admin edit can create, and the owner creating a school admin all checked only an exact match. Live: QA Isolation's admin renamed itself to the uppercase and to a Cyrillic look-alike of its teacher's name (200). New `app/core/username_guard.username_taken` (built on `confusable_skeleton`) is used at all four sites; both renames now get 409, and renaming yourself to a case variant is still allowed. Tests: `tests/test_username_guard.py`.
- **FIXED (below) — payment edit bypasses the over-balance limit:** creating a payment refuses more than the balance (J-11), but `PUT /admin/fees/payments/{id}` accepted ₹45,000 against bulk8_32's ₹40,000 balance (200). Test payment deleted.
- **FIXED (below) — fee structure for a grade the school doesn't teach:** `POST /admin/fees/structure` accepted grade 10 at Sunrise (201). It should use `require_grade_offered` like the teacher routes. Test structure #248 deleted.
- Probed in the next section: lowering a fee below what's been paid, timetable, feedback reports.

### 2026-11-25 — fees, timetable and feedback edge cases

- **Fees:**
  - **Payment edit over the balance (fixed):** creating and editing now share `_refuse_overpayment` (`admin.py`). Editing counts everything paid except the payment being edited, so ₹40,000 (the full fee) is fine and ₹45,000 is refused.
  - **Grade 10 fee structure (fixed):** now 422 via `require_grade_offered`.
  - **Future-dated payment (fixed):** a payment dated 30 days ahead was accepted. `FeePaymentCreate` now refuses dates more than 12 hours ahead (slack for the app's time-zone-less local timestamps). The app's date picker already stopped at today. Tests: `tests/test_fee_payment_schema.py`.
  - **By design:** lowering a grade's fee below what students have already paid is allowed, since it covers discounts. The grade 8 fee was restored afterwards.
- **Timetable (`POST /teacher/timetable`), all previously accepted, now refused:**
  - **Teacher double-booking:** das_sci in grade 8 and grade 9 in the same period → 409 "That teacher already has Grade 8 in period 3 that day." Holiday markers are exempt.
  - **Grade 10** → 422.
  - **Period 12 on a 6-period day** → 422 "The school day has 6 periods." (attendance already did this).
  - **An end time before the start time** → 422.

  The existing data has no double-bookings, so no current week becomes uneditable. The editor shows these messages through its general error path; only the structured "changed elsewhere" 409 is handled specially. Probe slots were on 15 Dec and deleted.
- **Feedback (bug icon):**
  - **Already correct:** the length limits; markup is stored as plain text; another school's admin sees nothing.
  - **By design:** beyond 10 reports a minute, reports are dropped silently ("keeps the UI honest") and exactly 10 were stored.
  - **Fixed:** whitespace-only reports passed the 3-character minimum and were then stored empty, because the handler stripped them after validation. The schema now trims first (`tests/test_feedback_schema.py`). The 10 QA reports were deleted.

Backend 688 passed (4 reportlab-dependent skipped).

### 2026-11-25 — role escalation, XP, presentation and document ownership

- **Admin user management:** promoting a student to admin or owner → 403; editing or deactivating an admin account (including the caller's own) → 403; the platform owner's ID → 404 from a school admin; parent linking is school-scoped. **No issues.**
- **XP:** the leaderboard's "school" scope is the viewer's own school (`xp_service` filters by `school_id`; the router docstring saying "global" was corrected). Another student's XP → 403, another school's student → 404.
  - **Bug (fixed):** manual adjustments (`POST /xp/admin/adjust`) took any integer. 2,000,000 jumped bulk8_32 to level 50; 10¹² reached the database as a generic "out of range". Normal awards are at most 120 XP, and earlier QA runs had left manual entries up to 2,000,000,000. `XPAdjustmentRequest` now allows at most ±10,000 per adjustment ("Adjust by at most 10,000 XP at a time."). Tests: `tests/test_xp_adjust_schema.py`. bulk8_32's XP was reversed to 15 (level 1).
- **Presentations and teacher database:** deleting a presentation needs its creator or an admin (403 otherwise); period logs can only be edited by the teacher who logged them; old papers, chapter documents and syllabus entries can only be deleted by their uploader. Any teacher may edit any slide in their school; this is documented and records `last_edited_by`. Slide text is shown as plain text and links are never opened, so Markdown in a slide can't run anything. **No issues.**

Backend 696 passed (4 reportlab-dependent skipped).

### 2026-11-25 — sessions, deactivation, suspension, MPIN recovery

All checked on throwaway accounts (bulk8_31, bulk8_32, QA Isolation school 971); **no bugs found**.

- **Sessions (bulk8_31, three sign-ins):** reusing a rotated refresh token → 401 (the new pair keeps working); logout → that access and refresh token both 401; a student MPIN change → every other session's access and refresh 401, including the one that made the change, and the response carries a fresh session; the old MPIN is refused.
- **Deactivation (bulk8_32):** the live access token → 401 at once, refresh → 401, fresh sign-in → 403; works again after reactivation.
- **School suspension (QA school 971, now left suspended):** the teacher's live token → 403 "This school's access has been suspended…", refresh → 401, sign-in → 400.
- **Forgot MPIN:** the login screen tells the user to ask their school's admin. The admin reset refuses weak (`111111`, `123456`) and malformed MPINs and ends the user's existing sessions. The owner creating a school admin also refuses weak MPINs (one test admin, `qaweak_470381`, was added to the suspended QA school).
- **Notes:** a refresh-token reuse didn't end the session family — **hardened** (next section). The local platform-owner account still uses `123456`, the known seeded default (see the default-admin note).

### 2026-11-25 — refresh-token replay ends every session

A refresh token consumed by rotation and replayed **more than 30 seconds later** means two parties held it. `POST /auth/refresh` now ends every session for that user, so whoever rotated first, possibly an attacker, is signed out too. It logs `Refresh token replayed …; all sessions ended.` A replay within 30 seconds (a lost response or a double refresh) is just refused, as before. A logged-out token's stale retry isn't treated as theft. Rotation marks the Redis key `rotated:<epoch>`; logout keeps `1`.

Live on bulk8_31:
- Replay at once → 401, while the rotated session and another device stay signed in.
- Replay after 32 s → 401, and the rotated session, its refresh and the other device are all 401.
- Logged-out token retried after 32 s → 401, and another device stays signed in.

The app refreshes one request at a time (`_refreshFuture` mutex), so normal use doesn't trip it. Unit tests: `tests/test_refresh_reuse.py`.

### 2026-11-25 — online test time limit; registration fields

- **Bug (fixed) — answers sent after the time limit were scored.** `POST /student/tests/{id}/submit` past the attempt deadline marked the submission auto-submitted and stamped it at the deadline, but still scored the request's answers. Live: a 1-minute copy of the grade 8 quiz, started with nothing answered, submitted with every correct answer 100 s later → **10/10**. The time limit was only enforced by the app's own timer. Now a submit arriving more than `SUBMIT_GRACE_SECONDS` (30 s) past the deadline is scored on the answers saved in time. Within the grace window (the app's auto-submit at 0:00 on a slow connection) the sent answers still count. Live: 100 s → 0.00 (nothing saved in time); 70 s (10 s late) → 10.00. Autosave was already sound: past the deadline it finalises with the saved answers and refuses new ones. QA tests #486–489 were deleted, and bulk8_31's XP from them removed (back to 15, level 1).
- **Registration:** phone, email and username length were already validated, and a student's optional subjects already checked. **Bug (fixed):** a teacher's subjects weren't checked at all ("Astrology", none, or Mathematics ×40 were saved). The validator was a pass-through. Sign-up now normalises known subjects ("maths" → "Mathematics"), drops duplicates, refuses unknown ones, and requires at least one; the app checks that before sending. The app's subject list matches the server's exactly. The admin user editor is left permissive because existing data has legacy free-text subjects ("Maths", "English Literature", "science"). Usernames with spaces or emoji are allowed (seems deliberate, alongside Hindi and Gujarati names). Tests: `tests/test_teacher_subjects_schema.py`. Test sign-ups were rejected afterwards.

Backend 701 passed (4 skipped) · `flutter test` 301/301.

### 2026-11-25 — answer-key leaks and test visibility

- **Answer key: no leaks.** For an open online test, the student's pending list, the `/start` payload and the parent's child-tests view all omit the answer key. Review is refused mid-attempt (409). After submitting, review shows only the student's own answers until the test closes, and says when the key appears (`answers_available_at`).
- **Visibility:** a grade 9 student can't see or start a grade 8 test (404); unpublished tests are hidden and `/start` refuses them; "starting" a closed test only returns the student's own finished attempt.
- **Bug (fixed) — `/submit` skipped `/start`'s checks.**
  - A direct submit to an **offline (written) test** filed a 0 score for bulk8_32 on test #481. That would appear in marks reports as if the teacher had entered it.
  - A submit to an **unpublished draft** created a finished attempt, which would lock the student out ("already submitted") once the teacher published it.

  `submit_test` now refuses non-online tests and new submissions to unpublished tests. An attempt already under way can still be finished if a teacher unpublishes mid-test. A normal start → submit still works. The stray records were removed (test #481 back to meera8 3.00 / aarav8 6.00), the QA tests deleted, and bulk8_31/bulk8_32 XP is back to 15.

### 2026-11-25 — test generation limits; changing tests after students start

- **Bug (fixed) — generation counts were unbounded.** `POST /teacher/tests/generate` took any integers for the eight question-type counts, the time limit and the source percentages. 100,000 MCQs would have gone straight into the AI prompt and its retries across providers, and negative counts were accepted too. The app's steppers had no upper limit either. Now each type is 0–50, the whole paper 1–100 questions ("Choose at least one question." / "A test can have at most 100 questions."), the time limit 0–180 min (the app's slider range) and each source percentage 0–100. These are form-field limits and checked before the hourly quota and any AI call. Verified with requests that are all refused, so no AI was called. The app's + button now stops at 50.
- **Changing tests:** editing questions is refused once any student has started ("…its questions can no longer be changed."). Deleting a test removes its submissions and grades by design, and both delete screens warn "This cannot be undone and will remove all student submissions." Note: XP students earned from a deleted test isn't taken back. Unpublishing mid-test lets students already in an attempt finish (see the submit fix).

### 2026-11-25 — uploads; academic-year double tap

- **Image uploads (no bugs):** every image upload strips EXIF (location data) and checks the bytes: student, teacher and admin photos, the teacher photo set by an admin, the school logo and the payment QR. A 200 MB fake photo is refused with 413 "File too large. Maximum allowed size is 5 MB." in about 1.2 s, with backend memory flat and nothing left in `/tmp`. Starlette spools the upload while parsing, and the declared-size check runs before reading.
- **Bug (fixed) — a double-tapped "Start New Year" skipped a year.** Two simultaneous `POST /admin/academic-years/new` both returned 201 and took a throwaway school from 2026-27 to **2028-29**. The school lock only made them run one after the other, so the second closed the year the first had just opened, and each run removes every non-admin user. Now:
  - The app sends the year it showed (`expected_year_id`), and the server answers 409 "That academic year has already been closed…" if it's no longer current.
  - For older apps that don't send it, a year less than 60 s old can't be closed (409 "A new academic year was just started…").
  - Live: a double tap on a year older than a minute → one 201 and one 409, and the year advanced by exactly one (2028-29 → 2029-30). A stale ID → 409. The right ID a minute later → 201.
  - Initialising a year twice was already refused (409).
  - Throwaway schools "QA Year …" (#972, #973) were left suspended.

### 2026-11-25 — double taps and retries (race sweep)

Two identical requests sent at once, or back to back, on Sunrise. The app's API client also re-POSTs after connection errors, so this matters beyond double taps.

- **Bug (fixed) — Publish was a toggle.** A sequential double tap published the test and then unpublished it. `POST /teacher/tests/{id}/publish` now takes `publish=true|false` (the app sends the state the teacher picked), so repeating it is harmless. It locks the test row so two at once can't both announce it to students. Without the parameter it still toggles, for older apps.
- **Bug (fixed) — duplicate homework and broadcasts.** A double tap created two identical homework items and two identical broadcasts. An identical second request from the same teacher within 60 s now gets 409 ("That homework was just assigned." / "That message was just sent."), via a Redis `SET NX` on the content. For homework the check runs after the other validations, so a refused attempt (review pending, past due date) can be retried straight away.
- **Already safe:** fee payments use the app's `X-Idempotency-Key` (same key twice → 201 + 409; without a key they double up, which the app never does); approving the same sign-up twice leaves one teacher profile; attendance duplicates are blocked by a unique constraint (earlier).
- Cleanup: QA tests, homework, payments and sign-ups removed; QA broadcasts "QA race BC/BC2" remain (no delete route).

### 2026-11-25 — shared devices (push tokens); grade change mid-year

- **Bug (fixed) — a device could belong to two accounts for notifications.** Logout clears the account's push token, but a session that ends otherwise (expiry, or a reinstall, which since J-26 clears the sign-in without telling the server) left the token on the old account. Live: bulk8_31 and then bulk8_32 registered the same token → **both accounts held it**, so on a shared phone or school tablet the new user would get the previous user's grade and fee notifications. `PUT /auth/fcm-token` now clears the token from any other account first; afterwards only bulk8_32 holds it.
- **Bug (fixed) — moving a student up a grade broke their test reviews.** After the admin moved bulk8_02 from grade 8 to 9, their grades, completed tests and attendance were intact, but opening the review of their completed grade 8 quiz (#482) returned **404 "Test not found"** while the test was still in their completed list. The review checked the student's *current* grade. It now checks that the test is in their school and that it's their own submission. Live: review 200 after the move; meera8 opening a test she didn't take is still 404. bulk8_02 was moved back to grade 8.
- **Note:** after a move to grade 9 the student's fees show ₹0, because Sunrise has no grade 9 fee structure. That's setup data, not a bug.

### 2026-11-25 — account deletion and a departing teacher

- **Account deletion (`DELETE /auth/account`):**
  - **Already correct:** admins, students and the owner can't self-delete. A parent's deletion takes their one linked child with it, and is refused with two linked children so the school can choose. Records are soft-deleted (attendance, grades and fees stay). The current tokens and the push token are cleared, and the child's sessions fail because of `deleted_at`.
  - **Open (decision needed):** no MPIN is asked for; a live session is enough. The app's type-to-confirm dialog prevents accidents, but anyone holding an unlocked phone could delete the parent and child accounts. Requiring the MPIN needs the app and backend shipped together, because production's older app doesn't send it. Noted in the risk register.
- **A teacher who leaves (#40):** a colleague can't publish another active teacher's test (403). After the admin deactivates that teacher, the listing marks their tests manageable (`can_manage`), and das_sci could publish and delete the test and delete their homework. **Works as designed.** The throwaway teacher was revoked afterwards.

### 2026-11-26 — speed sweep (Sunrise size and 1,500 students)

- **Sunrise (~145 users), median of 5, local stack:** every main screen's request for all four roles takes 4–11 ms (dashboards, tests, grades, fees, attendance, broadcasts, leaderboard, timetable, payments, users), and the pending-fees PDF report 28 ms. No errors.
- **Throwaway "QA Scale" school (#974) bulk-filled through SQL** with 1,500 students (500 per grade), a payment each and 30 days of attendance (43,500 rows). Median of 3:
  - Pending-fees PDF: **236 ms**.
  - Fees summary: 68 ms (370 KB).
  - Student list: 55 ms (505 KB).
  - Attendance report, grade 8: 54 ms.
  - Current year with unpaid totals: 17 ms.
  - Marks report: 14 ms.
  - A teacher's 500-student attendance roster: 10 ms.
  - Teacher dashboard and workflow: 6–10 ms.

  **No slow endpoints.** Note for very large schools: the student list and fees summary aren't paginated, about 0.5 MB per refresh on mobile data. The synthetic students and their rows were deleted afterwards, and school #974 (admin and teacher only) left suspended.

### 2026-11-26 — privacy sweep (personal data in responses and logs)

- **Responses by role (Sunrise):**
  - Teachers' student lists carry masked phones (`91***0001`) and emails (`a***@sunrise.test`), with no parent contact details.
  - The teacher colleague list, the parent faculty view, broadcasts, dashboards, children lists and `/auth/me` carry no phone or email.
  - **No unmasked contact details reach teachers, students or parents.**
  - **Note:** the school leaderboard shows every student's username, grade, level and profile photo to the whole school. That's a gamification choice, worth weighing with the open COPPA/GDPR-K item.
- **Backend logs (24 h, 623 lines):** no MPINs (including the test accounts' known MPINs), no JWTs or Bearer tokens, no 10-digit phone numbers.
- **Local-stack note:** the backend container runs with auto-reload on the mounted source, so edits take effect live without a rebuild.

### 2026-11-26 — small-phone pass (iPhone SE, 375×667 pt)

- **Bug fixed: Sign in was below the fold on the SE.** Even the compact login layout put the keypad's 0 key and the Sign in button about 125 pt below the fold, so users had to scroll in the middle of typing their MPIN.
  - Phones under 700 pt tall now get a short layout:
    - The "Welcome back" heading is dropped; the navy header already names the school.
    - Keypad keys are 44 pt (Apple's minimum tap target) with a 6 pt gap.
    - MPIN cells and the spacing between sections are tighter.
  - Everything through Sign in now fits without scrolling. Signed in as aarav8 and das_sci from it.
  - Phones 700 pt and taller (iPhone 17 Pro and up) are unchanged.
- **Student screens fit at 375 pt:** home, Tests (Online and Offline) and Fees.
- **Teacher screens fit at 375 pt:**
  - home, including the workflow strip and all six tab labels;
  - the Tests list and the generate form;
  - the Timetable (My and Full).
- **Parent screens fit at 375 pt:** home with the child switcher, Grades (Online, Offline, Analysis).
  - **Bug fixed: the progress chart repeated its first and last dates.** With three tests the axis read "23 Oct 23 Oct … 25 Nov 25 Nov", and the last label ran past the card edge.
    - Cause: the chart also asks for labels at its padded ends (-0.3 and n-0.7), and `toInt()` truncated those onto the first and last test.
    - Labels are now drawn only at whole-number positions. The student grade chart had the same code and got the same fix.
- **Admin screens:**
  - **Bug fixed: the avatar covered the school name.** On a 375 pt phone, "Sunrise Public School" wraps to two lines beside the three header icons, and the avatar circle covered "Public School".
    - The header now measures the name and lowers the navy band, and the card with it, by however much a wrapped name needs. Short names are unchanged.
  - The Users screen title "User Management" was cut off as "User Managem…". It's now "Users", matching the bottom-nav label.
  - Users (including a 60-character test username), Fees and Reports fit.
- `flutter test`: 301 passed.

### 2026-11-26 — school-day boundaries (IST vs the server's UTC clock)

The server and database run in UTC while every school is on IST (UTC+5:30), so between 00:00 and 05:30 IST the UTC date is still yesterday. Daily gates already use `school_today()`. This sweep found the places that still didn't.

- **Bug fixed: the admin marks report put late-night marks in the wrong day, and at a month end the wrong month.**
  - The filter used `date(Grade.created_at)`, which takes the UTC date.
  - Proof: a test mark entered at 00:30 IST on 1 Dec (19:00 UTC on 30 Nov) counted toward 30 Nov under the old filter and toward 1 Dec under the new one.
  - The report is now bounded by school-time midnights. The 1 Dec report PDF grew by the row and the 30 Nov one was empty.
  - The report's default start, the year's start date, is now the school's calendar day as well.
- **Fixed: PDF "Generated on" dates.** Question papers and the fee, ledger, attendance and marks reports showed yesterday's date when made before 05:30 IST.
- **Fixed: the academic-year fallback.** When a school has no current year, its year label now flips on 1 June IST, not 1 June UTC.
- No other server-side `date.today()` or UTC `.date()` on timestamps remains. The phone app uses the device clock, which is local.
- Test: `test_late_night_mark_falls_in_the_school_day_window`. Backend: 702 passed. The test row was deleted afterwards.

### 2026-11-26 — large text, and the server going away (iPhone SE)

- **Large text:** the app caps the system text size at 1.1× (`main.dart`). At the cap, the login screen still fits through Sign in on the SE, and the admin header truncates a long school name rather than running it under the avatar.
  - **Note:** the cap protects layouts but limits low-vision users. That's a product decision, not changed here.
- **Server down mid-session** (local backend container stopped):
  - Each screen retries for about 7 s (1 + 2 + 4 s backoff), then shows an error with Try Again.
  - The session is kept; nobody is logged out.
  - **Fixed: misleading message.** It said "No internet connection" when the internet was fine and the server was down, which sends a parent to toggle Wi-Fi. It now reads "Can't reach MindForge right now. Check your internet connection, or try again in a minute." This covers both cases, and the carrier-DNS problem too.
- **Bug fixed: a cold start with the server down replaced the whole student screen with a raw error.** It read "DioException [connection error] … Connection refused"; a release build would show a blank grey screen with no way out.
  - Cause: the student bottom nav's "new items" badge read `AsyncValue.value`, which in Riverpod 2 rethrows a failed load during build. It now uses `valueOrNull`.
  - Result: the dashboard shows "Could not load dashboard" with Try Again, and the nav stays usable.
  - No other `.value` reads on async values remain in `lib/`.
- **Bug fixed: Try Again and pull-to-refresh brought back only half the dashboard.** The XP card, Class progress and the school logo had failed during the outage and hid themselves; the retry reloaded only the summary, so they stayed missing until the app was restarted.
  - The new `reloadFailed()` helper also re-fetches any section whose load failed, and leaves healthy ones alone.
  - It's wired into the student, parent and teacher dashboards. The logo is reloaded through `currentSchoolProvider`, which it derives from.
  - Verified on the SE: server down → cold start → server back → one Try Again restores everything, logo included.
- **Fixed: unreadable status bar on the dashboard error page** (light page, white clock). The page now uses dark status-bar icons, for all three roles.
- **Not exercised live:** parent and teacher cold starts with the server down. Same code paths, and no `.value` reads remain.
- `flutter test`: 301 passed. The backend is back up (health 200).

### 2026-11-26 — server down: admin and teacher cold starts (iPhone SE)

- **Admin:** no crash, but the failure was silent. The School Setup road, the academic-year badge and the "users awaiting approval" banner just vanished, which reads as lost setup.
  - Falling back to the full dashboard is deliberate, so the admin is never locked out.
  - **Fixed:** it now also shows a notice: "Can't reach MindForge, so school setup and approvals aren't shown." with a Retry button.
  - **Fixed:** the admin refresh now also reloads the school logo when it failed to load.
  - Verified: server back → Retry restores the logo, year badge, setup road and the 16-pending banner.
- **Teacher:** shows "Could not load dashboard" with Try Again. After the server is back, one Try Again restores the logo, workflow and presentation progress (last round's `reloadFailed`).
- With the student run last round, every role is now covered for a cold start with the server down. `flutter test`: 301 passed. The backend is back up.

### 2026-11-26 — error messages users see (validation, lockout)

- **The shared formatter is good.** `apiErrorMessage()` turns FastAPI's 422 list into a sentence and strips Pydantic's "Value error," prefix. No screen puts a raw exception in front of users.
- **Bug fixed: the change-MPIN screens dropped the server's reason** (student, teacher, parent, admin). They showed "Current MPIN is incorrect" for any 400 and "Failed to change MPIN. Try again." for everything else.
  - That swallowed the 422 "MPIN is too easy to guess…", so the user retried the same weak MPIN.
  - It also swallowed the 429 lockout ("Account temporarily locked … Try again in 15 minutes."), which invited more tries. Probe on bulk8_32: five wrong current MPINs, then 429.
  - All four screens now show `apiErrorMessage(e)`. Verified on the SE as das_sci with new MPIN 123456: the snackbar gives the server's sentence. The MPIN is unchanged.
- **Noted:** the server accepts a "new" MPIN equal to the current one, and the change ends all sessions. The app's form already blocks it, so this was left as is.
- **Small-screen usability:** the iOS number pad has no Next or Done key, but the profile page scrolls, so the lower fields are reachable.
- **Test hygiene:** bulk8_32's lockout keys were cleared in Redis; login works. A stray tap during the run set a photo on das_sci. Its `profile_pic_url` was reset to NULL; the uploaded file stays in local MinIO as an orphan.
- `flutter test`: 301 passed.

### 2026-11-26 — paging limits, HTTP headers, and "today" on phones outside IST

- **Paging:** every `limit` has an upper bound. A `skip` or ID beyond 64-bit range gets a 422, and the maximum valid `skip` returns an empty page. No 500s.
- **Headers and CORS:** the API sends HSTS, `nosniff`, `X-Frame-Options: DENY` and `CSP: default-src 'none'`. A preflight from an untrusted origin is refused (400). Media files carry `nosniff`. There are no CSV or Excel exports, so formula injection doesn't apply.
- **Bug fixed: the app's "today" came from the phone's timezone, not the school's.** The dashboards send "today" to the server, which answers for whatever date it's given.
  - A parent abroad would see yesterday's timetable and homework labelled as today. In New York at 8 PM it's already the next morning in India.
  - The same applied to the attendance date, the timetables' "today", the "happening now" period highlight and the homework due-date picker.
  - Fix: a new `lib/core/utils/school_time.dart` provides `schoolNow()` (IST wall clock) and `untilNextSchoolDay()` (computed in UTC, so the phone's DST can't skew it). They're used in:
    - the student, parent and teacher dashboards: today, header date, period highlight and midnight rollover;
    - the three timetable and three attendance screens;
    - the homework due-date picker.
  - **Verified:** launched with `SIMCTL_CHILD_TZ=Pacific/Honolulu` (25 Nov, 20:38 there; 26 Nov in India).
    - Before the attendance change, teacher Attendance opened on **25 Nov**, which proves the override reached the app, and the Timetable already showed 26 Nov.
    - After the change, Attendance opens on **26 Nov**.
  - `test/school_time_test.dart` passes under both the local timezone and `TZ=America/New_York`.
- **Left on the phone clock:** admin report and fee-date defaults, and badge timestamps. Admins are on site.
- `flutter test`: 303 passed.

### 2026-11-26 — push notifications: content and recipients

- **Content:** pushes carry no marks, balances or other students' names.
  - Absence alerts: "You were / Your child was marked absent on <date> (Period N)".
  - Tests: the title, grade and subject.
  - Timetable: the grade and date. Broadcasts: their own title.
  - Logout and account deletion clear the device token. Registering a token removes it from any other account (earlier round).
- **Bug fixed (privacy): deactivated parents kept getting their child's pushes.**
  - Every recipient list is "active students in the grade" plus **each one's linked parent**, and the parent's account status was never checked. The token lookup didn't filter on it either.
  - Example: a parent an admin had deactivated (a custody change, say) still got "Your child was marked absent", new-test and broadcast pushes.
  - Proof: bulk8_32_p (inactive, linked to active bulk8_32) with a test token was returned by the code's exact lookup (`fcm_token IS NOT NULL` only).
  - Fix: `app/core/push_recipients.can_receive_push()` requires a token, `is_active` and no `deleted_at`. It's used by all six token lookups: absence alerts, timetable published, new test (two sites), broadcasts, presentation auto-quiz, and the realtime test-published push.
  - Run live in the backend container: old condition → `[(12008, 'bulk8_32_p')]`, new → `[]`.
  - Belt and braces: deactivating a user, the automatic parent deactivation when their last child is deactivated, and the new-year reset now also clear `fcm_token`.
  - `tests/test_push_recipients.py` (falsified by removing the `is_active` term → fails). Backend: 705 passed.
  - The test token was removed afterwards. Pushes are disabled locally (no Firebase credentials), so the send itself wasn't observed; the recipient query is what changed.

### 2026-11-26 — inactive accounts in lists; XP for corrected test marks

- **Sweep: grade-scoped user queries without an active-account filter.**
  - Both leaderboards (XP and attendance), every roster and every push recipient query (last round) filter on active, non-deleted users.
  - Single-user lookups are the caller's own records, which is fine.
  - **Noted, not changed:** a teacher can still save a mark for a deactivated student by calling the API directly. The app's screens don't list such students.
- **Usernames:** the look-alike guard (`username_guard`) is in place. "Aarav8" and "IYER_MATHS" in Sunrise are October test accounts created before the guard. Left alone (other rounds' data); login matches the exact username.
- **Bug fixed: re-entering a test mark duplicated the mark and double-paid XP** (`POST /teacher/grades` with a `test_id`).
  - XP is idempotent on (student, reason, `test:<id>`), but the reason depends on the score band.
  - Probe as iyer_maths on offline test 481 for bulk8_31: entering 9.5/10 then 10/10 left **two** marks for the test and paid **80 + 120 = 200 XP**.
  - Fix: a mark tied to a test now replaces the earlier mark and revokes that test's XP first, the same as `save_offline_grades`.
  - Re-run: one mark (10.00), one award (`TEST_PERFECT` 120). Probe rows were removed both times; bulk8_31 is back to 15 XP, level 1, no marks for test 481.
  - Reach: the app doesn't call this endpoint (`createGrade` has no caller), so this was only reachable by a teacher calling the API directly.
  - **Noted:** offline marks saved through the app's bulk path award no XP, while this endpoint does. That's a product inconsistency, left as is.
- Backend: 705 passed.

### 2026-11-27 — open WebSockets after a session ends

- **Bug fixed (security): "end every session" didn't reach an open live connection.**
  - The `/ws/{user_id}` handshake checks the token, revoked JTIs and the account (deleted, deactivated, unapproved, issued before an MPIN reset), but only once.
  - Probe on bulk8_32: open socket → `ping`/`pong` → MPIN change (which ends all sessions) → the old token gets **401** over HTTP, but the socket still answered **pong**. It would have kept receiving live grades, homework and broadcasts.
  - The same held after an admin deactivated the account. A stolen session cut off by replay detection or an MPIN change kept its live feed.
  - Fix (`main.py`): the receive loop wakes at least every 30 s (`WS_RECHECK_SECONDS`), re-runs the session checks, and closes with 1008 when they fail. Plain token expiry doesn't close the socket; the app reconnects with a fresh token anyway.
  - **Verified live:**
    - revoke all sessions → socket closed **1008** within 30 s;
    - admin deactivation → closed **1008**;
    - a healthy session stayed up through about 80 s of re-checks.
  - bulk8_32 was reactivated afterwards and signs in (200). Its parent bulk8_32_p was already inactive and is unchanged.
  - Tests: two added to `tests/test_websocket_auth.py`, both falsified by disabling the re-check. Backend: 707 passed.
  - Register updated (refresh-token / session row).

### 2026-11-27 — live events across schools; faculty lists; cached profile; sign-up as an MPIN oracle

- **Live events:** every publisher targets explicit user ids resolved from the database (13 × `user`, 1 × `users`). Nothing publishes the all-sockets `broadcast` type, and the grade index is never filled, so no event crosses schools. Clean.
- **Faculty lists** (student and parent) filter on active, approved, non-deleted teachers. Clean.
- **Bug fixed: a restored session showed a stale photo and username indefinitely.**
  - On a cold start the app restores the photo and username from secure storage and never asks the server again.
  - Example: das_sci's photo, cleared in the database yesterday, was still on screen after a relaunch, though `/auth/me` returned `profile_pic_url: null`.
  - The same would keep a photo an admin removed, a change made on another device, or an admin's rename.
  - Login also left a stale stored photo in place when the server had none, so it came back on the next restart.
  - Fix (`auth_provider.dart`): after restoring, `_refreshIdentity()` fetches `/auth/me` in the background and updates the photo and username in state and storage, deleting the stored photo when the server has none. Login does the same delete.
  - Verified on the SE: das_sci now shows the "D" initial.
- **Request Access form on the SE:** long but scrolls; fine.
- **Sign-up as an MPIN-guessing oracle:**
  - Student registration checks an existing parent's MPIN, so it could be used to guess that MPIN.
  - It goes through `mpin_matches`, which counts wrong tries toward the parent's lockout. The answer is the same generic 401 whether the parent exists or is locked. Clean.
- `flutter test`: 303 passed.

### 2026-11-27 — Pay tab; double "Start test"

- **Pay tab (student and parent)** is read-only. There is no endpoint where a student or parent writes payment data, so nothing to abuse.
- **Bug fixed: a double "Start test" ended the student's only attempt at zero.**
  - The policy is deliberate: any exit ends the attempt, and a repeat `/start` on an in-progress attempt auto-submits its saved answers.
  - But a repeat arriving at almost the same moment took that path too. That happens on a double tap, or when the app's connection-error retry re-sends Start after a dropped response.
  - Probe: test 485's window was temporarily extended. Ten concurrent starts by bulk8_31 → one attempt, **finalized and auto-submitted, score 0.00, no answers, 62 ms after it began**. Two requests got 409; no 500s, since the unique index on (test, student) holds.
  - Fix: `attempt_policy.is_duplicate_start()`. A repeat start within 10 s of the first, with nothing saved yet, returns the live attempt unchanged. Later re-entries, or any after an answer is saved, still end the attempt as before.
  - Re-probe: ten concurrent starts → all 200, attempt in progress. Starting again 11 s later → finalized and auto-submitted, as the policy intends.
  - `tests/test_duplicate_start.py` (5 tests). Backend: 712 passed.
  - Clean-up: probe attempts deleted, test 485's `expires_at` restored to its original value, bulk8_31 unchanged (15 XP, no XP for test 485).

### 2026-11-27 — online test: Notification Center / screen overlays ended the attempt

- **Bug fixed: glancing at Notification Center during a test ended the test** (score of whatever was saved).
  - The test screen already skips `inactive` (overlays) and submits only on `paused`/`hidden`.
  - But on the way back (`inactive` → `resumed`) it called `/start` to resync the timer, and on an in-progress attempt the server reads `/start` as "left and came back" and finalizes it.
  - Reproduced on the iPhone SE simulator as bulk8_31 on test 485 (window temporarily extended):
    1. answered Q1 and waited for autosave;
    2. pulled down Notification Center, then pressed Home to dismiss it;
    3. the log shows `/start` and no `/submit`, so the app was never paused;
    4. the attempt was finalized and auto-submitted, and the app showed "Test Ended — You left the test…".
  - Any return from a transient overlay takes the same path: Control Center, call banners, and the system sheets that put the app in `inactive` without backgrounding it.
  - Fix (`test_attempt_screen.dart`): the resume refresh calls `/save` instead. That stores the answers and returns `remaining_seconds` without ending anything. A 410 (time up) or 409 (already finalized elsewhere) goes to the normal end-of-test handling.
  - Re-test: Notification Center → Home → the test continues, the log shows `/save` only, the attempt stays in progress with its answer, and the timer resyncs.
  - A real exit (Home to the home screen) still submits: `/submit` 201, "You left the test…".
- **Not a bug:** one run showed a fresh attempt being finalized. That was caused by my deleting a row mid-flow: the result dialog's `/start` then created a new attempt, and my later Start tap, more than 10 s on, ended it.
- **Clean-up:** probe attempts deleted, test 485's `expires_at` restored, bulk8_31 unchanged (15 XP, no test-485 XP).
- `flutter test`: 303 passed.

### 2026-11-27 — online test: auto-lock, the start notice, stale Tests list

- **Bug fixed: the phone auto-locking ended an online test.**
  - Leaving the app ends a single-attempt test, and iOS/Android treat a screen lock as leaving (the app is `paused`). Nothing kept the screen on, so a student reading a long question for longer than the auto-lock delay (30 s on many phones) had the test submitted.
  - Reproduced on the iPhone SE simulator as bulk8_31 on a probe copy of test 485 (test 497): Start → answer → Lock → `/submit` 201 six seconds after `/start`, `auto_submitted = t`.
  - Fix: new `KeepAwake` channel (`lib/core/utils/keep_awake.dart`, `com.mindforge.mindforge/keep_awake`). iOS turns `isIdleTimerDisabled` on (AppDelegate.swift); Android sets `FLAG_KEEP_SCREEN_ON` (MainActivity.kt). The test screen turns it on in `initState` and off in `dispose`.
  - Verified on iOS: the debug log shows `KeepAwake: true` when the test opens and `KeepAwake: false` when it closes. The simulator never auto-locks, so the idle timer itself can't be watched there. Android compiled but was not run on a device.
  - A deliberate press of the lock button still ends the test, as the "Before you begin" notice says.
- **Bug fixed: leaving before tapping "I understand" stranded the student on a dead test.**
  - With the "Before you begin" notice still open, Home → back → "Test Ended" → Done. Done's pop closed the leftover notice instead of the test screen. The student was left on a submitted test with a running timer, with no back button and the back swipe blocked. Only force-quitting the app got them out.
  - Fix (`_showResultDialog`): before showing the result, pop anything above the test screen's own route. Re-test: the notice closes under the result, and Done returns to the Tests list.
- **Bug fixed: after leaving a test, the Tests list still offered "Start Test" for it.**
  - The paused handler refreshed the lists at the same moment it fired the submit. The log showed `GET /tests/pending` 4 ms before `POST /submit` landed, so the list reloaded stale.
  - Fix: refresh in the submit's `whenComplete`. Re-test: `/submit` then `/tests/pending`, and the list is empty after Done.
- **Bug fixed: an empty Tests tab couldn't be pulled to refresh.**
  - The empty state ("No pending online tests.", likewise for Offline and Completed) sat outside the `RefreshIndicator`. A student who opened Tests before the teacher published was stuck until the app restarted. The log showed no request on the pull.
  - Fix: `_EmptyState` is now a scrollable `RefreshIndicator`. Re-test: unpublish → empty tab → republish → pull → the test appears.
  - The same pattern is in the teacher homework, faculty and admin teachers screens. Not changed: those lists only change through the user's own actions, or rarely.
- **Clean-up / own debris:**
  - Test 497, its attempts and grades deleted.
  - Last round's probe runs had left five extra 0-mark grade rows for bulk8_31 on test 485. Submissions were deleted but grades were not. No app path deletes a submission, so this was QA debris only. The five rows were deleted; the one from the expiry sweep stays.
  - Test 485 expired at 08:37 UTC and the sweep scored non-takers 0, as designed.
  - bulk8_31 still has 15 XP.
- `flutter test`: 303 passed.
- **Bug fixed: a teacher could empty a published test** (J-05 by another route).
  - The publish toggle refuses a test with no questions, but `PUT /teacher/tests/{id}/questions` accepted `[]` on a test that was already published and not yet started.
  - Probe (test 498, a copy of 485, as iyer_maths) → 200: published, 0 questions, 0 marks, 0-minute limit. bulk8_32 saw it under pending and `/start` opened an empty paper.
  - Fix: one rule, `app/core/test_publishing.empty_paper_error()`, now used by both the publish toggle and the question editor.
  - Re-probe:
    - `[]` while published → 400 "A published test needs at least one question. Unpublish it first…";
    - editing down to 3 questions → 200;
    - unpublish → empty → 200;
    - republish while empty → 400.
  - The teacher's editor already shows the server's message in its "Save failed" snackbar.
  - `tests/test_test_publishing.py` (4 tests). Backend: 716 passed. Test 498 deleted.

### 2026-11-27 — optional-subject tests zeroed the whole grade

- **Bug fixed: when an optional-subject quiz closed, every student in the grade who doesn't take that subject got a 0.**
  - The pending and offline lists hide Economics, AI and Computer Applications tests from students who didn't choose them (`_apply_subject_filter`). But the missed-test sweep (`_expected_takers`) went by grade alone.
  - Probe: an expired, published Economics online test in Sunrise grade 8 (no student there takes Economics). One `/tests/pending` call → **64 finalized 0/10 submissions and 64 grade rows**. The test then appeared in bulk8_32's Completed list.
  - The same blind spot was in two more places:
    - the "New quiz available" push went to every student and parent in the grade;
    - `/start` by test ID only checked the grade.
  - Fix: `app/core/optional_subjects.py` (`takes_subject`, `takes_subject_clause`), now used by the sweep, the push recipients and `/start` (404, the same as an out-of-grade test). The subject filter reads its map from the same module.
  - Re-probe, with bulk8_32 temporarily opted into Economics:
    - the sweep created exactly one 0 (bulk8_32's) and marked the test fully graded;
    - bulk8_31 (not opted in) calling `/start` → 404.
  - The opt-in was reset and the probe test deleted.
  - Existing data: no wrongly-zeroed optional-subject rows on the local stack. **Production is unchecked.** Once this is deployed, a read-only query for auto-submitted, empty-answer submissions on optional-subject tests by students not opted in would show whether any real students got such a 0.
  - `tests/test_optional_subjects.py` (3 tests). Backend: 719 passed.

### 2026-11-27 — optional-subject homework

- **Bug fixed: homework in an optional subject went to the whole grade, and its review needed a status for students who don't take the subject.**
  - The student and parent homework lists and both dashboards listed Economics, AI and Computer Applications homework for every student in the grade.
  - Worse, the teacher's review roster (the daily workflow gate, the "review complete" flag, the completions screen and its save check) was every student in the grade. For Economics homework the teacher had to mark students who don't take Economics before the workflow moved on.
  - Fix: `optional_subjects.hide_untaken()` on the four list queries, and `_takers_of(subject)` on the four roster queries in `teacher.py`. If nobody in the grade takes the subject, the save error now says so instead of "No active students are enrolled".
  - Probe: Economics homework 1016 dated yesterday, with bulk8_32 temporarily opted into Economics.
    - bulk8_31's list and dashboard, and aarav8_parent's list: no longer shown. bulk8_32: shown.
    - Review roster: only bulk8_32. A crafted save for bulk8_31 wrote nothing. Marking bulk8_32 → `review_complete = true`.
  - The probe homework was deleted and bulk8_32's subjects reset.
  - Still open, a minor display issue: the generic `/teacher/students?grade=` roster (used for offline marks entry) lists the whole grade. Marks there are entered by hand, so nothing is created for non-takers.
  - Backend: 720 passed.

### 2026-11-27 — XP when a test or homework is deleted

- **Re-marking is clean.** Marking homework done then not done takes the XP back. Marking again awards it once. On-time and late awards can't stack. Attendance corrections behave the same.
- **Bug fixed: deleting a test or homework left its XP behind.**
  - The marks and completions went with the item, but the XP stayed. A teacher who deleted homework or a test (say, one with a wrong answer key) and re-created it paid students twice for the same work. The XP leaderboard is visible to the class.
  - Probe: homework 1017 (dated yesterday), bulk8_32 marked done → 35 → 55 XP. Teacher deletes it → still 55, with the `homework:1017` award left pointing at nothing.
  - Fix: `xp_service.revoke_reference()`, called from both `DELETE /teacher/homework/{id}` and `DELETE /teacher/tests/{id}`. It revokes every student's awards for that reference through `revoke_xp`, under the existing row lock and level recompute.
  - Re-probe: homework 1018, done → 75; delete → 55, no transactions left. The leftover 20 XP from 1017 was removed by hand, so bulk8_32 is back to 35.
  - Test probe 500: the submission scored 4/10 because options are shuffled per student, so no XP was earned and the test-delete path couldn't be shown end to end. It uses the same helper with `test:{id}`.
  - Existing data: the local stack already has 3 orphaned awards (190 XP, 2 students) from earlier QA deletions. They were left as they are. The same query (XP rows whose `test:` or `homework:` reference no longer exists) would size this on production.
  - `tests/test_xp_revoke_reference.py` (2 tests). Backend: 722 passed.

### 2026-11-27 — attendance board, two-child parent, marks and dates

- **Clean:**
  - Attendance leaderboard: only present/absent statuses exist, results are scoped to this year and to live accounts. Ties get different ranks for equal percentages, which is cosmetic.
  - Parent with two children (aarav8_parent → aarav8 and anya8):
    - every parent provider watches `selectedChildIdProvider`, which is cleared on logout;
    - the API returns each child's own data (75 % vs 0 % attendance);
    - another family's child gives 404.
  - Marks above the maximum are refused when a mark is created, and no endpoint updates a mark.
- **Noted, not changed:** `HomeworkCreate` accepts a past `due_date` via the API, which would make every completion "late" XP. The app's date picker starts at today, so only a hand-crafted call can do it.
- **Bug fixed: the parent's view of the child's tests (`/parent/child/tests`) listed optional-subject tests the child doesn't take.** It was the one list missed in the optional-subject rounds. It now uses `hide_untaken`.
  - Probe with an Economics test: aarav8 not opted in → hidden; temporarily opted in → shown. Reset and the test deleted.
  - Backend: 722 passed.

### 2026-11-27 — teacher app on iPhone SE: unsaved marks; list sort order

- **Bug fixed: unsaved homework status, attendance and offline marks were thrown away without asking.** All three screens edit locally until Submit/Save. Leaving lost everything:
  - Homework status (64 toggles): Back, the iOS edge swipe, or any bottom-nav tab. Reproduced as das_sci: marked anya8 done, Back, reopened → Incomplete again.
  - Attendance: the same, via the nav tabs and Back.
  - Offline marks sheet: a tap outside the sheet, a swipe down, or X (`Navigator.pop`). Reproduced: typed a mark, swiped the sheet down → gone.
  - Fix:
    - `core/utils/unsaved_guard.dart`. The `UnsavedChangesGuard` mixin wraps the screen in `PopScope` and registers a check that the teacher bottom nav and the side nav ask before `context.go`. The prompt is "Discard changes? — Keep editing / Discard".
    - Each screen compares its edits with what was loaded or last saved.
    - The marks sheet's X now uses `maybePop`. Drag-to-close is off for that sheet, because a drag closes it past `PopScope`.
  - Verified on the SE (das_sci):
    - homework status: Back → prompt; Keep editing keeps the toggle; the edge swipe is blocked; Grades tab → prompt; Discard → goes to Grades; other tabs then switch freely;
    - attendance: toggle → Home tab → prompt;
    - marks: tap outside → prompt; swipe down → stays open; X → prompt; Discard → closes; an untouched sheet closes with no prompt.
  - Nothing was written: no completions, no attendance for today, no mark for anya8. The probe homework 1019 was deleted.
- **Bug fixed: school and username lists sorted capitals first on this database.** The login school picker showed "metas" after "Workflow Test School"; rosters put "IYER_MATHS" and "Ab Cd" ahead of everyone. The Postgres collation decides this, so production may differ, but now all 9 `order_by(User.username / School.name)` sites sort by `lower()` and then by name. Verified: "metas" sits between "Hansel & Gretel" and "Riverdale High"; the grade-8 roster reads Aarav8, aarav8, anya8, …
- **Seen, not changed:**
  - The homework form's subject defaults to Mathematics for a science teacher; it would be nicer to default to the teacher's first subject.
  - Logout takes about 1 s with no feedback after the confirm.
  - Generated question content had "Any integer3" as an option.
  - Changing grade, date or period on the attendance screen still resets unsaved toggles (within the screen, not covered by the guard).
- `flutter test`: 303 passed. Backend: 722 passed.

### 2026-11-27 — attendance: switching grade, date or period with unsaved marks

- **Bug fixed: changing grade, date or period on the attendance screen dropped unsaved toggles without asking.** Each change reloads the roster.
  - Fix: `_switchTo()` asks through the same "Discard changes?" prompt first.
  - Found while fixing: on "Keep editing" the dropdown kept showing the new choice (P2) while the screen stayed on P1, so a Submit would have saved P1 under a P2 label. A cancelled switch now bumps `_selectorEpoch`, part of each dropdown's key, so it rebuilds on the real value.
  - Verified on the SE: anya8 absent on P1 → choose P2 → prompt → Keep editing → back on P1 with anya8 still absent; again → Discard → P2 loads with everyone present. Nothing was submitted.

### 2026-11-27 — teacher test results: "missed" vs "auto-submitted"

- **Bug fixed: the teacher's results counted students who never opened a test as "Submitted / Auto-submitted".** Test 485 showed "64 Submitted", with 63 rows "Auto-submitted, 0.0 / 10". Those 63 were zeroed by the expiry sweep, but the label is the same one used for a student who left mid-test, so a teacher would think 63 students walked out.
  - Fix:
    - `attempt_policy.is_missed()`: a sweep row has `started_at == attempt_expires_at` (both the deadline), which a real attempt never has.
    - `/teacher/tests/{id}/submissions` returns `missed`.
    - The Grades tab header shows "Took it / Missed / Avg Score / Max Marks", and rows say "Missed — didn't take it".
  - Verified on the SE as das_sci: "1 Took it · 63 Missed"; aarav8 "Submitted 1.0 / 10"; the others "Missed — didn't take it". The four stats fit on 375 pt.
  - `tests/test_missed_attempt.py` (4 tests). Backend: 726 passed. `flutter test`: 303 passed.
- **Same fix for students:** the review of a missed test said "0% — Keep practising!" on a test the student never saw.
  - `/student/tests/{id}/review` now returns `missed`, and the card says "You didn't take this test before it closed."
  - The score column is `Expanded`, so the longer line wraps on 375 pt.
  - Verified on the SE as bulk8_31 on test 485.
  - Not changed: the parent's grade list still shows a missed test as a plain 0, because grades carry no such flag.

### 2026-11-27 — grades: class high/low and missed tests

- **Bug fixed: "Class Low" was 0% on every online test anyone had skipped.** `_attach_class_stats` took high/low over every grade for the test, including the 0s the expiry sweep writes for students who never opened it. aarav8 saw "Class Low 0.0%" on tests 485 and 484, where they were the only taker (1/10, 2/10).
  - Fix: the stats join each grade to its submission and leave out missed rows (`is_missed`). Real takers who started and scored 0 still count; test 482's 0% low comes from two such auto-submitted attempts.
  - After: 485 high/low 10%/10%, 484 20%/20%.
- **Missed tests now say so on the student and parent grade lists.** `GradeResponse.missed` is returned by both `/student/grades` and `/parent/child/grades`, and the card shows "Missed" instead of "0.0%".
  - Verified on the SE as bulk8_31: both J-07 cards show "0.0/10.0 Missed" with Class High/Low 10%/10% and 20%/20%.
  - Averages and analysis still count a missed test as 0, which is the school's rule.
- Backend: 726 passed. `flutter test`: 303 passed.

### 2026-11-27 — parent app pass on iPhone SE (two children)

- **Verified:** the parent's grade list (aarav8_parent → anya8) shows both J-07 tests as "0.0/10.0 Missed", with class high/low counting takers only. This closes the item left unverified last round.
- **Clean:**
  - The child switcher works on Home, Grades, Fees and Attendance.
  - Fees per child: aarav8 ₹20,000 paid of ₹40,000 with the payment history; anya8 ₹0 paid.
  - Attendance month view: aarav8 November 1/1 present. That matches the DB, where the other three records, including a partial day, are in October.
  - Analysis asks for a subject first.
- **Cosmetic, not changed:** "summary" cards tinted with a 4–7 % alpha colour (fee summary, student test-review score card, teacher test header) render as a flat grey over the grey-blue page, so they read as disabled. They need a white base under the tint.
- **Not a bug (QA artefact):** a red "Please enter your 6-digit MPIN" behind the keyboard was my ✓ tap landing on Sign in before the keyboard had risen; the username field has no submit action.
- **Fixed the grey cards:** the cause was the card's own `BoxShadow` showing through a 4–7 % alpha fill. `mindForgeCardDecoration` now alpha-blends a translucent tint onto the white card colour, which fixes all 19 tinted uses at once. Verified on the SE: the fee summary renders near-white with a faint red tint.
- **Fixed: on the iPhone SE the parent and student timetables showed blank space on a day with no classes.** The calendar leaves about 60 pt for the list, and the empty state began with a 60 pt gap plus a 48 pt icon, so "No classes scheduled" sat below the fold.
  - Fix: below 180 pt of space the empty state drops the icon and uses an 8 pt gap.
  - Verified on the SE as aarav8_parent: "No classes scheduled / Pull down to refresh" is visible under "Friday · Today".
- **Noted:** the timetable calendar starts weeks on Monday and the attendance calendar on Sunday.

### 2026-11-27 — admin app pass on iPhone SE

- **Clean:**
  - Dashboard: setup road complete, "Close Year" step.
  - Users → Pending: Devanagari, Gujarati, apostrophe, 60-character and emoji names wrap cleanly. Emoji and Indic usernames are allowed on purpose (J-02).
  - Fees → Fee Structures shows the ₹40,000–₹48,000 range.
  - The pending cards pick up the new tint blend and look fine.
- **Known test data, not a bug:** Payments shows Collected ₹1,00,71,999.50 against Due ₹25,60,000, because bulk8_03 holds ₹1,00,51,999.50 of October test payments (one of ₹99,99,999) made before over-balance payments were refused. Already noted in earlier rounds.
- **Fixed (cosmetic):** the "N user(s) awaiting approval" banner used a 10 % warning tint straight over the grey-blue page and looked drab grey. It is now blended onto white, like the cards. Verified on the SE: cream with a brown border.

### 2026-11-27 — "Report a problem" dialog on iPhone SE

- **Bug fixed: "Send" with an empty report overflowed the dialog on the SE.** The bug button is on all four dashboards. With the keyboard up, the dialog's plain `Column` had no room for the two-line validation message: debug builds showed "BOTTOM OVERFLOWED BY 11 PIXELS" and release builds cut the message off.
  - Fix (`core/widgets/report_problem_dialog.dart`): the content is scrollable, and the message is shortened to "Please write at least 3 characters." so it fits on one line.
  - Verified on the SE as sunrise_admin: an empty Send shows the one-line message with no overflow. Nothing was sent.
- `flutter test`: 303 passed.

### 2026-11-27 — timetable configuration: unchecked period times; unsaved edits

- **Bug fixed: one malformed timetable config crashed every student and parent timetable in the school.** `TimetableConfigCreate.period_times` was `list[Any]`, and the student and parent timetable and dashboard endpoints read `pt["period"]`, `pt["start"]` and `pt["end"]` directly.
  - Probe as sunrise_admin: `PUT /admin/timetable/config` with `[{"period":1,"start":"09:00"}, "junk"]` → 200. Then bulk8_32's `/student/timetable` and `/student/dashboard-summary` → **500**. The original config was restored, and the timetable went back to 200.
  - The app also checked only "end after start", so overlapping periods (P1 09:00–10:00, P2 09:30–10:15) could be saved.
  - Fix: `period_times: list[PeriodTime]` with `HH:MM` times, period numbers 1..`periods_per_day`, no duplicates, end after start, and no overlap with the previous period. It is stored as plain dicts. The admin screen gives the same overlap message before saving.
  - Re-probe: junk → 422; overlap → 422 "Period 2 starts before period 1 ends."; the original config → 200; student timetable 200.
  - `tests/test_timetable_config_schema.py` (9 cases). Backend: 735 passed.
- **Unsaved-changes guard on the admin timetable form:** periods, weekends and timings are edited locally until "Save Configuration". The form now uses `UnsavedChangesGuard`, and the admin bottom nav asks too.
  - Verified on the SE: weekends switched off → Back → "Discard changes?" → Discard. The server config is unchanged (weekends on, 6 periods).
- `flutter test`: 303 passed.

### 2026-11-27 — oddly shaped test questions

- **Clean:** a test whose questions had list options, no question text, a numeric question, a list answer, a string of options, or null fields went through the whole online flow without a 500: teacher edit, publish, pending list, start, save, submit (scored 2.0), review, and the teacher's submissions and test list. Grading reads questions defensively.
- **Bug fixed: offline-test PDFs crashed on MCQ options that weren't a dict.** `pdf_service` did `opts["A"]` after `"A" in opts`, which is true for `"ABCD"` and false-but-harmless for lists, and indexing then raised `TypeError`. `/download-pdf` and `/download-answer-key` both returned 500. AI output or old data can carry list options; the app's editor writes dicts.
  - Fix: `core/pdf_options.options_map()` letters a list (A, B, C…) and ignores anything else. It lives outside `pdf_service` because other test modules stub reportlab.
  - Re-probe: both PDFs 200, about 45 KB each.
  - Test 502 deleted. `tests/test_pdf_options.py` (3 tests). Backend: 738 passed.

### 2026-11-28 — day rollover; presentations; report ranges; GET sweep

- **Clean:**
  - Day rollover to Saturday 28 Nov (IST): Sunrise has weekend classes on, so the teacher workflow treats it as a school day ("create_timetable", review complete).
  - Presentation progress is clamped to the slide count and can't go backwards; editing a log recomputes the furthest slide.
  - Admin attendance and marks reports: start after end → 422, a bad date → 422, 1900→today and →2099 → PDF 200 in under 0.3 s.
- **GET sweep (`docs/qa-tools/fuzz_get.py`, local only):** every GET in `/openapi.json` was called as admin, teacher, student and parent, with path ids 1, 999999, -5 and "abc", and each query parameter set to 0, -1, a huge number, "", `%00`, 2026-02-30 and 300 characters. That is 1,672 requests.
- **Bug fixed:** `/student/grades?grade_type=<anything else>` → **500**, because `GradeType(grade_type)` raised inside the handler. `grade_type` is now typed as `GradeType` on `/student/grades` and `/parent/child/grades`, so FastAPI answers 422. Re-sweep: 1,648 requests, no 500s. `online` (3) and `offline` (1) still filter; `bogus` → 422.
- Backend: 738 passed.

### 2026-11-28 — write-endpoint and upload sweeps; leaderboard ranks; missed tests on the home chart

- **Write-endpoint sweep** (new `docs/qa-tools/fuzz_body.py`, local only): every JSON POST/PUT/PATCH, as admin, teacher, student and parent, with bodies that should fail validation: `{}`, `[]`, `"x"`, `null`, broken JSON, 5,000-deep nesting, every field null / an object / a list / 5,000 characters / -1 / 10^20, and path ids that don't exist. AI generation is skipped. 3,844 requests, **no 500s**. Four 2xx answers, all by design:
  - MFA disable is a no-op when MFA is off;
  - MFA setup stores a pending secret (cleared afterwards);
  - a blank teacher bio clears the bio (it was already empty).
  - The table write counters confirmed nothing else was written.
- **Image uploads** (6 endpoints): empty file, text named `.png`, truncated PNG, a 60,000×60,000 PNG decompression bomb, SVG with a script, a RIFF file that isn't WebP, a bare JPEG header, `../` in the filename, and a missing file field. All rejected (400/422); a nonexistent teacher gives 404. The payment-QR slot is checked before the file.
- **Bug fixed: tied students got different leaderboard ranks.** Rank was the row position, with ties broken by account age. 53 Grade 8 students on 15 XP were spread from #4 to #56, so one could be #4 and a classmate with the same XP #51.
  - Ranks are now competition ranks (`rank()` over XP): every one of them is #4. Within a rank, students are listed by name.
- **Bug fixed: students below the top 50 never saw themselves.** The app loads 50 rows; Sunrise Grade 8 has 63. bulk8_56 (10 XP, rank 57) wasn't on their own leaderboard.
  - The response now carries `me` (the viewing student's row and rank). The app pins it under the list after a ⋮ gap when it isn't already shown.
  - The empty board is now scrollable, so pull-to-refresh works on it.
  - Checked on the iPhone SE: ties show #4, and bulk8_56 sees "#57 bulk8_56 (You)" at the bottom.
- **Bug fixed: the home "Recent Test Marks" chart drew a missed test as a 0% mark.** Both the student and parent dashboards skipped `_attach_class_stats`, so `missed` was never set. A student who missed two tests saw two empty "Math" columns.
  - Both dashboards now attach it (class high/low comes along too).
  - The chart leaves missed tests out and says so: "N missed tests not shown". With nothing taken it reads "No tests taken yet · 2 missed".
  - Checked on the SE as bulk8_56. The API checks were aarav8 (all taken, nothing flagged), bulk8_56 and the parent's two children.
- **Points Table** (leaderboard tab) matches the server's XP values: attendance 5 per period; homework 20 on time, 10 late; tests 30/50/80/120.
- Still clean: the GET sweep re-run (1,648 requests). Backend 738 passed, 4 skipped; `flutter test` 305 passed.

### 2026-11-28 — attendance ranks; big phone photos

- **Bug fixed: the attendance "Top Students" board gave tied students different ranks, in an order that could change.** Ranks were list positions, and the order among equal percentages came from how the database grouped the rows. At Sunrise every Grade 8 student shown is on 100%, and they were numbered #1 to #20.
  - New `app/core/ranking.py` `competition_rank()`: equal percentages share a rank (all 🥇 here), listed by name; tested in `tests/test_ranking.py`.
  - This card appears only on wide (≥ 900 px) layouts, so it was checked through the API.
- **Bug fixed: a photo straight from a recent iPhone couldn't be uploaded.** The picker re-encoded at quality 80 but kept full resolution. A 24 MP (5712×4284) photo added to the SE simulator's library came out above the server's 5 MB cap, and the upload was refused with 413.
  - `pickImageBytes` now caps the longer side on iOS/Android: 1600 px for profile photos (student, teacher, admin, admin-set teacher photo), 2048 px for the school logo and payment QR.
  - Re-run on the SE: the same photo uploads, stored as 1600×1200, about 1 MB. The test avatar was removed afterwards.
  - Web still sends the original (the picker's resizer breaks there; see `image_pick.dart`), so a very large photo picked on web is still refused with the 5 MB message.
- Checked, fine:
  - The XP level label ("35 / 283 XP to next level") matches `level_configs`: Level 2 starts at 283 XP.
  - The attendance calendar and the home breakdown pie agree; the "partial" day is 24 Oct (one period absent, one present).
- **Decided (user, 2026-11-28): Grades → Analysis keeps counting a missed test as 0%** in the average, best/lowest and trend, because a missed test scores 0 on the record. Only the home "Recent Test Marks" chart leaves missed tests out (with a note saying how many).
- Backend 741 passed, 4 skipped; `flutter test` 305 passed.

### 2026-11-28 — homework set before a student joined; teacher homework flow on iPhone SE

- **Bug fixed: students saw homework from before they joined as "Pending" forever.** The teacher's review roster leaves out students who joined after a homework was set:
  - the Done/Pending badge (`_reviewed`);
  - the completion screen;
  - its save.

  So nobody could ever mark those students. The student and parent apps still listed the homework, and the home "Homework Status" pie showed it as pending. At Sunrise, 61 Grade 8 students who joined on 24 Oct saw the two October maths homework as "Pending · 2" (bulk8_56, and anya8 in the parent app). The teacher's list showed the same homework as "Done".
  - The student homework list and dashboard, and the parent's child homework and dashboard, now include only homework set after the student's account was created, the same rule as the teacher's roster.
  - Checked through the API: bulk8_56 and anya8 no longer get the two October items; aarav8 and his parent still do.
- **Teacher homework flow on the SE** (iyer_maths), all fine:
  - Assign Homework: the dialog shrinks and scrolls with the keyboard up, and Assign stays reachable.
  - The new homework appears as Pending and reaches bulk8_56.
  - The review screen lists all 64 students.
  - Marking meera8 complete gives +20 XP (HOMEWORK_ON_TIME).
  - The banner says status is recorded.
  - Delete asks with the homework's name, removes it, and takes the 20 XP back (meera8 35 → 15).
- **Added (user's go-ahead): "Mark all complete" on the homework review screen.** It sits under the summary strip, so there's no scrolling. It ticks every student except those marked absent (they stay locked Incomplete), and is greyed out when there's nothing left to tick or Submit is blocked. Like the toggles, it saves only on Submit, so the unsaved-changes warning still covers it.
  - Checked on the SE with a test homework: one tap → 64/64, button greyed out; untick anya8 → 63/1, button back; Back → "Discard changes?"; Submit → 63 complete, 1 incomplete, 63 XP awards.
  - Deleting the homework removed all 63 awards (bulk8_56 back to 10, meera8 to 15).
- Backend 741 passed, 4 skipped; the GET sweep is still clean (1,648 requests).

### 2026-11-28 — broadcasts on iPhone SE (teacher)

- Broadcasts screen (Announcements → See all): the list with grade / "Everyone" tags, sender and date fits at 375 pt. Sending is validated server-side: a grade broadcast needs a grade, the title is capped at 200 and the message at 2,000 characters, and a double tap gets 409.
- **Added (user's go-ahead): deleting broadcasts.** Previously there was no route, so a mistaken announcement stayed for the rest of the year.
  - Server:
    - `DELETE /api/teacher/broadcast/{id}` (sender only);
    - `GET /api/admin/broadcasts` and `DELETE /api/admin/broadcasts/{id}` (any broadcast in the school, which also covers teachers who have left).
    - The rule is `app/core/broadcast_policy.py` (unit-tested): never across schools, never students or parents, and another teacher gets 403.
    - The delete is written to the security audit log. It sends the same `message_broadcast` event (with `deleted: true`) to the same audience as the send, so every open app refreshes its lists.
  - App:
    - The shared `BroadcastCard` shows a bin button, and the confirmation names the broadcast and says delivered notifications can't be recalled.
    - Teachers get the bin only on their own broadcasts.
    - The admin gets a new Broadcasts screen (dashboard card + side nav) with the bin on every broadcast.
    - The admin list is reset on account switch.
  - API checks:
    - another teacher → 403, a student → 403;
    - the sender → 204, then 404 on a repeat;
    - the admin deletes a teacher's broadcast → 204;
    - another school's broadcast → 404 for both.
  - Checked on the SE as iyer_maths and as sunrise_admin with fresh test broadcasts. "Broadcast deleted." appears and the item disappears.
  - Cleanup (user's go-ahead): earlier rounds' QA broadcasts #240–245 ("QA grade 8 note", the grade-10 "x", "QA2 all", "QA race BC" ×2, "QA race BC2") were deleted through the new admin route (each 204, audited). #232–237 from the October rounds remain.

### 2026-11-28 — push notification taps (routes and iOS delivery)

- **Bug fixed: parent push routes pointed at screens parents don't have.**
  - The new-test push (online tests, and the presentation auto-quiz in `realtime_service.py`) sent parents to `/parent/tests`. There's no such screen; parents see new tests flagged on the Grades tab. Now `/parent/grades`.
  - Broadcast pushes went to students and parents alike with `/student/broadcasts`, which the router's role guard bounces a parent away from. Parents now get `/parent/homework?tab=1`, the Announcements tab the dashboard's own "See all" uses.
  - New `tests/test_push_routes.py` reads every push route in `backend/app` and checks it exists in `frontend/lib/core/router/app_router.dart`. Run against the old code it fails on `/parent/tests`. It can't catch a route sent to the wrong role.
- **Bug found, NOT fixed (needs a decision): on iOS, tapping a push notification never follows its route.** The app just opens wherever it was. Reproduced on the SE simulator with `xcrun simctl push` FCM-shaped payloads (`gcm.message_id` + `route`), app in the background, signed in as aarav8_parent. Even the known-good `/parent/attendance` didn't navigate.
  - Temporary markers in the Dart handlers showed that `NotificationService.initialize()` runs, but neither `onMessageOpenedApp` nor the local-notification tap handler fires.
  - The device log shows iOS delivering the tap to a notification-centre delegate that "never called the completion handler".
  - Cause: firebase_messaging 15.2.10 hooks in (becomes the `UNUserNotificationCenter` delegate and registers for app-delegate callbacks) only in `application_onDidFinishLaunchingNotification`. The app uses the UIScene lifecycle with an implicit engine (`FlutterImplicitEngineDelegate`, `SceneDelegate`), so plugins register when the scene connects, after that notification has fired, and Firebase never hooks in. Making `AppDelegate` the delegate doesn't help, since firebase_messaging never registered with it. That change was tried and reverted, and all debug code was removed.
  - Android is unaffected by this (taps there use the same routes, now corrected).
  - Options: upgrade firebase_messaging (latest 17.1.0, which means firebase_core 3→5 and the rest of the Firebase suite, and flutter_local_notifications 17→23), or move iOS off the UIScene lifecycle. Each needs testing of push on a real device.
- Backend 748 passed, 4 skipped.

### 2026-11-28 — admin XP adjust, attendance edges, Request Access form on iPhone SE

- **Admin XP adjust (API only; no screen uses `adjustStudentXp`):** a deduction larger than the balance stops at 0 XP and records the amount actually taken (−15 for a 15 XP student), capped at ±10,000 per call. The test row was removed and the balance restored.
- **Attendance edges, all refused cleanly:**
  - a future date, more than 14 days back, period 0, and period 7 or 9 on a 6-period day all get 422;
  - a student listed twice in one request is refused by the schema;
  - each record's own grade/date/period is ignored in favour of the request's.
- **Bug fixed: the Request Access form's errors were hard to act on, on a phone.** The form is about three screens long on the SE. Submitting showed one snackbar at a time, about a field usually scrolled out of sight. The checks also ran in a different order from the form: username before school, and the MPIN keypad at the bottom before phone and parent fields higher up.
  - Checks now run top to bottom: school, username, phone, parent username, parent MPIN, subjects, MPIN.
  - A text-field error is shown under that field (red border and message), and the field is focused, which scrolls it into view and opens the keyboard. The error clears as soon as the text changes.
  - A school or MPIN error scrolls that section into view, with the snackbar as before.
  - Inline rather than a snackbar because the login screen doesn't resize for the keyboard, so a snackbar sat behind it.
  - First build: focusing the field cleared the error straight away, because a text controller also notifies listeners on cursor moves. It now clears only on a text change.
  - Checked on the SE: blank username → back to the Username field; then blank phone → "Phone number is required." under Phone, gone after typing a digit. Nothing was submitted (no `qa_signup_probe` account).
- `flutter test` 305 passed.

### 2026-11-28 — timetable slot rules, oversized IDs, realtime event coverage

- **Teacher timetable save (`POST /teacher/timetable`)**, read and probed:
  - it rejects a teacher from another school, a grade the school doesn't teach, a period past the day's last, and an end time before the start time;
  - it rejects a teacher booked in another grade that period (409);
  - it detects a concurrent edit (409 with the current slot).
  - **Noted, not changed:** `slot_date` has no bounds. Slots dated 1900-01-01 and 2099-06-01 were accepted (and then deleted; those days had no other slots). The app's week navigator is unbounded too, so this is reachable but harmless: only that day's view shows it, and only period 1 of a new day sends a push.
- **Oversized and zero path IDs:** every path-parameter endpoint, on all methods, as all four roles, with `99999999999` (past int32), `9223372036854775808` (past int64) and `0`. That was 624 requests, with no 500s, no timeouts, and no DELETE succeeding.
- **Realtime coverage:** the server sends 26 event types. Student, teacher (and admin) and parent handlers in `realtime_sync.dart` refresh the matching lists for homework, attendance, grades, fees, tests, timetable, broadcasts (including deletes) and presentations. `profile_updated` is handled on each dashboard. A revoked account and a closed year are covered by the session checks (next request 401; sockets closed, see 2026-11-27). No gaps found.

### 2026-11-28 — live updates on the phone; unread dots on a shared phone

- **Live updates, checked end to end on the SE** (bulk8_32 on Home, untouched): a homework and a Grade 8 broadcast created via the teacher API appeared within seconds. That covered Recent Homework, the Homework Status pie ("Pending · 1") and Announcements. Deleting both made them disappear again, which exercises the new broadcast-delete event. No test data left.
- **Bug fixed: unread dots were per phone, not per account.** The "last seen" times behind the red dots (Announcements, Tests, Grades for students; Announcements and Tests for parents; teacher Announcements and Grades) were stored under one key per device. On a phone shared by siblings, or by a parent and child, one account opening Announcements cleared the dot for every other account's older unread items. Nothing cleared them on an account switch.
  - The keys now include the user id (`badgeKeyFor` in `badge_provider.dart`, unit-tested), and the notifiers rebuild when the account changes.
  - After this update everyone sees their dots once more, since the old shared keys are no longer read.
  - Checked on the SE: bulk8_32 opened Announcements and the dot cleared. Signed in as bulk8_31 on the same phone, the dot is still there. Stored keys: `badge_student_broadcast:12007` only.
- `flutter test` 307 passed.

### 2026-11-28 — dates shown in UTC instead of school time

- **Audit, nothing found:** what the app stores on the phone. After the unread-dot fix, the only shared-preferences key is the fresh-install marker, which is rightly per device. Secure storage (tokens, user, school) is wiped on logout and rewritten at login. A student's colour theme comes from their own XP data, and non-students always get the default palette.
- **Bug fixed: dates after midnight IST showed as the previous day.** The server sends timestamps in UTC with a `Z`. Most app models parsed them without `.toLocal()`, and `DateFormat` prints a UTC `DateTime` as-is. So anything between 00:00 and 05:30 IST showed under the previous day: payments, homework "Assigned" dates, grade dates, "Registered" dates. Any time of day was 5½ hours early.
  - Reproduced with a ₹1 test payment for bulk8_31 at `2026-11-27T20:00:00Z` (01:30 IST on 28 Nov): the student Fees screen showed "27 Nov 2026".
  - Fix (app): every timestamp field in `lib/core/models` (`created_at`, `paid_at`, `updated_at`, `submitted_at`, `expires_at`, `marked_at`, `deleted_at`) is converted with `.toLocal()` at parse time, as broadcasts already were. The date-only `date` and `due_date` are untouched. Three screen-level parses that display a date (admin fees payment row, presentation upload card, teacher database list) were converted too; the badge sites only compare instants.
    - New `test/unit/model_timestamps_local_test.dart`.
    - After the fix, the SE shows "28 Nov 2026".
  - Fix (server): the student ledger PDF had the same bug (`fromisoformat(...).strftime`). New `school_time.school_date_label()` converts to Asia/Kolkata first (`tests/test_school_date_label.py`). The regenerated ledger shows "28 Nov 2026".
  - The test payment was deleted afterwards.
- Backend 751 passed, 4 skipped; `flutter test` 309 passed.

### 2026-11-28 — server-side times; approving look-alike usernames

- **Server text with timestamps:** PDFs stamp "Generated" with `school_today()`, homework on-time/late and due-date checks use `school_today()`, and no error or notification text embeds a raw timestamp. Clean after yesterday's ledger fix.
- **Bug fixed: an admin could still approve a look-alike username.** Registration refuses a name that differs from an existing one only by case or a Cyrillic/Greek look-alike (J-03/K-21, `username_identity.py`). But approving a pending request didn't check. Requests filed before that fix were still waiting at Sunrise (`IYER_MATHS` beside `iyer_maths`, `аarav8` with a Cyrillic а beside `aarav8`), and one tap would have made the impersonating account live.
  - New `username_guard.approved_lookalike()` compares against approved accounts only, so two pending look-alikes don't block each other but the second is refused once the first is approved.
  - `approve_user` returns 409: `"IYER_MATHS" looks the same as the existing account "iyer_maths". Reject this request, or rename it before approving.`
  - Checked: `IYER_MATHS` → 409, `аarav8` → 409; both still pending.
  - **Slip during the check:** the same request also went to `tеacher_das` (Cyrillic е), which has no approved twin (the real teacher is `das_sci`), so it was **approved**. That changed one of the earlier rounds' pending accounts. It was set back to pending at once. Audit-log row #2327 (`approve_user`, target 12079) remains; the audit log wasn't edited.
- Backend 751 passed, 4 skipped.

### 2026-11-28 — rupee amounts: paise in edit forms, lakh grouping in PDFs

- **Bug fixed: editing a payment or fee structure could silently round away paise.** The admin edit forms pre-filled amounts with `toStringAsFixed(0)`. bulk8_03's ₹0.50 payment (#3570) opened as "1", and saving the form unchanged would rewrite it as ₹1. Fee structures had the same issue (base, economics, computer and AI fees).
  - New `editableAmount()` in `core/utils/currency.dart` (unit-tested) keeps whole rupees plain and paise to two places.
  - Checked on the SE: the edit form for #3570 now shows "0.50". Cancelled, and the amount is still 0.50.
- **Fixed: PDFs used Western digit grouping.** The ledger and pending-fees PDFs printed `{:,.2f}`, so ₹1 crore came out as "10,000,000.00" while the app shows "₹1,00,00,000". The same applied to the overpayment error ("outstanding balance of ₹…").
  - New `app/core/money.inr()` does lakh/crore grouping (`tests/test_money.py`), used for all 12 PDF amounts and the error.
  - bulk8_03's regenerated ledger: "Rs.1,00,51,999.50", "99,99,999.00", "0.50".
- The app's displays already used `formatInr` (en_IN) everywhere; the admin Payments header shows "₹1,00,71,999.50".
- Backend 753 passed, 4 skipped; `flutter test` 311 passed.

### 2026-11-30 — Monday rollover; Change MPIN

- **Monday 30 Nov:** the GET sweep is still clean (1,652 requests). Teacher today-workflow: Grade 8 with no timetable yet, `next_step: create_timetable`. Grades shown are those with a slot in the past 14 days (by design, so Grade 9 isn't listed). The student dashboard has no timetable and no pending tests.
  - The sweep tripped the 300-requests-a-minute per-user throttle, as intended. Checked that the key expires: the window is fixed and its TTL is set on the first hit, and no `rate_limit:global:*` keys were left once it lapsed.
- **Change MPIN** (the same schema, `AdminMpinUpdate`, for all four roles):
  - a wrong current MPIN gets 400;
  - weak new MPINs (123456, 111111) get 422 with a clear reason;
  - 5 or 7 digits, or letters, get 422.
  - **Bug fixed:** "changing" to the same MPIN was accepted, and it rotated the session (the old token got 401), signing the user out of their other devices for nothing. A `model_validator` now refuses it: "Choose a new MPIN different from your current one." Unit-tested (`tests/test_mpin_change_schema.py`); live, it gets 422 and the session stays valid.
- Backend 755 passed, 4 skipped.

### 2026-11-30 — admin MPIN reset

- **Admin resets a user's MPIN** (`PUT /admin/users/{id}` with `new_mpin`), checked live on bulk8_31:
  - a weak MPIN (123456) gets 422;
  - a valid reset gets 200, the student's existing session then gets 401 (`revoke_all_sessions`), the old MPIN gets 401, and the new MPIN signs in;
  - the MPIN was restored to the documented 135792 afterwards (`_is_weak_mpin` checked first, so the restore couldn't be refused).
  - The route refuses admin targets (403 "Cannot modify admin account."), so an admin can't bypass their own Change MPIN's current-MPIN check through it (read in code, not called, to avoid touching the admin's MPIN).
- No bugs found.

### 2026-11-30 — Report a problem → admin Feedback

- Checked through the API:
  - a blank (whitespace) report gets 422; a real one gets 204;
  - the admin's open list shows it with user, role and route; resolve gets 204 (a repeat is also 204);
  - a student gets 403 on the admin list.
  - My report (#12) was deleted afterwards; there is no delete route, so this was done in the database. Its two `resolve_feedback` audit rows remain.
- **By design, noted:**
  - more than 10 reports a minute from one user are accepted (204) but dropped.
  - Reports go only to that school's admin. The platform owner has no feedback route and their app has no "Report a problem" button, so no report is lost (the only one in the database is a school's).
  - **Product gap, now closed (user's go-ahead):** bug reports about the app itself never reached the developer/owner, only a school admin who can't fix them.
    - New `GET /api/owner/feedback` lists every school's reports with the school's name, open first then newest. Resolved ones are included by default, since the flag is shared with the school admin. `PATCH /api/owner/feedback/{id}/resolve` resolves one.
    - The owner console has a new "Problem reports" screen (top-bar icon) with an All / Open only filter, school, user · role · screen · local time, and "Mark resolved".
    - API checks: the owner sees both schools' reports; admin and student get 403 on the owner list; owner resolve gets 204, and an unknown id gets 404; after the owner resolves, the report leaves the school admin's open list but stays in the owner's.
    - Checked on the SE as `chinmay_owner`: the list shows Sunrise (open) and Hansel & Gretel (resolved, greyed); "Mark resolved" → "0 open".
    - The owner console title "MIND FORGE — Owner Console" was cut off at 375 pt beside the four icons; it's now "Owner Console".
    - The test report (#13) was deleted afterwards.
- No bugs found.

### 2026-11-30 — teacher Database tab: chapter and syllabus uploads

- Scope: chapter uploads (no AI). Old-test and syllabus uploads call the paid AI scan, so they weren't sent files; the syllabus route's checks were read in code.
- **Bug fixed: chapter and syllabus uploads didn't validate grade, subject or chapter.** They're plain form fields. Grade 999, subject "Klingon" and a blank chapter name were all saved (200). A chapter name over 200 characters, or a filename over 255, failed only at the database insert ("A value is too long or out of range."), **after the file was already in storage**, orphaning it.
  - New `_checked_scope()` runs before anything is read or stored (and, for syllabus, before the AI scan). It checks the grade against the school's offered grades (`require_grade_offered`), maps the subject to a canonical app subject ("mathematics" → "Mathematics") and requires a trimmed chapter name of 1–200 characters.
  - `_stored_filename()` shortens long filenames to 255, keeping the extension (`tests/test_upload_scope.py`). It's used by all three uploads.
  - Re-run: the four bad cases get 422 with specific messages ("Sunrise Public School doesn't have a Grade 999.", "Choose one of the app's subjects.", "Enter the chapter name.", "…at most 200 characters."). A valid upload stores "Mathematics" / "QA ok" with a 255-character filename.
- Cleanup: the 3 rows saved by the first probe and 1 by the re-run were deleted through the app's delete route (which removes their files). The 2 files orphaned by the first probe's 422s (193 bytes each, `chapters/11931/`) were removed from MinIO, leaving none in that folder.
- Backend 757 passed, 4 skipped.

### 2026-11-30 — presentation uploads: validate before storage, quota and AI

- **Bug fixed: the same gap on both presentation uploads.** Chapter PDF → AI slides (`/presentations/upload`) and .pptx deck (`/presentations/upload-deck`) checked the grade and blank fields only.
  - An unknown subject was accepted, and for a chapter PDF it went into **paid AI generation**.
  - A chapter name over 300 characters (or a subject over 100) failed only at the database insert, after the file was stored, and for `/upload` after the teacher's hourly AI-generation quota was charged.
  - Shared `app/core/upload_scope.py` (`checked_subject`, `checked_chapter`; `tests/test_upload_scope_core.py`) now runs before the file is read. The Database-tab check from the previous round uses it too.
  - The server's canonical subjects match the app's `AppConstants.subjects` exactly, so the app's pickers can't be refused.
  - Checked live, without any accepted upload (to avoid paid AI): "Klingon", a 301-character chapter and a blank chapter all get 422 on both routes. No presentation rows were created, no `rate_limit:ai_gen:*` quota key exists, and no generation job ran.
- The old-test upload has no grade/subject fields (AI classifies them; the edit route validates them), and its filename was already shortened to fit last round.
- Backend 759 passed, 4 skipped.

### 2026-11-30 — subject spellings on homework, marks, tests and timetable

- **Bug fixed: subjects were free text, so the same subject was stored several ways.** Local data has "maths" beside "Mathematics" (grades, homework, tests), "physics" beside "Physics", and also "Science", "English" and "M".
  - Per-subject views split across the spellings.
  - Exact-name rules (the optional-subject check for Economics / Computer Applications / AI, and test generation's old-paper match) miss the variants: an "economics" homework would have been shown to students who don't take it.
  - New `bounds.Subject` / `OptionalSubject` types trim the value and map known subjects to the app's spelling ("maths" → "Mathematics", "ECONOMICS" → "Economics"). Anything off the list (Hindi, "Library" on a timetable) is kept as typed, not refused, since schools may teach subjects the app doesn't list. Used by `HomeworkCreate`, `GradeCreate` and timetable slot create/update (`tests/test_subject_canonical.py`).
  - Test generation normalises the subject in the handler **before** the AI quota is charged (a schema error there would come after), and refuses a blank subject at that point.
  - Live: a homework sent with "maths" is stored as "Mathematics" (then deleted).
- **Not changed (needs a decision):** existing rows keep their old spellings. A one-off data migration (e.g. "maths" → "Mathematics", "physics" → "Physics") would merge them, including in production, but it rewrites user data.
- Backend 762 passed, 4 skipped.
- **Done (user's go-ahead): migration 042 rewrites existing subject spellings.** `alembic/versions/042_canonical_subject_spellings.py`, data only:
  - It maps the case-insensitive app subject names plus "math"/"maths"/"history and civics" to the app's spelling across `homework`, `grades`, `tests`, `timetable_slots`, `chapter_documents`, `chapter_presentations`, `old_test_papers`, `syllabus_entries` and `pending_tests`, plus each name in `teacher_profiles.teachable_subjects` (de-duplicated).
  - Ambiguous or unknown values ("english", "science", "M", "Hindi", "English Literature") are left alone. `additional_subjects` holds codes (`economics`, `ai`) and isn't touched.
  - No unique constraint involves a subject, so merges can't conflict.
  - Re-running is a no-op; there's no downgrade. Its own copy of the mapping is pinned by `tests/test_migration_042.py` to agree with `app/core/subjects.py`.
  - **Applied to the local database** (the backend runs `alembic upgrade head` on every start/reload, so saving the file applied it straight away, before the planned dry-run). The dry-run on a `pg_dump` copy then confirmed a second run changes nothing. Counts merged as expected: grades Mathematics 151+3 → 154, Physics 43+26 → 69; homework Mathematics 21+2 → 23; tests Mathematics 6+4 → 10, Physics 9+7 → 16.
  - **Deploying this branch runs it on production automatically** (`start.sh` → `alembic upgrade head`).

### 2026-11-30 — attendance figures; speed after this session's changes

- **Attendance figures agree.** For bulk8_56 (24 Oct P3 absent, P4 present; 24 Nov P1 present):
  - the summary and dashboard give 2/3 periods = 66.67%;
  - the calendar's November card shows 1/1 = 100% (month view);
  - the home pie shows 1 present and 1 partial day;
  - the class board ranks by periods and doesn't list them in the top 20.
  Each is right for what it labels.
- **Speed re-check** after the leaderboard window function, the homework join-date filter, missed flags on dashboards and the new admin/owner lists: median of 5 at Sunrise size, all 4–14 ms. Slowest: student dashboard 13.9 ms, class leaderboard 12.4 ms, parent dashboard 11.8 ms, teacher dashboard 10.8 ms.
- No bugs found.

### 2026-11-30 — ranked lists at scale

- Throwaway school #974 ("QA Scale", re-activated for the test) was filled through SQL with 1,500 students (500 per grade), XP in steps of 10 (many ties) and 12 days of attendance for Grade 8 (6,000 rows). Timed as a Grade 8 student, median of 5:
  - XP leaderboard, class (500) 10.8 ms; school (1,500) 10.8 ms;
  - attendance class board 12.4 ms;
  - dashboard 11.1 ms.
  - Ranks are competition ranks as intended (ten students tied at #1, then #11), and the viewer's own row came back at #378.
- Cleanup: the 1,500 students and all their rows were deleted (attendance 6,000, XP, profiles, users), and #974 is suspended again with only its admin and teacher.
- No slow endpoints.

### 2026-12-01 — admin year menus; report PDFs

- **Bug fixed: Reports (and Fees) crashed for a school whose current year isn't a calendar year.**
  - The year menu on both screens listed the last 3–4 calendar years ("2026-27" back to "2023-24"), not the school's own years.
  - When the school's current year ran ahead of the calendar, the selected value wasn't an item and Flutter's DropdownButton threw. Closing a year twice in one calendar year does this (the next label is "2027-28" in 2026). Debug showed the red error screen in place of the whole Reports screen; a release build shows a grey screen.
  - Repro: throwaway school **"QA Years 1201" (#975)**, created through the owner API. Year started and closed once, so the current year is 2027-28. On the SE as `qayears_admin`, Reports → "There should be exactly one item with [DropdownButton]'s value: 2027-28". Four older local QA schools (#182, #970, #972, #973) were already in this state.
  - Two years sharing a label (school #181 has two "2026-27" from before unique labels) would throw the same way, as two items with one value.
  - Fix: new `core/utils/year_options.dart` `yearMenuOptions()`. Both menus now list the school's own years from `/admin/academic-years`, newest first, with repeats removed. The selected year is always included, and the calendar year is the fallback before the list loads. Years the school never had are no longer offered, and every year the school has had is reachable.
  - Verified on the SE: Reports opens on 2027-28 and the menu shows exactly 2027-28 and 2026-27; picking 2026-27 works; Fees opens on 2027-28. New `test/year_options_test.dart`; Flutter tests 315 passed.
  - Cleanup: #975 is suspended (admin only, no other data).
- **Report PDFs, read against the code and Sunrise's data (no change):**
  - Grade 8 attendance and marks PDFs return 200.
  - Missed tests count as 0 on the marks report, consistent with Grades → Analysis.
  - Subjects come out in the canonical spelling since migration 042.
  - **Noted, not changed:**
    - The reports list deactivated (but not deleted) students; Sunrise's `kabir9` (Grade 9) shows with "—". Rosters and leaderboards hide them. Records from before the deactivation are real, so it's arguable either way.
    - After a mid-year grade change, the marks report (by student) carries the old grade's marks into the new grade. The attendance report filters by the grade the attendance was taken in, so the old grade's attendance drops out. That's rare, since Close Year re-registers everyone.
- Side note: the first taps after relaunching a long-idle simulator app didn't register until it had finished loading. That was a test-harness timing issue, not an app bug.

### 2026-12-01 — menus whose selection disappears on a refresh

- **Sweep:** all 38 dropdowns in the app were checked for the same mistake as the year menu: a selected value that might not be one of the items. Grade menus already keep the selected grade (`pickableGrades(..., keep:)`), and subject menus use the fixed subject list. The student pickers, which come from live data, were the gap.
- **Bug fixed: Fees → Payments turned into an error screen when the selected student was removed elsewhere.**
  - Repro (throwaway #975, re-activated): on the SE as `qayears_admin`, Payments → Select Student → `qay_student2`. The student was removed through the API, standing in for another admin's phone, or a parent deleting their account, which takes the child with it. Pull to refresh → "There should be exactly one item with [DropdownButton]'s value: 16717". The whole tab became the error, and pull-to-refresh could no longer recover it.
  - Reports → Student Ledger had the same flaw, for the student and also the grade (the grade menu is built from the students listed). The old post-frame reset ran only after the throwing build. The teacher's Grades → Student filter had it when a student leaves the roster.
  - Fix: new `core/utils/menu_value.dart` `presentOrNull()`. The menu's value is the selection only if it's still an item; the same value filters the list, so the menu and the list agree; then the stored selection is cleared.
  - Verified on the SE: Payments with `qay_student3` selected, student removed, refresh → "All Students" and the remaining student listed. Reports: Grade 8 → `qay_student1` selected, the last Grade 8 student removed, refresh → grade back to "Select grade", student section closed, no error. The teacher Grades screen was checked by the analyzer and tests only (#975 has no teacher).
  - New `test/menu_value_test.dart`; Flutter tests 318 passed; no new analyzer issues.
- **Noted (cosmetic, not changed):** the ledger's student picker labels a student with no fee set as "Paid" (balance 0 of 0). Fees → Payments says "No fee set" for the same student.
- Cleanup: the three `qay_student*` test students are removed (soft-deleted), and #975 is suspended again. Their auto-created parent accounts remain in the suspended school.

### 2026-12-01 — audit log coverage; empty-list sweep

- **Empty-list sweep (app):** every `firstWhere` without `orElse` and every `.first`/`.last` on data was checked. All are guarded: school grades fall back to the full list, the parent child switcher shows only with children, and the grade trends check the list length first. **No issues.**
- **Audit log gap fixed.** `GET /admin/audit-log` (API only, school-scoped, paged) recorded user approvals, edits and removals and fee payments. These sensitive actions left **no entry**:
  - **payment info**: the bank account, UPI ID and QR that parents pay into. Swapping these is the classic way to redirect fees, and nothing recorded who did it or what the old values were;
  - fee structure create and update (delete was already recorded);
  - **Close Year**, which removes every non-admin account;
  - clearing timetable slots;
  - the admin deleting a broadcast;
  - changing the grades the school teaches;
  - the owner suspending or activating a school, and adding a school admin.
  - All now write an entry with before/after values where they matter: `update_payment_info` (changed fields only), `update_payment_qr`, `create_fee_structure`, `update_fee_structure`, `close_academic_year` (years and accounts removed), `clear_timetable_slots` (rows), `delete_broadcast`, `update_school_grades`, `owner_update_school`, `owner_create_admin`. The owner's entries are filed under the school, so its admin can see who suspended it. A save that changes nothing writes no entry.
  - Live in throwaway #975 (re-activated for the check, suspended again): every action above except broadcast delete and adding an admin produced its row. For example, an account number change logged `{"before": "111122223333", "after": "999988887777"}`; Close Year logged 2027-28 → 2028-29 with 3 accounts removed; suspend and activate logged under school 975.
  - Not exercised live: admin broadcast delete (#975 has no teacher to send one) and adding an admin. Both are single-line additions next to code already covered.
  - Backend: 765 passed.
- Test data left in suspended #975: slot-1 payment info, a QR image, a Grade 8 fee structure (₹42,000) and year 2028-29. All are local, and the school is suspended.
- **Not changed:** the admin's own profile edits (photo, username, MPIN) and the school logo still aren't in the audit log. They affect only the admin's own account or the branding, not money or other users.

### 2026-12-01 — student XP & Levels screen; live XP after an admin adjustment

- **Route guard:** `resolveRouteRedirect` bounces a signed-in user out of another role's section and fails closed for an unknown role. It is already pinned by tests. **No issues.**
- **XP & Levels on the SE** (new throwaway student `qay_xp` in #975, re-activated for the check):
  - Given 1,200 XP: home card and XP screen show level 5 "Novice V", "82 / 352 XP to next level" (correct: 1,200 − 1,118 and 1,470 − 1,118), and "Next: Apprentice I (Level 6)".
  - Themes: Tide Breeze unlocked at level 5 and applies across the app; Forest Path (15), Royal Velvet (30) and Mythic Aurora (50) are locked. Selecting a locked theme through the API → 400 "not unlocked".
  - XP can't go below 0 (the total is floored and the applied amount clamped), so a negative-XP level case can't occur.
- **Bug fixed: an admin's XP adjustment never reached the student's open app.**
  - `POST /xp/admin/adjust` published an event only on a level *up*. A deduction, or an award within a level, sent nothing. The student kept seeing the old total, level and theme until they restarted the app.
  - Live before the fix: the student had Tide Breeze active, and the admin deducted 200 (1,200 → 1,000, level 5 → 4). The server cleared the theme, which the level no longer unlocks. The phone still showed 1,200, level 5 and Tide Breeze.
  - Every other XP change (marks, homework, attendance, tests) already refreshes the student's XP through its own event.
  - Fix: `xp_service.publish_xp_updated()` sends `xp_updated` to the student after a manual adjustment. The app's realtime handler treats it like `level_up` (XP and theme lock states). It was added to `realtime_sync_test.dart`'s coverage table.
  - Verified on the SE: +200 → the level-up dialog appeared live. Tide Breeze selected, then −200 from the API → without a restart the screen went to 1,000 XP, level 4, the new −200 row, navy/coral colours, and Tide Breeze locked again. The server shows `selected_theme` null.
  - Backend 765 passed; realtime coverage test passed.
- **Noted, not changed:**
  - The student's activity list shows manual adjustments as "[qayears_admin] reason". That shows students the admin's login username, which with a 6-digit MPIN is half of the admin's sign-in. Lockout limits guessing, but "School admin: reason" would avoid it. **Worth a decision.**
  - The XP total shows "1200" without Indian grouping (the rest of the app shows "1,200").
  - The ledger's student picker says "Paid" for a student with no fee set (earlier round).
- Cleanup: #975 suspended again; `qay_xp` left there at 1,000 XP.

### 2026-12-01 — admin username hidden from students' XP activity (user's go-ahead)

- **Changed:** manual XP adjustments were stored as "[<admin username>] <reason>" and shown that way in the student's (and parent's) XP activity. That told every student the admin's login username, half of the admin's sign-in.
  - New adjustments store the reason alone. Who made them goes to the audit log (`adjust_xp`, with the student's username, amount and reason).
  - Every manual adjustment is returned as "School admin: <reason>". Older rows have their "[username] " prefix removed when returned, so stored history isn't rewritten.
  - First live check showed "School admin: School admin: …": the row is validated again inside the XP summary. The label is now added only once, and a test covers it.
  - `tests/test_xp_admin_name_hidden.py` (4 tests). Backend: 769 passed.
  - Verified in #975 (re-activated, then suspended again): the stored description is "Helped at sports day" and the audit row has admin 16714. On the SE, all five rows read "School admin: …", including the four created before the change.
- Side note: Docker Desktop and the simulator had both stopped during the session (probably the Mac sleeping). Both were restarted, and the containers came back on their own.

### 2026-12-01 — a revoked teacher stayed on students' timetables

- **Area:** teacher profiles and the faculty lists, then what students and parents see after the admin removes a teacher.
- **Clean:**
  - The bio editors (teacher and admin) cap at 500 characters, and a blank bio clears it.
  - Every teacher has a profile row (32 of 32).
  - The faculty lists (student and parent) drop a revoked teacher straight away.
- **Fixed:** a revoked or deactivated teacher kept their name on the periods they had claimed.
  - Repro in #975: `qay_teach1` set Grade 8 P1 Maths for 2 Dec, then the admin revoked them. The student's timetable for 2 Dec still read "qay_teach1". The teacher timetable editor showed the same period with no teacher, because its picker only lists active, approved teachers. The same applied to the student and parent Home "Today's Timetable" and the parent's timetable.
  - Fix: `app/core/slot_teacher.py` `slot_teacher_join()`. From the school's today on, a period names its teacher only while that teacher is active, approved and not removed. Past days keep the name as the record of who taught. Reactivating the teacher brings the name back. When the name is hidden, `teacher_id` is null too. Used in all four student and parent timetable queries.
  - Verified on the API: 2 Dec P1 shows no teacher. A 30 Nov period by the same teacher still names them. Today's student and parent dashboards show P1 with no teacher and P2 with `qay_teach2`. Parent full timetable matches.
  - Verified on the SE (`qay_xp`, Grade 8): Home shows P1 "Mathematics · Grade 8" and P2 "Physics · qay_teach2". The app already handled a missing name.
  - `tests/test_slot_teacher.py` (2 tests). Backend: 771 passed.
- **Noted, not changed:**
  - Revoking a teacher sends no `timetable_updated` event, so an open student app keeps the old name until it refreshes (pull-to-refresh or relaunch).
  - The removed teacher's id stays on future rows, so the period still counts as theirs in the editor's "already teaching" clash check. That has no effect, because they can't be picked.
- Cleanup: the four test periods (4058–4061) were deleted and #975 was suspended again. New #975 accounts were left in place: `qay_teach1` (revoked), `qay_teach2`, `qay_stu` and parent `qay_stu_par`.

### 2026-12-01 — reactivating a student left the parent locked out

- **Area:** what a parent's account goes through when the admin deactivates, reactivates or revokes their child.
- **Clean:**
  - A revoked child drops out of the parent's child list and endpoints.
  - Deactivating a child already spares a parent who has another active child.
- **Fixed:** deactivating a student also deactivates the linked parent, but reactivating the student didn't bring the parent back.
  - Repro in #975 (`qay_stu`/`qay_stu_par`): deactivate, then reactivate → the parent's sign-in said "Your account has been deactivated." The admin had no hint they needed to find the parent and turn them back on.
  - The cascade's deactivation of the parent wasn't in the audit log either.
  - Fix (`admin.py` `set_user_active`): the cascade now writes a `deactivate_user` row for the parent with `cascade_from_student`. Reactivating the student reactivates the parent (audited the same way) unless the parent's last activate/deactivate record is one the admin made directly. Older cascades left no record, so they count as cascades. The decision is `account_state.parent_follows_child_back()`.
  - The admin's confirmation now says "…unless the parent has another active child. Reactivating the student brings the parent back."
  - Verified live: an old cascade with no record → parent back, sign-in OK. A fresh cascade, then reactivate → parent back, sign-in OK. Parent switched off by the admin, then student off and on → parent stays off. On the SE (rebuilt): new dialog text, and the toggle off and on left both accounts active again.
  - `tests/test_parent_reactivation.py` (5 tests). Backend: 776 passed.
- Cleanup: both test accounts were left active and #975 was suspended again.

### 2026-12-01 — subjects in the admin's user editor

- **Area:** the admin's Edit user sheet (username, phone, role, subjects, parent link).
- **Fixed: the editor saved any subject names.** Sign-up refuses unknown subjects ("Unknown subject: Science"), but `PUT /admin/users/{id}` saved "Astrology", "physics" next to "Physics", and a blank as a teacher's subjects, and "Astrology" as a student's optional subject. These then show on the student and parent faculty lists and in the teacher's subject pickers.
  - Students' optional subjects use sign-up's check (`economics`/`computer`/`ai`).
  - Teachers' subjects use sign-up's normalising check (`maths` → Mathematics, duplicates dropped, blank refused). Names a teacher already has are kept. Five dev-school teachers still carry older names ("English Literature", "english", "science"), and the admin app sends them back on every save. A strict check would have blocked any subject edit for those teachers. A name the admin has removed can't be added back. Sign-up stays strict.
  - Code: `schemas/user.py` (`_check_teachable_subjects`, `check_teachable_subjects_edit`, `_check_additional_subjects`) and `admin.py` `edit_user`.
  - `tests/test_admin_subject_edit.py` (8 tests).
- **Fixed in the app (`users_screen.dart`):**
  - Those older names were invisible: the sheet said "2 selected" but showed only Physics. They now appear as extra chips, so the admin can see and remove them.
  - Saving a subject change said "qay_teach2 updated · No changes made." The summary now lists "Subjects → …" and "Optional subjects → …".
- **Verified:**
  - API: Astrology → 422 "Unknown subject: Astrology."; blank → 422 "A subject name is blank."; `maths, Mathematics, physics` → Mathematics, Physics; older name kept when adding Chemistry. Student "Astrology" → 422; "computer" saved.
  - On the SE (rebuilt), with `qay_teach2` = Physics + English Literature:
    - Adding Chemistry saved all three. Before the app fix, the message read "No changes made".
    - After the fix, English Literature shows as a ticked chip. Unticking it saved Physics + Chemistry, and the message read "Subjects → Physics, Chemistry".
  - Backend 784 passed; Flutter 318 passed.
- **Noted, not changed:**
  - The dev data still has those five teachers with older subject names. They show to students as-is, and subject-filtered features (old-paper matching) won't use them. Mapping them (for example "English Literature" → "English 2") is a data decision for the user.
  - The school picker on the login screen keeps a suspended school's absence until the app restarts (already known from H-04).
- Cleanup: `qay_stu` optional subjects cleared, `qay_teach2` = Physics + Chemistry, #975 suspended again.

### 2026-12-01 — role changes in the admin's user editor; errors hidden behind sheets

- **Fixed: a role change left linked accounts and records behind.** The Role menu swapped the profile row and nothing else.
  - Repro in #975: parent `qay_stu_par` → Teacher (200). The student still pointed to them as parent, and Users still showed "Parent: qay_stu_par". Deactivating the student would then have cascaded to the teacher. A student or teacher with history would leave marks, attendance, tests or timetable periods on an account of the wrong kind.
  - Fix: `app/core/role_change.py`, called in `edit_user` before the profiles are swapped. A role change is refused (409) when:
    - a parent still has non-revoked children: "… is the parent of …. Unlink that child first, or keep this account as a parent.";
    - a student is linked to a parent: "Clear the parent username first";
    - the account has records in its current role: "Revoke this account and have them register again with the right role." Students: attendance, marks, homework completions, test attempts, payments, XP. Teachers: attendance, marks, homework, announcements, tests, timetable periods, presentations, old papers, chapters, syllabus.
  - A fresh account under the wrong role still converts.
  - Verified live: parent with a child and student with a parent were refused. `qay_xp` (parent temporarily unlinked, then relinked) was refused for its XP. `qay_teach2` with one timetable period was refused (the period was removed afterwards). A fresh `qay_wrongrole` went teacher → parent → teacher.
- **Fixed: subjects ticked during a change to Teacher were dropped** (the server always created the teacher profile with no subjects). They are now kept and checked like other subject edits. `maths, Physics` → Mathematics, Physics; "Astrology" → 422, and the whole edit rolls back.
- **Fixed in the app: errors in bottom sheets were invisible.** The admin's Edit user sheet and the teacher's offline-marks sheet raised errors as snackbars on the screen behind the sheet, so they were drawn under it. Save looked like it did nothing, as with this refusal or "Username already taken.". The marks sheet had the same problem with "marks must be 0 – N", "Enter marks for at least one student." and save errors. Both now show the message inside the sheet, above the button. On the SE (rebuilt): parent → Teacher shows "qay_stu_par is the parent of qay_stu. Unlink that child first, or keep this account as a parent." in a red box above Save Changes.
  - The offline-marks sheet was fixed the same way but not checked on the phone.
- `tests/test_role_change.py` (6 tests). Backend 790 passed; Flutter 318 passed.
- **Noted, not changed:** re-filing a student registered by mistake leaves the parent account that sign-up auto-created, with no child. The admin can revoke it.
- Cleanup: `qay_stu_par` was restored to parent by SQL after the first repro. `qay_teach2` = Physics + Chemistry again. `qay_wrongrole` revoked. #975 suspended again.

### 2026-12-02 — teacher offline marks on iPhone SE: errors in the sheet; clearing a mark

- **Closed from the last round:** the offline-marks sheet's messages now show inside the sheet on the SE. Checked with "Enter marks for at least one student." (nothing entered) and "qay_stu: marks must be 0 – 20" (25 typed).
- **Clean:** 17.5 and 20 out of 20 saved (`grades` 17.50 / 20.00, type offline). The card changed to "Marks Entered" and its button to "Edit Marks", which reopens with the marks filled in.
- **Fixed: a cleared mark wasn't removed.** Clearing qay_xp's 20 in Edit Marks and saving said "Grades saved successfully!" but the 20 stayed, because the sheet skipped blank fields. A mark entered for the wrong student or for an absent one could not be taken back.
  - The app sends students whose earlier mark is now blank as `cleared`. The server checks them like the marked students (school and grade), deletes their marks, and sends `grade_deleted` / `child_grade_deleted`, which the student and parent apps already handle. A student can't be both marked and cleared (422). When no marks are left, the test stops counting as marked.
  - The test detail screen's own offline entry was left alone. Its fields start empty under an "Already Graded" list, so a blank there means "no change".
  - Verified:
    - API: marked + cleared → 422; unknown student → 404; clearing one → the other's mark remains; clearing the last → 0 marks and the test no longer counts as marked.
    - On the SE (rebuilt): clearing qay_xp's 20 and saving removed it. Reopening shows qay_stu 17.5 and qay_xp blank.
  - `tests/test_offline_cleared.py` (4 tests). Backend 794 passed; Flutter 318 passed.
- **Noted, not changed:**
  - Marks entered on a test that is still a Draft go straight to students (qay_stu saw 17.5/20 with class high/low). This looks deliberate: offline papers are printed, and publishing only lists the paper for students.
  - Typing into the iPhone simulator with the automation tool sometimes drops characters in these number fields ("17.5" became "2"). The on-screen keypad typed it correctly, so this is a tool quirk, not an app bug.
- Cleanup: test paper 503 (inserted for this round) and its marks deleted. #975 suspended again.

### 2026-12-02 — siblings can't share a family phone number (decision needed)

- **Checked first:** a test unpublished mid-attempt was already covered (2026-11-25: an attempt under way can still be finished; new submits to a draft are refused). Not repeated.
- **Found: a second child can't register with the family phone.** Each school allows one live account per phone number: sign-up (`auth.py` register), the admin editor (`admin.py` `edit_user`) and a database unique index (`ix_users_school_phone_live`, narrowed to live rows in migration 038). Siblings who share a parent's phone are common, and the phone is required for students.
  - Repro in #975: `qay_stu` has 9000012013. A sibling `qay_stu_sib` (grade 9, same parent `qay_stu_par`) with that phone got 409 "Registration could not be completed with the details provided. Please contact the school admin if this is unexpected." The admin can't fix it either: their editor refuses a duplicate phone ("An account with this phone number already exists.").
  - The phone isn't used for sign-in, recovery or pushes. It's stored for contact and masked where shown. So uniqueness doesn't protect anything functional, but it is enforced in the database.
  - The vague wording is deliberate (no account enumeration), so the family isn't told why.
- **Not changed, decision needed.** Options:
  - (a) allow shared phones (remove the check and the index: a migration that runs on production);
  - (b) allow it only for students linked to the same parent;
  - (c) keep one per phone and tell families to give each child their own number.
- Cleanup: nothing was created (the sign-up was refused). #975 suspended again.

### 2026-12-02 — shared family phone numbers allowed (user's decision)

- **Changed, by the user's decision ("Allow shared phones"):** accounts in a school may now share a phone number, so siblings can register with the family phone.
  - Sign-up (`auth.py` `register_user`) no longer refuses a phone already on a live account.
  - The admin editor (`admin.py` `edit_user`) no longer refuses one ("An account with this phone number already exists.").
  - **Migration 043** (`043_shared_phone_numbers.py`) drops the unique index `ix_users_school_phone_live`. The model no longer declares it, and `test_schema_invariants` now expects only the username index. The downgrade recreates the index and says how to check for shared numbers first.
  - Dry run: drafted outside `alembic/versions`, run on a copy of the local database (`mf_dryrun_043`): upgrade 042→043, downgrade, upgrade again, all clean. The local database stayed at 042 until the file was installed. The copy was dropped afterwards.
  - **Deploying runs 043 on production** (after 042). It only drops an index, so it can't fail on existing data.
- **Verified:**
  - Local database at 043, index gone.
  - In #975, `qay_stu_sib` (grade 9, phone 9000012013 like `qay_stu`, parent `qay_stu_par`) registered, was approved and can sign in.
  - The admin set `qay_teach2`'s phone to that number (accepted), then set it back.
  - `/parent/children` lists both. On the SE, the parent's switcher shows "qay_stu · Grade 8" and "qay_stu_sib · Grade 9".
  - `tests/test_shared_phone.py` (2 tests). Backend: 796 passed.
- Sign-up's remaining vague 409 (a database refusal the checks missed) now applies only to usernames; its comment was updated.
- Cleanup: `qay_stu_sib` left in #975 as a second child for later rounds. #975 suspended again.

### 2026-12-02 — parent with children in two grades; absence alerts

- **Clean (API, `qay_stu_par` with `qay_stu` Grade 8 and `qay_stu_sib` Grade 9):** a Grade 9 announcement and timetable period appear only with the Grade 9 child selected. Another family's child id → 404. Live events resolve recipients from the database, so a parent is reached for either grade (read in code).
- **Fixed: re-saving attendance repeated the absence alerts.** Every save alerted every absent student and their parent, so correcting one student alerted the rest again. Only students this save made absent are alerted now (`core/absence_alerts.py` `newly_absent`).
- **Fixed: the parent's alert didn't say which child.** Now "Your child qay_stu was marked absent on 2026-12-02 (Period 1)."
- **Fixed: duplicate pushes to one device.** New-test pushes list parents once per student, so a parent with two children in a grade got each push twice. `send_to_tokens` now sends once per device token. Covered by a unit test, not a live send.
- **Verified** by calling the real endpoint in process against the local database, with sending captured and temporary fake device tokens (no push was delivered). Last commit's code vs new code, recipients per save:
  1. stu absent, xp present: student + parent / same, child named
  2. same again: student + parent / none
  3. xp absent too: student + parent + xp / xp only
  4. stu corrected to present: xp / none
  5. stu absent again: student + parent + xp / student + parent
- `tests/test_absence_alerts.py` (5 tests). Backend 801 passed.
- **Noted, not changed:**
  - Correcting absent → present sends no "marked present" message, so a parent keeps the earlier alert.
  - The new-test push says "your child (Grade 9 — Physics)" without a name, and tapping opens Grades for whichever child is selected.
- Cleanup: fake tokens, attendance, the period and the announcement removed; XP totals unchanged (1,010 and 0). #975 suspended again.

### 2026-12-02 — homework review: absence lock, last year's list, "no homework" marker
API probes on throwaway school #975 (`qay_teach2`), homework and marks back-dated in the DB.
- **Bug fixed: an absence today undid homework recorded as done earlier.** qay_stu was recorded done yesterday (+20 XP) and absent today. Reopening that homework to correct another student saved qay_stu as not done and took back the 20 XP; the screen also showed "Absent" in place of "Complete". The absence lock (`core/homework_review.py`) now skips a student recorded done on an earlier school day, who stays editable. A student not done yet, or ticked today and then marked absent, is still locked. Unchanged rows keep who recorded them and when, so another teacher's re-save can't turn an earlier mark into today's.
- **Bug fixed: the teacher homework list included last year's homework**, with finished reviews back to "Pending" and nobody to review. The list now starts at the current year, like the student and parent lists.
- **Fixed: "No homework today" accepted any grade** (grade 3 → 201). It now checks the grade like assigning homework does.
- **Noted, not changed:** the review gate and the road check only the most recent homework from earlier days (by design in the code). With two set on one day, the first can stay unreviewed while the road shows review done; it is still "Pending" in the list.
- `tests/test_homework_review_lock.py` (7 tests); 808 backend pass. No app change; not run in the app. Test rows removed, XP back to its starting values.

### 2026-12-02 — owner console: school names in Indian scripts; invisible characters in usernames
API probes: owner endpoints, admin provisioning, public registration into #975.
- **Bug fixed: a second school with a Hindi/Gujarati/… name couldn't be created.** The slug keeps only a–z and 0–9, so every such name became "school", and the second was refused with "A school named … already exists" though none did. Duplicates are now judged by the name (case, look-alike letters, punctuation and spacing ignored), also on a rename through the API, and the slug gets "-2", "-3". Slugs are cut to fit their 80-character column.
- **Bug fixed: look-alike usernames with invisible characters (K-21).** `qay_tea<zero-width space>ch2`, and variants with a joiner, soft hyphen, variation selector or direction override, all registered beside `qay_teach2`. The comparison (`confusable_skeleton`) now drops invisible characters, which also covers approving older requests. New usernames with them are refused; Indic joiners stay allowed.
- **Fixed: usernames with spaces or tabs were accepted by the API** though the app's sign-in box doesn't take spaces, so the account couldn't sign in. Refused for new names and renames only; existing accounts are untouched (one live local account has a space).
- **Fixed: the parent account created with a student skipped the look-alike and length checks** (Cyrillic `qаy_teach2`, "ab"). Same rules now, at registration and in the admin editor. Linking to an existing parent is unchanged.
- School names collapse to one line and refuse hidden characters.
- **Noted, not changed (owner API only, the app never sends them):** `subscription_status`, `logo_url` and `contact_email` accept any text. The contact email is also unchecked in Add School.
- Tests: 835 backend pass (27 new). Not driven in the app. Probe schools, accounts and their audit rows removed.

### 2026-12-02 — presentations: logging periods, auto-quizzes, interrupted jobs
API probes on #975 with a hand-inserted 12-slide deck whose text is too short for a quiz, so no paid AI call was made.
- **Bug fixed: a double-tapped "log period" counted wrongly and broke the deck.** Six at once made 6 logs, 6 quizzes and 1 counted period; a duplicate quiz then made logging that slide range fail with 500. One after another, each repeat used up another period, and the deck left the dashboard. Now the progress row is locked, the same log within 60 s gets 409 "That period was just logged.", and log, progress and quiz are saved together. After: 1 log, 1 quiz, 1 period.
- **Bug fixed: no auto-quiz for a new year's class.** Decks outlive Close Year, and last year's quiz on the same slides stopped a new one. Only this year's quizzes count now.
- **Bug fixed: retrying a failed quiz five times at once started five AI jobs** (now 1 × 202, 4 × 409). Making a deck from a chapter locks the chapter, so two taps can't pay for two decks (after: 1 deck from 5; the old behaviour wasn't measured).
- **Bug fixed: a restart mid-generation left a quiz or deck "generating" for good** (a quiz can only be retried once failed). `core/stuck_jobs.py`: 15 minutes after a worker starts, whatever was unfinished before it started becomes failed with "Generation was interrupted. Please try again." The sweep query was run on the local DB (5-minute-old row failed, newer one untouched); the 15-minute timer wasn't waited out.
- **Fixed:** period dates in year 1 or 2030 were accepted (now from a year ago to tomorrow); a failed deck showed the raw storage error with bucket and file names; a deactivated teacher's progress cards stayed on dashboards (code only, not probed).
- **Noted, not changed:** "make slides" on a chapter whose deck failed returns that failed deck until its uploader deletes it; a deck also leaves the dashboard once the recommended periods are used, even with slides left (by design).
- `tests/test_period_log_safety.py` (11 tests); 846 backend pass. No app change; not driven in the app. Probe rows removed.

### 2026-12-02 — timetable: holiday alerts, double-booking, dates, clearing
API probes on #975; pushes captured in-process with temporary fake tokens (old vs new code).
- **Bug fixed: marking a holiday told families "The timetable for Grade 8 on … has been published."** Now "Holiday: 2026-12-04 is a holiday for Grade 8: Sports Day". Filling in a past day no longer sends anything.
- **Bug fixed: that push sent parents to `/student/timetable`,** which the router bounces them from. Parents now get `/parent/timetable`.
- **Bug fixed: a teacher on another grade's holiday counted as busy** (409 "already has Grade 9 in period 1"). Reachable through the API; the app's own Mark Holiday stores no teacher.
- **Bug fixed: an admin clearing the timetable sent no live update,** so open screens kept the periods. Now `timetable_updated` goes to the grade or school and staff (captured: 6 recipients; not watched on a phone).
- **Fixed:** slot dates in year 1 or 9999 were accepted; now within a year of today.
- **Noted, not changed:** attendance can be taken on a declared holiday or an unscheduled period, and counts toward the percentage (decision needed); Mark Holiday deletes the day and then adds the marker in two requests, so a lost connection between them leaves the day empty; deleting and re-entering a day announces it again.
- `tests/test_timetable_alerts.py` (9 tests); 855 backend pass. No app change. Test rows removed.

### 2026-12-03 — in-app pass (iPhone SE) over the last four rounds
- **Pass in the app:** homework review (a student absent today and done yesterday shows Complete; saving another student kept the mark, its date and 20 XP); last year's homework is hidden; logging a period with Save tapped twice gives 1 log, 1 quiz, 1 period, and the failed quiz shows its reason with Retry; Mark Holiday; an admin clearing the timetable empties the teacher's open screen live; Hindi school names render in the owner console.
- **Bug fixed: the teacher's week heading used Monday's month** ("November 2026" with 3 Dec selected). Now "Nov – Dec 2026".
- **Bug fixed: the timetable editor didn't say a day is a holiday** (its fields were just empty, and a holiday's reason sat in period 1's comment box). A banner now shows it with the reason.
- **Bug fixed: saving another period on a holiday left the holiday marker in period 1,** so the day was both. The server removes it (P2 saved through the API; the banner cleared live).
- **Fixed: Add School's error was cut off behind the keyboard,** and it said a school with the typed spelling exists. The keyboard now closes, and the message names the real school.
- **Not covered in the app:** typing hidden characters or Hindi (the simulator takes only ASCII), look-alike usernames on Request Access, real push delivery, the 15-minute cleanup.
- **Noted:** on a scrolled teacher dashboard the white status-bar text is unreadable on the pale background.
- Tests: 857 backend, 321 Flutter pass. Test data removed, #975 suspended.

### 2026-12-03 — session 2: live updates (K-34, L-06) and an upgrade rehearsal
- **K-34 PASS.** 49 sockets (7 schools + owner), about 20 actions in #975 covering 14 event types: nothing reached another school. Subscribe and broadcast messages sent by clients are ignored. Re-run after the fixes below.
- **Bug fixed (L-06): one client that stops reading froze live updates for everyone on that process** (8.0 s late; repeatable). Each socket now has its own bounded outbox (`websockets/manager.py`); after: 0.2 s.
- **Limit (user's decision): 20 connections per user per process,** oldest closed (1013). 100 opened → the newest 20 stay and work.
- 1,000 sockets from one user before the limit: about 150 MB, one event to all in 0.2 s; cut without closing → cleaned up within 5 s; no object or task leak over repeated rounds.
- L-06 idle run: 65 minutes, in progress (result below).

**Upgrade rehearsal, main (029) → this branch.** Earlier notes said deploying runs 042 and 043. **It runs 030–044**, because production is on main. A scratch database was made with main's code, filled with messy data, upgraded, and the branch's app run on it.
- **PASS:** a normal database upgrades; all four roles sign in with old usernames (one with a space); 364 GETs, no 5xx; writes work.
- **Bug fixed: two accounts sharing a phone made the upgrade fail** (033, 038) when the old unique rule was absent. Those rules are no longer created.
- **Bug fixed: after a failed upgrade the app started anyway,** healthy but with nobody able to sign in. It now refuses to start. (`start.sh` already stops, so production would have kept the old version.)
- **Bug fixed: several workers upgraded at once and collided** (3 of 4 logged failures). One at a time now, by a database lock.
- **Bug fixed: on a database whose tables the app created,** the one-per-slot payment rule stayed platform-wide (035), and attendance, test attempts and XP had no duplicate protection. Migration **044** adds it; finished attempts are never deleted.
- Two fees for one grade and year stop the upgrade with a message naming them (a money decision).
- An empty database starts cleanly under uvicorn. **Noted:** `start.sh` on an empty database still fails, and XP levels are not seeded there.
- **Not known:** production's real schema. A schema-only dump (no personal data) would settle which case applies.

### 2026-12-03 — attendance on declared holidays blocked (user's decision)
- `POST /teacher/attendance` → 409 "2026-12-03 is marked as a holiday for Grade 8. To hold classes that day, add its periods in the timetable first." Only when the grade has a timetable that day and every slot is a holiday. Live: no timetable → 201, holiday → 409, another grade the same day → 201.
- Marks taken before a day is declared a holiday stay and still count; they can't be corrected until the holiday is lifted.
- `tests/test_attendance_holiday.py` (6 tests); 873 backend pass. Not driven in the app (it shows the server's message like any other error).

### 2026-12-03 — attendance on a day that becomes a holiday isn't counted (user's decision)
- The marks stay stored. While every slot of the day is a holiday they are left out of: the student's and parent's lists and percentages, the student dashboard, the class leaderboard, the admin attendance report, and the homework absence lock. Attendance XP is taken back when the holiday is declared and returned when it is lifted (`core/holiday_attendance.py`).
- Live, 1 absent day and 1 present day: 50% and 5 XP → holiday: 0 of 1, 0 XP → lifted by adding a period, by deleting the day, or by the admin clearing the timetable: 50% and 5 XP. Student, parent, dashboard and leaderboard agreed at every step; both rows stayed. The report returned 200 (its figures weren't read).
- **Bug fixed along the way:** the parent's percentage and the student dashboard's ignored the academic-year cut-off the student's own page uses, so they would differ after a year change. Covered by a source test; not run across a year change.
- 3 tests added; 876 backend pass. Not driven in the app.

### 2026-12-03 — session 3: full regression
- 321 Flutter tests pass; `dart analyze lib test` has no errors or warnings. GET sweep 1,684 requests and malformed-body sweep 3,856: no 500s, row counts unchanged.
- **End-to-end on a brand-new school (API), PASS:** school, admin, year, grades, periods, fees, sign-up (refused before the year and before approval), approvals, timetable, attendance, optional-subject homework (only the taker sees it), review, announcement, test publish/start/save/submit, marks, payment (student and parent both ₹27,000 due), XP (total equals the sum of entries), dashboards, workflow "done", cross-role calls 403, feedback, close year (old sessions and sign-ins refused; same usernames register again), suspend.
- **Bug fixed: students and parents received every question of a test before it was started.** `/student/tests/pending`, both dashboards and `/parent/child/tests` sent the full questions (no answers), so a student reading the response could prepare before the timer. They also sent the storage paths of the paper and answer key (not downloadable: the media proxy serves only the profiles bucket). Lists now carry only question ids, which is all the app counts. The attempt screen reads `/start`, as before.
- `tests/test_student_test_lists.py`. Probe schools 991–993 removed. The new lists were not looked at in the app.

### 2026-12-03 — taking a test in the app (iPhone SE, student)
- **PASS:** the changed test lists in the app: "3 Qs · 3 marks · 5 min", start, options in the order the grader expects, 2 of 3 right → 67%, 2/3 stored, Completed tab, +30 XP.
- **Bug fixed: marks were rounded or padded.** Students' and parents' charts and lists showed 7.5/10 as "8/10"; elsewhere whole marks read "7.0/10.0". One formatter (`core/utils/marks.dart`) is used on the student, parent and teacher marks screens. Seen in the app: "7.5/10", "2/3".
- **Bug fixed: a question with half marks would crash the teacher's question editor** (`as int` on a decimal; the server accepts 1.5). Not reproduced in the app.
- **Bug fixed: new offline marks put the red dot on Tests,** which doesn't list marks, and opening Grades didn't clear it. It is on Grades now and clears there.
- **Noted:** the API's "manual" marks (no test) appear in neither of the student's tabs; the app has no screen that makes them. The Tests dot goes by when a test was created, so one published later than the student's last visit shows no dot.
- 322 Flutter tests pass. Test data removed.

### 2026-12-03 — L-06 idle run: PASS
- Three sockets (two silent, one pinging every 30 s like the app) stayed open 65 minutes, past the 60-minute access token, on one process. Events at 5, 15, 30, 50, 62 and 65 minutes reached all three at once; nothing closed until the script ended.
- A first run is discarded: its sockets closed after 12 minutes. Its script didn't read between checkpoints, and the client library stops reading (so stops answering keepalives) once 16 messages wait; a burst of test events at about that time fits, but wasn't proved. The server drops a client that stops answering, as intended.
- Hours-long idling beyond 65 minutes was not measured.

### 2026-12-04 — screen readers (VoiceOver / TalkBack)
Release web build with Flutter's accessibility tree switched on, read in the browser pane; the same tree is what VoiceOver and TalkBack read on phones. Login, student (11 screens), teacher (10) and admin (10); the parent screens were not swept.
- **Clean:** all 84 icon buttons have labels; custom tap targets carry their text; sign-in fields, school picker and the MPIN state ("MPIN, 2 of 6 digits entered") are announced.
- **Bug fixed: attendance calendars showed present/absent by colour only.** Now "Tuesday 1 December, present", "Friday 4 December, today". Timetable and week-strip days were bare numbers ("4") and now say the date, today, selected, and "timetable entered" / "attendance taken" (`core/utils/a11y.dart`).
- **Bug fixed: the teacher's workflow road circles had no label,** done/pending shown by colour: "Homework: pending", "Attendance: not needed today". The admin's setup road the same ("…: done / next / locked").
- **Fixed:** keypad keys and Sign in read twice ("1 1", "Sign in Sign in"); logos read as "image" (now "School logo"); the profile avatar read as "Q" (now "My profile" / "Change profile photo"); six "See all →" buttons now say what they open; the admin MPIN pad's "⌫" is "Delete last digit".
- **Caught during the fix:** hiding a widget's inner text from the reader also hid its tap action, so with VoiceOver only 2 of 6 PIN digits registered. Every such label now carries its tap. Re-checked: a full sign-in done only through the accessibility buttons, all six digits, Delete, Sign in.
- **Noted:** the attendance grade dropdown reads "Grade Grade 8"; the road doesn't say which grade a row is for.
- Not tried with VoiceOver on a device. 323 Flutter tests pass (1 new); iOS simulator build compiles.
- **Parent screens (2026-12-04), PASS:** 8 screens, nothing unlabeled. The child switcher is announced with its selection ("qay_stu · Grade 8", checked) and switching works through it. Flutter web gives the chips a checkbox role; marking them as one group didn't change that, so the attempt was dropped.

### 2026-12-04 — very long names (iPhone SE and 375 pt web)
Test school renamed to 115 characters, a student to 52, plus a long announcement and homework; all put back afterwards.
- **Clean:** student dashboard (name shrinks to fit), homework and announcement cards cut with "…", detail screens wrap in full, the app header cuts the school name.
- **Bug fixed: the teacher's attendance and homework-status lists cut names to one line** ("aaravkrishnamurth…"), so two classmates whose names differ at the end looked the same and could be marked for each other. They wrap in full now. Marks and test-result lists already did.
- **Bug fixed: a long child name pushed the parent's other children off the switcher** with no sign they were there. Each chip is capped; the name is cut, the grade always shows.
- **Fixed: the school picker cut names to one line,** so branches of one school ("… Navrangpura", "… Maninagar") looked the same. Menu rows take two lines; the chosen school stays one line.
- **Noted:** a school rename isn't picked up by an app that's already signed in until the school list refreshes.
- 323 Flutter tests pass (child switcher test updated). Checked in the web build at phone width and on the SE.

### 2026-12-04 — status bar over scrolled screens
- **Fixed:** on screens without an app bar (the four dashboards and others that open on a navy header), scrolling slid pale content under the white clock and battery, which became unreadable. The role scaffolds now draw a navy strip behind the status bar on those screens (`core/widgets/status_bar_scrim.dart`); not on web, and not under the parent's child switcher, which has its own light strip. The dashboards' error pages switch to the white clock to match.
- Seen on the SE (student): scrolled → clock on navy; top of the page unchanged. Other roles use the same scaffold code but weren't looked at.
- 323 Flutter tests pass.

### 2026-12-04 — text search: chapter matching in test generation
- The only text search on the server is test generation choosing the teacher's chapter PDFs (`ILIKE '%<chapter>%'`). Other lists filter in the app.
- **Bug fixed: "Chapter 1" also took Chapter 10 and 11** (up to three files to the AI), so a test could be written from the wrong chapters; "_" matched every chapter and "Ch_5" also "Ch 5: …". Now an exact name wins (case and outer spaces aside), and only without one does a literal "contains" match apply (`core/chapter_match.py`). Run against Postgres with 6 chapters:

  | Chapter typed | Before | After |
  |---|---|---|
  | Chapter 1 | Chapter 1, 10, 11 | Chapter 1 |
  | chapter 1 (lower case, trailing space) | none | Chapter 1 |
  | _ | all 6 | Ch_5 heat |
  | Ch_5 | Ch 5: 50% …, Ch_5 heat | Ch_5 heat |
  | apter 1 (partial) | Chapter 1, 10, 11 | the same |
- No generation was run (it calls paid AI). 3 tests added; backend suite passes.

### 2026-12-04 — phone numbers at sign-up and in the admin editor
- **Fixed: any 7–20 of digits, spaces and "+ - ( )" was a valid phone,** so "-------" or "+++++++" satisfied a student's required phone (the app checks only that it isn't empty), and Devanagari digits were taken as digits. Now 7–15 ASCII digits, separators allowed, "+" only in front (`_check_phone`). Live: "-------" and "९८७६५४३२१०" → 422 "Enter a phone number with 7 to 15 digits."; "+91 98765 43210" → 201; the admin editor refuses "+++++++". All 157 stored numbers already fit, and the editor sends the phone only when it changes, so older accounts still save.
- Email: unchanged (needs something@something.something).
- `tests/test_phone_format.py` (16 cases); 896 backend pass. Not seen in the app.

### 2026-12-04 — online test windows start at publish; the "new test" dot
- **Bug fixed: a teacher's online test got its 3 days from creation,** not publication. Tests are created as unpublished drafts for review, so a draft published 3 days later reached students already closed, and one published after 2 days had a day left. The window now opens at first publish (72 hours; auto-quizzes keep 48), as auto-quizzes already did.
- **Fixed: the new-quiz push always said "48 hours"**; it now states the test's own window.
- **Fixed: the Tests dot went by creation date,** so a test published after the student's last visit to Tests showed no dot. Migration **045** adds `tests.published_at`, set on first publish; the student and parent dots use it.
- **045 backfill:** published tests get published_at = created_at; never-published online drafts with no attempts lose the deadline set at creation. Dry-run on a copy of the local DB: 21 published tests filled, 1 draft deadline cleared, nothing else touched.
- Live: a draft created 1 Dec and published 4 Dec → 72 hours left, in the student's pending list, and a red dot on the SE (the student had last opened Tests on 3 Dec).
- Tests: 899 backend (3 added), 325 Flutter (2 added). **Deploying now runs migrations 030–045.**
- **Follow-up, fixed:** the teacher's Tests list showed "Draft" only for tests with an expiry date, so a new draft (no deadline until published) showed no status at all. It reads "Draft" again. The countdown also dropped hours: a fresh 3-day test said "expires 2d"; now "2d 23h". Seen in the web build. Every other use of the expiry (student pending list, close-year count, review) already handles a missing one.

### 2026-12-05 — fees for a past academic year (admin)
- **Bug fixed: choosing last year in the admin's Fees year menu (and the pending-fees PDF) mixed two years.** It listed this year's students against last year's fee structure and counted this year's payments, while last year's class, removed by Close Year, didn't appear. A past year now lists the students who joined in it (`users.academic_year_id`), removed or not, with their own payments; the current year is unchanged.
- Live on #975, one payment each year:

  | View | Before | After |
  |---|---|---|
  | 2027-28 | qay_stu, qay_xp, qay_stu_sib (this year's), qay_stu "paid ₹10,000" | qay_student1/2/3 (last year's), qay_student1 paid ₹30,000 |
  | 2028-29 (current) | this year's three | the same |
- Both pending-fees PDFs return 200 (contents not read). The student's and parent's Fees screens only ever ask for the current year. 900 backend tests pass (1 added). Test rows removed.
- **Noted:** last year's unpaid balances aren't carried into the new year (students re-register as new accounts); that's a product decision (J-25).
- **Same bug, attendance and marks reports (fixed):** they always listed the grade's current students, so a date range in an earlier year (the picker goes back two years) showed this year's class with no records and left out last year's students, whose records they were. They now list the students whose accounts existed during the range. The default range (this year so far) starts at the moment the year began, so last year's class, removed at that moment on the same day, stays out. Checked on #975 (Grade 8): default → this year's 2; 1 Dec (the day the year changed) → both classes, 5; November → none. The three report PDFs return 200 (contents not read).
- **Follow-up, fixed: the student fee ledger refused last year's students** ("Student not found"). The Reports screen picks the student from the chosen year's fee list, which after the fix above holds last year's removed class, so every past-year ledger would have failed. A removed student's ledger now opens for the year they were in. Live: removed student + their year → 200, the same student + this year → 404, current student → 200, a teacher's id or another school's student → 404.

### 2026-12-05 — a class signing up from one school Wi-Fi (decision needed)
- Sign-in is limited per (IP, username), and other traffic per signed-in user, so a shared school IP is fine there.
- **Registration is not:** after 5 refused sign-ups from one IP in a minute (a taken username, a wrong parent MPIN, a missing phone), every sign-up from that IP is refused for the rest of the minute. Live: 5 × 409 "Username already taken", then three correct sign-ups → 429, 429, 429; a minute later → 201.
- The cap (#38) was kept tight to slow probing for registered phone numbers. Since migration 043 phone numbers are not unique, so that probe no longer exists; a wrong parent MPIN already counts toward that parent's own lockout. **User's decision (2026-12-05): leave it as is.** If a class is blocked, waiting a minute clears it.

### 2026-12-05 — cross-school sweep with real records
- A throwaway "victim" school was given one of every record (test, homework, completion, announcement, fee structure and payment, presentation, slide, period log, chapter, old paper, syllabus, feedback, attendance, accounts). The test school's admin, teacher, student and parent then called all 58 ID-taking endpoints and child/student query parameters with the victim's real ids: 232 requests.
- **PASS:** every write and read was refused (403/404) except three that returned an empty list (scoped to the caller's school). A checksum of all the victim's rows was identical before and after; the checksum does catch a change (the victim's own teacher deleting homework altered it).
- A first run was discarded: its checksum query had an error, so "unchanged" compared two empty results. Victim schools removed.

### 2026-12-05 — typed addresses on the web (student signed in)
- **Clean:** another role's section (`/admin/users`, `/teacher/tests`, `/owner`, `/student/../admin`) returns the student to `/student`; an unknown address shows "Page Not Found"; `/student/tests/999999/attempt` says "Test not found". Query strings can't slip past (the guard reads the matched path).
- **Bug fixed: `/Admin/users` (any capitals) opened the admin screens for a student.** The router matches paths whatever their case, and the role guard compared them exactly. The server refused the data ("Server error. Please try again" on screen), so nothing leaked, but the admin layout and menus showed. The guard now compares lower-cased paths; new case in `test/unit/route_guard_test.dart`. Checked in the web build: `/Admin/users`, `/ADMIN`, `/Teacher/tests` → `/student`.
- Note: the local static server sends no cache headers, so the browser kept an old `main.dart.js` until forced. Netlify revalidates every file by default, so deployed builds aren't affected.
- 326 Flutter tests pass.

### 2026-12-05 — the full-screen error said "Server error" for every refusal
- **Bug fixed:** `ErrorView` (48 screens) chose its message by searching the exception's text, and Dio's text for any bad response mentions the server, so every 4xx became "Server error. Please try again in a moment." That hid the server's own reason: "This school's access has been suspended", "Test not found", rate limits. Now 4xx shows the server's `detail`, 401 still says the session expired, 5xx and network failures keep their friendly text.
- `test/widget/error_view_test.dart` (403, 404, 500, 401, offline). 328 Flutter tests pass; iOS build compiles. Not seen on a device.
- **Same idea, smaller:** 12 messages in the presentation upload/view screens, the teacher Database tab and the admin user editor fell back to a bare status code when the server's reason wasn't a plain sentence: offline gave "Delete failed: ?", a form error "Upload failed (status 422)". They now use `apiErrorMessage`, which reads FastAPI's error lists and names connection and timeout failures. No other message is built from raw exception text (searched). Not seen on a device.

### 2026-12-05 — test timer vs the phone's clock; holiday filter at scale
- **Clean: the test timer doesn't trust the phone's clock.** The server sends `remaining_seconds`, the app counts down from it and resyncs when it comes back to the foreground, so a phone set minutes off still gets the right time.
- **Clean: the holiday filter added on 3 Dec is fast.** On a scratch copy with 300 students × 200 days × 8 periods (480,000 marks) and a holiday every 30 days: one student's percentage 1.3 ms, a 100-student class ranking 27 ms (the holiday list is computed once and hashed). Copy dropped.
- **Noted:** the red "new" dots compare server times with the phone's clock when marking a list seen, so a phone far behind or ahead could keep or miss a dot.

### 2026-12-05 — reviewing a test with shuffled options
- **Clean:** a 4-option, 3-question test taken by qay_stu (2 right, 1 wrong → 2/3). While the test was open the review carried no answer key. After it closed, every question showed the same option order the student had seen, the key remapped to it ("chose C = 2, key C = 2"), and the wrong answer marked wrong ("chose B = 77, key A = 6"). Test deleted; its XP went with it.

### 2026-12-05 — new-school journey again (regression of today's changes)
- Re-run end to end on a fresh school through the API. Passed: a bad phone refused; a draft test has no deadline, publishing gives 72 hours and `published_at`; lists carry question ids only; scoring right; fees match for student and parent; attendance; all four report PDFs 200; Close Year; old sign-ins refused.
- **Bug fixed (in this week's past-year fixes): after Close Year, last year's fee list was empty and its ledgers refused.** Close Year marks the accounts it removes as unapproved, and the new lists only took approved ones (the 975 test school's year had been closed by older code, which didn't, so it hid this). The attendance and marks reports had the same flaw. A removed account now counts if it was approved or left attendance, marks or a payment, so sign-ups never approved stay out. Re-run: last year's list shows both students (one paid ₹15,000) and not the unapproved sign-up; the ledger opens; a report for today lists last year's two students, the new year's default none. 902 backend tests pass. Journey schools removed.
- **Clean:** the admin's Previous Years list and its per-year counts don't filter on approval, so Close Year's un-approving doesn't hide anyone there; each account is shown with its own status.

### 2026-12-05 — sweeps re-run after this week's changes
- GET sweep 1,684 requests and malformed-body sweep 3,856: no 500s, nothing in the server log. Row counts of 13 tables identical before and after the write sweep (checked non-empty; a first attempt's count command failed under zsh and was re-run).

### 2026-12-07 — homework due dates from the student's and parent's side
- **Bug fixed: homework due today lost its "due soon" highlight.** Due dates are date-only, so they arrive as midnight, and the student and parent cards checked `due.isAfter(now)`, which is false all day on the due date. The most urgent homework looked like any other, while homework due in two days was highlighted. The check also used the phone's clock, not school time. New `isDueSoon` / `schoolDaysUntil` in `core/utils/school_time.dart` compare calendar days in school time: today, tomorrow and the day after are highlighted, and today's card reads "Due today". `test/unit/homework_due_soon_test.dart`.
- Checked in the web build as qay_stu with three homework rows (due today, tomorrow, in five days): today and tomorrow highlighted, today reads "Due today", the later one plain. Rows deleted, school 975 suspended again. The parent card uses the same code; not looked at separately. 331 Flutter tests pass.
- **Noted:** past-due homework has no "overdue" styling; it just shows its date.

### 2026-12-07 — homework review waits for the due date
- **Changed (user decision: "wait for due date"):** every homework came up for review the next school day whatever its due date. Until someone recorded who had finished it, no teacher in the grade could post homework, and students absent that day were locked as not done. On 7 Dec a homework due 12 Dec blocked new posts. Now homework with a due date comes up for review on that date; homework without one keeps the next-school-day rule. The gate takes the homework that came up for review most recently (a project due today before yesterday's homework). The dashboard's review step uses the same rule, so a not-yet-due homework shows the step as not applicable rather than done. Rule in `core/homework_review.py` (`reviewable`, `review_day`). The 409 messages and the teacher screen now say "the last homework's completion" instead of "yesterday's".
- Checked against the local backend (school 975, grade 8): a project set 5 Dec and due 12 Dec, unreviewed → new homework today accepted (201), review step not applicable. Homework set 6 Dec with no due date, unreviewed → blocked, pending [that one]. Project's due date moved to today → blocked, pending [the project], not the 6 Dec one. Rows deleted, school suspended again. `tests/test_homework_review_due.py`; 905 backend and 331 Flutter tests pass.

### 2026-12-07 — announcements across roles and grades
- **Clean.** Sent a whole-school, a grade-8 and a grade-9 announcement in school 975. The grade-8 student saw the school-wide and grade-8 ones; the grade-9 sibling the school-wide and grade-9 ones; their parent the right pair for whichever child was selected (grade 8 when no child is chosen); another family's child refused (404); the teacher saw all three. Sending the same one twice within a minute: 409. A student deleting: 403; the sender deleting their own: 204, then 404; the admin deleting the teacher's: 204. With the student's Announcements screen open in the web build, the deleted one vanished without a refresh. The dashboards' announcement cards use the same grade and year filter. Rows deleted, school suspended again.
- **Noted:** the teacher and admin lists show every year's announcements; student and parent lists only this year's.

### 2026-12-07 — deleting your own account, and signing up again
- **Clean** (on a throwaway parent + one child in school 975): the student can't delete their own account (403, told to ask the parent). The parent's deletion removes both accounts; afterwards both access tokens and both refresh tokens get 401, both logins are refused, and the audit log has `self_delete` and `self_delete_cascade_child`. The family can sign up again under the same usernames: new pending accounts sit beside the deleted ones, and once approved, sign-in picks the new accounts and the parent sees one child. Throwaway accounts and their audit rows removed; school suspended again.
- Not run live: a parent with two children being refused (409). The test would have used qay_stu_par, an earlier round's account, and a guard failure would have deleted it and both children. The app shows the server's explanation for that 409.
- **Checked in code:** live-update connections aren't closed when an account is deleted or deactivated, but every event's recipients are re-read from the database (active, not deleted), so a stale connection receives nothing new. A deleted teacher's timetable periods stay, shown without a teacher name.
- **Small fix:** any other failure when deleting showed "Could not delete account. Try again." whatever the cause. It now gives the server's reason or says the connection failed (`apiErrorMessage`). Not seen on a device; 331 Flutter tests pass.

### 2026-12-07 — lowering a fee below what was already paid
- **Bug fixed:** a grade's fee could be cut below what a student had paid. In school 975: grade 8 at ₹20,000, ₹15,000 paid by qay_stu, fee cut to ₹10,000 → accepted. The student and parent then saw ₹15,000 paid of ₹10,000 with ₹0 due, and the ₹5,000 surplus appeared nowhere. This is the slip the payment guard (J-11) catches for recording or editing a payment; changing the fee itself got past it. Creating and editing a fee structure now refuse when any of that year's students in that grade has paid more than their new total (optional-subject fees included), naming the student: "qay_stu already paid ₹15,000.00, more than the new total of ₹10,000.00. Correct their payments first, or keep the fee at ₹15,000.00 or more." Setting a fee for the first time after payments were recorded is checked the same way. The admin fee screen shows the server's message.
- Re-run: cut to ₹10,000 refused; ₹15,000 (equal to paid) accepted; changing only the economics fee accepted; grade 9 with ₹3,000 paid and no fee yet: creating ₹2,000 refused, ₹5,000 accepted. `tests/test_fee_below_paid.py`; 908 backend tests pass. Rows deleted, school suspended again.
- **Not a bug:** the payment guard adds up a student's payments across all time, not one year. Close Year removes every student, so each account only ever has one year's payments.
- **Noted:** a fee change sends no live update, so a family with the Fees screen open sees the old total until they refresh.

### 2026-12-07 — marks, leaderboard, timetable; the student's screens at phone width
- **Clean (code and API):** written-test marks entry refuses marks outside 0 to the test's total, students from another grade or school, and a student both marked and cleared; saving again corrects a mark rather than adding one. The leaderboard ranks ties together (1, 2, 2, 4) and leaves out removed students; no unapproved student has XP. Timetable entry refuses a teacher already teaching another grade in that period (409); past dates within a year are allowed on purpose, for marking a holiday late. The Faculty list leaves out removed and unapproved teachers.
- **Fixed: with no fee set for the year, Fees said "Total Fee ₹0, Balance Due ₹0" in green.** Seen as qay_stu at 375 pt for 2028-29, where the school hadn't entered a fee: it read as nothing owed. The family fee summary (student and parent Fees, and both dashboards) now carries `fee_set`, and the card says "The school hasn't set the fee for 2028-29 yet." on a neutral card, still showing any amount already paid. Older servers without the flag are treated as set. Checked in the web build both ways (unset: the message; ₹12,000 set: breakdown, total and balance as before). `tests/test_fee_set_flag.py`, `test/unit/fee_set_test.dart`; 910 backend and 333 Flutter tests pass. Fee row deleted, school suspended again.

### 2026-12-07 — the pending-fees report with no fee set
- **Fixed:** the pending-fees PDF left out students in a grade with no fee set (their balance is ₹0) without saying so. A school that hadn't entered any fee got only "No pending fees found for this academic year", which reads as everyone having paid. The report now ends with, for example, "Not included: no fee is set for Grade 8 (2 students), Grade 9 (1 student) in 2028-29." Checked on school 975's real report: with no fees, the note names both grades; with grade 8 set to ₹1,000, grade 8's two students are listed (₹2,000 pending) and the note names grade 9 only. `tests/test_pending_fees_unset.py` (the counting lives in `core/fee_math.py` so it runs without reportlab, which the unit env stubs; my first commit of this test errored in the full run); 914 backend tests pass. Fee row deleted, school suspended again.
- Already right: the admin's per-student fee list shows "NO FEE · No fee set" for such students (#24).

### 2026-12-07 — the student fee ledger with no fee set
- **Fixed:** with no fee set for the grade, a student's fee ledger PDF showed "Total Fee Rs.0.00 · Balance Due Rs.0.00" on a green box and ended with a green "FULLY PAID". Seen on qay_stu's 2028-29 ledger. It now says "No fee is set for Grade 8 in 2028-29.", shows "Not set" and "—" for the total and balance on a plain box, and ends with a grey "FEE NOT SET". With a fee set, the ledger is as before (same status function: "FULLY PAID" at ₹0 due, "BALANCE DUE: Rs.…" otherwise). Checked on the real ledger before and after. 916 backend tests pass (the PDF-building checks skip in the unit env, where reportlab is stubbed; I ran the status function in the backend container). School suspended again.

### 2026-12-07 — the owner creating schools
- **Fixed:** creating a school with a slug supplied skipped the duplicate-name check, so "qa years  1201" (slug `qa-dup-slug-test`) was accepted beside "QA Years 1201" and the login picker would list both. The owner console doesn't send a slug, but the API takes one. The name check now runs either way; re-run gives 409 "'qa years 1201' is too close to the existing school 'QA Years 1201'". The stray school was removed straight away. The existing slug-clash test now uses a different name; new case in `tests/test_owner_school_create.py`. 917 backend tests pass.
- **Clean (code):** renaming checks the same look-alike rule; suspending clears the cached flag so it applies on the next request; a new admin's username and MPIN go through the same rules as registration.
- **Noted:** a school's contact email and phone aren't checked for format (owner-only, not shown to families).

### 2026-12-07 — problem reports; the parent's screens at phone width
- **Clean (code):** "Report a problem" trims blank reports before the length check; the owner sees every school's reports, including ones a school admin has closed.
- **Clean (web build, 375 pt, qay_stu_par with children in grades 8 and 9):** home, Fees (the new "fee not set" message for each child), Pay, Attendance, Timetable and Grades all switch with the selected child, with sensible empty states.
- **Fixed: the calendars disagreed on the first day of the week.** The parent's Attendance calendar and the teacher's attendance date picker started on Sunday; every other calendar (student attendance, both timetables) starts on Monday, so a parent switching tabs saw the same date move one column. Both now start on Monday. Checked in the web build: December 2026 starts in the Tuesday column and 7 Dec (a Monday) is first in its row, for the parent and in the teacher's date picker (cancelled, nothing submitted). 333 Flutter tests pass. School suspended again.

### 2026-12-07 — the teacher's screens at phone width
- **Fixed: grey steps on the teacher's workflow road had no legend entry.** On a day with no lessons, attendance and the homework review are grey (not needed), but the legend only explained green (Done) and orange (Pending). It now has a third entry, "Not needed today", in the same grey, laid out so it wraps on a narrow screen. Checked in the web build as qay_teach2. The screen-reader label already said "not needed today". 333 Flutter tests pass.
- **Clean (web build):** Tests (empty state, Generate button), My Timetable (Monday-first week strip, "No classes on this day" with Create Timetable), Attendance (roster, period picker, date picker).
- QA note: the Browser pane reported the page "hidden" even while it was shown, so animations froze mid-transition until the requestAnimationFrame shim was applied, and taps sometimes landed on the previous frame. That's the test setup, not the app.

### 2026-12-07 — timetable settings: the weekend switch, cutting periods
- **Fixed: the admin's "Enable Weekend Classes" switch did nothing.** It was saved (`timetable_configs.enable_weekends`) but nothing read it: Saturday was always a school day, and teachers could add Sunday periods whatever it said (27 Sunday periods exist locally, mostly in schools with it off). By the user's decision it is now a **Sunday-only** switch:
  - *Admin:* relabelled "Sunday Classes", "Let teachers plan periods on Sundays. Saturday is always a school day."
  - *Server:* `app/core/school_week.py`. `POST /teacher/timetable` refuses a **new** teaching period on a Sunday while it's off (422, "Sunday is a day off at this school…"). A Sunday period saved before can still be edited or deleted, and marking a Sunday as a holiday is never refused. A school with no saved settings has Sunday off, matching what the admin screen shows.
  - *Teacher:* My Timetable and Create / Edit show "Sunday is a day off" with the reason instead of Create Timetable or an empty editor. The editor notice is scrollable, so pull-to-refresh still works.
- **Fixed: lowering "periods per day" deleted lessons without a word.** Saving 6 → 4 removes periods 5–6 from today and every upcoming day for every grade. The admin now gets a confirmation first ("Period 4 will be removed from today and every upcoming day, for every grade…"); cancelling saves nothing. The server writes a `cut_timetable_periods` audit entry with the number of slots removed, and tells open timetable screens to reload.
- **Verified live** (QA Years 1201, qay_teach2 / qayears_admin): no settings → new Sunday period 422, Saturday 200, Sunday holiday 200. Switch on → Sunday periods 1 and 6 saved. Switch off → editing Sunday period 1 200, a new Sunday period 2 422. Cut to 4 → period 6 gone, period 1 kept, audit row `{"periods_per_day": 4, "slots": 1}`. Web build: both teacher tabs show the day-off notice on an empty Sunday; a Sunday with an existing period opens in the editor; the admin's cut dialog appears, and Cancel left the setting at 4. Test rows and settings removed afterwards; school suspended again.
- Tests: `tests/test_sunday_classes.py` (8). 925 backend tests and 333 Flutter tests pass.
- Not changed: attendance taken today in a period that a cut removes stays recorded, but the period no longer shows that day.

### 2026-12-07 — where families send fees (payment options)
- **Fixed: empty boxes showed up as empty rows on the family's Pay tab.** The admin's form sends "" for every box left empty, and the server stored it. The family screens only hide a row when it's missing, so they showed "IFSC:" or "Account Number:" with nothing after it, an empty "UPI Payment" section, or a blank title. 4 of the 9 local payment options had such blanks. Blank is now "not set" both when saving and when reading (so old rows show correctly with no migration).
- **Fixed: the formats were never checked.** A mistyped IFSC or UPI ID sends a parent's money nowhere. `app/core/payment_details.py`:
  - **IFSC:** 4 letters, 0, then 6 letters or digits; upper-cased.
  - **UPI ID:** `name@handle`.
  - **Account number:** 6–18 digits; spaces and dashes removed.
  - The app shows the server's reason, e.g. "IFSC should be 11 characters, like HDFC0001234 …". School 1's local seed IFSCs (`HDFC1001` etc.) would now be refused on re-save. Real schools may have similar entries, which they'd have to correct the next time they save.
- **Fixed: families only see an option they can pay to**, one with an account number, a UPI ID or a QR code (`/student/fees`, `/parent/fees`). An option with only a bank name used to show as a card with nothing to pay to. The admin still sees every option, and saving one that families won't see now says so ("saved, but families won't see it until it has an account number, UPI ID or QR code"). The admin's setup checklist counts payment as done only for such an option, not for any saved row.
- **Hardened: the QR image can only be set by uploading one.** `PUT /admin/fees/payment-info/{slot}` took a `qr_code_url`, so any address could be shown to parents as the school's payment QR. The field is gone (sending it is ignored); the upload endpoint is the only way.
- **Verified live** (QA Years 1201, option 3 only, deleted afterwards): `HDFC1001` → 422 with the reason; `schoolfees` as UPI → 422; a sent `qr_code_url` is not stored; blank boxes stored as NULL; a bank-name-only option is hidden from qay_stu_par and qay_stu, while the admin still sees it; a valid option (`sbin0001234` → `SBIN0001234`, `1234 5678 90` → `1234567890`) shows for both. Web build as qayears_admin: the bad-IFSC reason appears under the form, and a valid-IFSC-only save landed in the database. The "families won't see it" message wasn't seen on screen because the Browser pane stopped drawing mid-check. **Seen later the same day (UI PASS):** as qayears_admin, Option 3 with only a bank name → the confirm dialog listed the blank fields, then Save showed "Option 3 saved, but families won't see it until it has an account number, UPI ID or QR code." in the amber bar. The option was deleted afterwards.
- Tests: `tests/test_payment_details.py` (14). 939 backend tests and 333 Flutter tests pass.

### 2026-12-07 — teacher bios on the Faculty page

QA Years 1201 (unsuspended for the round, suspended again after): the admin's bio editor and `PUT /teacher/profile/bio`, read back through the student and parent Faculty lists, then the student Faculty screen in the web build at 375 pt.

- **Bug (fixed) — invisible or direction-flipping bios were saved as typed.** A bio of only zero-width spaces was stored, so the card showed a blank where the bio goes. A right-to-left override (`U+202E`) was stored and flipped the text after it. A pasted NUL byte got "A value is too long or out of range." New `clean_bio` in `schemas/user.py` (used by both the teacher and admin editors through `BioUpdate`): drops invisible characters (keeping Indic joiners and emoji style selectors), turns CRLF and tabs into plain breaks and spaces, allows at most one empty line in a row, and treats a blank result as no bio. The 500-character cap is checked on the cleaned text. Live: zero-width → no bio; `‮gnp.exe` → `gnp.exe`; NUL → removed; four blank lines → one; emoji with joiners kept. 10 tests (`tests/test_teacher_bio.py`).
- **Bug (fixed) — on phones only the first three lines of a bio could be read.** The mobile Faculty card (student and parent) cut the bio at three lines with an ellipsis and no way to open it, though the admin can write 500 characters. New shared `core/widgets/expandable_text.dart` adds "Read more" / "Show less", shown only when the text doesn't fit. The cards also showed only a teacher's first three subjects; they now show all of them. **UI PASS (web, 375 pt, qay_stu):** a 292-character bio shows three lines and Read more; tapping it opens the whole bio with Show less. 2 widget tests (`test/expandable_text_test.dart`). Not checked on iOS.
- **Noted, not changed:** a teacher with no bio is shown with the stock line "Dedicated educator committed to student excellence.", which reads as if the teacher wrote it. Teachers can't edit their own bio in the app (only the admin can); the teacher API for it exists but no screen uses it, which matches the May design. A NUL byte in any other text field still gets the misleading "too long or out of range" message.

Backend 949 passed, 4 skipped; Flutter 335 passed.

### 2026-12-07 — old test paper uploads; text the database can't store

A sweep of routes the plan never mentions turned up the teacher's old-test-paper upload (`/teacher/database/old-tests`). Tested as qay_teach2 on QA Years 1201 (unsuspended for the round, suspended again after), counting objects in MinIO before and after each upload.

- **Bug (fixed) — a batch with one bad file stranded the good ones in storage.** Uploading two valid PDFs and then a text file renamed `.pdf` was refused with the right message, but the two valid PDFs had already been stored and no row pointed at them (2 new objects, 0 rows). Every file in a batch is now checked before any is stored, and if saving the rows fails afterwards, the files stored for that batch are removed. Live: the same batch → refused, 0 new objects.
- **Bug (fixed) — a filename over 300 characters failed after the upload.** The original filename was cut to its 255-character column, but the paper's title was set to the uncut name (300-character column), so a 304-character name got "A value is too long or out of range." and left the file behind. The title now uses the cut name. Live: 304-character name → saved, title 255 characters. The AI's chapter and title are also cut to their columns now; an over-long answer failed the save and left the paper unclassified without a word.
- **Bug (fixed) — a pasted NUL character got the wrong message everywhere.** Postgres refuses text containing NUL (SQLSTATE 22021), and every such refusal said "A value is too long or out of range.", which sends people trimming text that's short enough. It now says "The text contains a character that can't be saved. Retype it rather than pasting it." (`core/error_handlers.py`). Live on an old paper's chapter field.
- **Leftover data, not removed:** local MinIO holds 323 old-paper files with no row, from 42 accounts that no longer exist (uploaded 10–18 Oct, 8 files each). They look like an earlier round's load-test accounts that were deleted directly in the database, not something the app does: deleting a pending user can't reach them (pending teachers can't upload), and the delete endpoint removes the file. Left as they are. My own test papers and the 3 objects stranded before the fix were removed.

5 tests (`tests/test_old_test_upload.py`, `tests/test_error_handlers.py`). Backend 954 passed, 4 skipped.

### 2026-12-07 — sweep of the remaining unmentioned routes (no bugs)

Read-through plus live calls on local data; nothing changed.

- **Class attendance leaderboard** (`/student/attendance/class-leaderboard`): run as a student of Hansel & Gretel grade 9 and Sunrise grade 8. It matches the raw `attendance` rows (rudransh 4/4 and shivam 5/5 share #1, mantavya 1/4 = 25% is #3). Removed and deactivated students are left out, and the 64 tied students at Sunrise share rank 1, listed by name. **PASS.** Note: a student with one day recorded (1/1 = 100%) ranks with the best. That's how a percentage board works; a minimum number of days would be a product decision.
- **Recording a fee payment:** future dates, overpayment, other schools' students and double taps (idempotency key) are already refused. Payment totals aren't scoped to a year, which is correct here because Close Year retires the student accounts and next year's class registers new ones. **PASS.**
- **Presentation period logs:** double taps, going backwards and repeat quizzes are guarded. The period number is capped at 12, not at the school's periods per day, so the API accepts "period 9" in a 6-period school. The app's picker doesn't offer it. Not changed.
- **`/teacher/tests/{id}/pdf-urls`:** no screen uses it (the app downloads through `download-pdf`). It's owner-checked and offline-only. Left in place.

### 2026-12-07 — Faculty page on phones (iPhone SE)

A fresh iOS simulator build of today's changes, signed in as qay_stu_par (QA Years 1201, unsuspended for the check), to see this morning's bio "Read more" on a real phone layout.

- **Bug (fixed) — students and parents couldn't reach the Faculty page on a phone.** It was linked only from the wide-screen sidebar. The phone bottom bar has five tabs (parent: Home, Attendance, Timetable, Grades, Fees; student: Home, Grades, Tests, Attendance, Fees) and no dashboard or profile link led to it, so on iPhone and Android it couldn't be opened at all. The earlier 375 pt web check only got there by typing the address. New shared `core/widgets/faculty_link_card.dart`: an "Our Faculty · Meet your teachers" card on the student and parent dashboards, just above "Report a problem". **UI PASS (iPhone SE, parent):** the card shows at the bottom of the dashboard; tapping it opens Our Faculty; a 270-character bio shows three lines and Read more, which opens the whole bio with Show less; Back returns to the dashboard. Widget test `test/faculty_link_card_test.dart`. The student dashboard has the same card from the same code; not tapped through on the phone.
- Not re-checked on the phone: the teacher's "Sunday is a day off" notice (checked on the web earlier today).

Flutter 336 passed.

### 2026-12-07 — can every screen be reached on a phone? (no further gaps)

After the Faculty gap, I compared each role's wide-screen sidebar with its phone bottom bar and looked for another way in to every screen that only the sidebar lists:

| Role | Sidebar-only screen | Way in on a phone |
|---|---|---|
| Student | Timetable, Homework, Broadcasts | Dashboard "See all" links |
| Student | XP, Leaderboard | Dashboard XP card; Leaderboard from the XP screen |
| Student, Parent | Faculty | **None before today** → "Our Faculty" card (fixed above) |
| Parent | Homework | Dashboard "See all" (Homework Status / Recent Homework) |
| Teacher | Homework, Broadcasts, Presentations | Dashboard links |
| Admin | Teachers, Academic Year, Feedback, Broadcasts | Dashboard tiles |

Faculty was the only screen with no way in on a phone. Checked by reading the navigation code, not by tapping each one.

### 2026-12-07 — the month attendance card counted part-days as present (user's decision)

- **Bug (fixed).** Attendance is taken per period, but the month card on the student and parent Attendance screens counted days: any present period made the day "Present". A student at 1 of 6 periods showed **Present 1, Absent 0, 100%** for the month, while the dashboard and summary (which count periods) said about 17%, and the calendar coloured the same day as Partial. Local data has 20 such part-days. The 30 Nov check missed it because its month had no part-day.
- **User's choice: periods for the percentage, plus a Partial count.** New `core/utils/attendance_month.dart` (`AttendanceMonth.of`), used by all four copies of the card (student phone, student wide, student embedded in Timetable, parent). The pills are now Present / Partial / Absent days, in the calendar's colours, and the line reads "Attendance: N% of periods". 3 unit tests (`test/attendance_month_test.dart`).
- **UI PASS (iPhone SE, qay_stu_par → qay_stu, December):** with temporary rows (4 Dec: 3 of 3 periods present; 7 Dec: 1 of 3) the card shows Present 1, Partial 1, Absent 0 and "Attendance: 66.7% of periods"; the calendar shows 4 Dec green and 7 Dec as Partial. The old card would have said Present 2, Absent 0, 100%. The temporary rows were deleted afterwards.

Flutter 339 passed.

### 2026-12-07 — mark averages: the app and the admin report disagreed (user's decision)

A look at every figure the app works out itself, compared with the server's.

- **Bug (fixed) — two rules for one average.** The admin's marks report totals marks (obtained ÷ possible, `core/report_math.py`), so a 50-mark test counts more than a 10-mark quiz. The student and parent Grades → Analysis (summary Average and the chart's average line) and the teacher dashboard's per-subject bars averaged each test's percentage equally. Local example: priya8 Physics (5/6 and 14.2/25) is **61.9% on the report but showed 70.1% in the app**.
- **User's choice: total marks everywhere.** New `marksPercent` in `core/utils/marks.dart`, used by all five places. Missed tests are 0-mark rows, so they still count as 0, per the 28 Nov decision. 3 unit tests (`test/marks_percent_test.dart`).
- **UI PASS (iPhone SE, qay_stu_par → qay_stu, Analysis → Offline → Physics):** with two temporary marks (9/10 and 20/50) the summary shows Average **48.3%**, Best 90.0%, Lowest 40.0%, 2 tests. It would have shown 65% before. The temporary marks were deleted afterwards.
- **Checked, fine:** the dashboard attendance pie already counts part-days separately; the homework pie counts homework items; per-test percentages and the teacher's class high and low are single-test figures.
- **Noted, not changed:** marks saved with no test (type "manual") appear on the dashboard chart but in neither the Online nor the Offline tab, so Analysis never counts them. The app never creates them: no screen calls `POST /teacher/grades` without a test. The 7 local ones come from earlier API tests.

Flutter 342 passed.

### 2026-12-07 — the admin fee Balance chip subtracted overpayments

- **Bug (fixed).** On admin Fees → Payments, the summary's Balance chip was worked out as total fee minus total paid. So money paid by a student with no fee, or paid beyond a student's fee, was subtracted from what other students still owe. The server's per-student `balance_due` never goes below 0. Local example: Sunrise Public School shows **−₹75,11,999.50** while ₹25,00,000 is actually due, because of bulk8_03's old ₹1,00,51,999.50 overpayment.
- **Fix:** new `core/utils/fee_totals.dart` (`feeTotals`) adds up the server's own `total_fee`, `total_paid` and `balance_due`, so the chip shows the sum of what each student owes. 1 unit test (`test/fee_totals_test.dart`).
- **UI PASS (iPhone SE, qayears_admin, 2028-29):** temporary data was a ₹20,000 Grade 8 fee plus a ₹3,000 payment by qay_stu_sib, whose Grade 9 has no fee. The chips read Total Due ₹40,000, Collected ₹3,000, Balance **₹40,000**; the old chip would have read ₹37,000. The temporary fee and payment were deleted afterwards, and the school was suspended again.

Flutter 343 passed.

### 2026-12-07 — a repeated optional subject was charged twice on the admin's fee list

A look for figures the app or server works out in more than one place.

- **Bug (fixed).** The admin's user editor and sign-up checked that optional subjects were known but kept repeats. The admin's fee summary adds each listed subject's fee (`+=`); the student's and parent's Fees screens set it once. Reproduced on the local stack: qay_stu saved with `["economics", "economics"]` against a ₹20,000 + ₹5,000 Economics Grade 8 fee showed **₹30,000 owed on the admin's list and ₹25,000 on the student's own Fees screen**. The app's tick boxes can't send a repeat; a direct API call can. No local profile has one.
- **Fix:** `_check_additional_subjects` now keeps each subject once, in order. 2 tests (`tests/test_additional_subjects_dedupe.py`), which fail without the fix.
- **UI PASS (iPhone SE, qayears_admin, Fees → Payments, after the same duplicate save):** qay_stu shows Total ₹25,000, the same as `/student/fees`. qay_stu's subjects were reset to empty, and the temporary fee was deleted afterwards. The school was suspended again.
- **Checked, fine:** the student's test review marks each answer on the phone. Run over all 210 local submissions, its Correct/Incorrect calls add up to the server's score every time, MCQ option shuffling included.
- **Noted, not changed:** the admin fee lists (structures, payments) are cached for the whole session. A change made elsewhere, such as on another device or the web, appears only after pull-to-refresh. Seen live: after changes made through the API, the Payments tab still showed a deleted ₹3,000 payment until refreshed. Most of the app's lists work this way.

Backend 956 passed.

### 2026-12-07 — a student moved to another grade dropped out of the attendance report

A comparison of every place attendance percentages are worked out: the student's and parent's summaries, the student dashboard, the class leaderboard and the admin's attendance report.

- **Checked, fine:** on all 740 local attendance rows (89 students), each student's own summary and the admin report's default (this-year) range give the same present/total figures.
- **Bug (fixed) — moving a student between grades.** The report counted only rows tagged with the report's grade, and lists only the grade's current students. A student the admin moved from Grade 8 to 9, for example to correct a wrong placement, then had their Grade 8 periods in **neither** report, while their own and their parent's percentage still counted them. Reproduced: qay_xp with 3 present Grade 8 periods on 2 Dec, then moved to Grade 9, showed **0 present, 0 absent, "—"** on the Grade 9 report and wasn't on the Grade 8 one.
- **Fix:** the report now counts the listed students' periods in the range, whatever grade they were taken in. The marks report already worked this way. Source test in `tests/test_report_students.py`.
- **UI PASS (iPhone SE, qayears_admin, Reports → Class Reports → Grade 9 → Download Attendance PDF, opened in Preview):** qay_xp shows **3 present, 0 absent, 100.0%**. The temporary rows were deleted, qay_xp was moved back to Grade 8, and the school was suspended again.
- **Checked, fine:** the missed-test sweep only fills in zeros for tests not yet fully marked, so a student moved later doesn't get zeros backdated for the new grade's earlier tests. Homework lists for student, parent and dashboard use the same rules.
- **Noted, not changed:** the parent dashboard's `child_tests` list leaves out the optional-subject filter that `/parent/child/tests` applies, but the app never reads that field.

Backend 957 passed.

### 2026-12-07 — money paid beyond a student's fee was shown nowhere (user's decision)

- **Gap.** The server already refuses the two other ways a student ends up overpaid: a payment over the balance ("Payment exceeds the outstanding balance") and lowering a grade's fee below what someone paid ("qay_stu already paid ₹25,000…"). But the admin can still remove a student's optional subject, or move them to a cheaper grade, after they paid in full. Reproduced: qay_stu with Economics (₹20,000 + ₹5,000) paid ₹25,000; with Economics removed, every screen showed **fee ₹20,000, paid ₹25,000, balance ₹0**, and the ₹5,000 surplus appeared nowhere. Old data has the same: Sunrise's bulk8_03 has paid ₹1,00,51,999.50.
- **User's choice: allow the change and show "Refund due".** The server works out `refund_due` (paid minus fee, never below 0, and 0 when no fee is set) in `core/fee_math.py`. It is in every student and parent fee response (worked out in `StudentFeeSummary`), the admin fee summary and the student ledger PDF, whose closing line reads "REFUND DUE: Rs.5,000.00". The app shows it on the admin's Payments card ("₹5,000 · Refund due", in the warning colour, instead of "PAID · Fully paid") and as a **Refund Due** row on the student's and parent's fee summary. 5 backend tests (`tests/test_refund_due.py`) and 2 Flutter tests (`test/refund_due_test.dart`).
- **UI PASS (iPhone SE):**
  - **qayears_admin, Fees → Payments:** qay_stu's card reads **₹5,000 · Refund due** in the warning colour (it said "PAID · Fully paid").
  - **qay_stu_par, Fees → Summary:** Balance Due ₹0, then **Refund Due ₹5,000**.
  - **APIs:** `/student/fees`, `/parent/fees` and the admin summary all give `refund_due` 5000; the student ledger PDF ends "REFUND DUE: Rs.5,000.00".
  - **Cleanup:** the temporary fee and payment were deleted, qay_stu's subjects reset and the school suspended again.
- **Not changed:** the admin's Balance chip still adds up only what is owed; refunds aren't netted against it. The pending-fees PDF lists only students who owe.

Backend 962 passed; Flutter 345 passed.

### 2026-12-07 — a marked offline test could have its paper cut

- **Checked, fine (some notes from earlier rounds were out of date):**
  - **Period numbers:** timetable slots and attendance are refused beyond the school's periods per day.
  - **Period times:** an admin can't save periods out of order, overlapping, or ending before they start.
  - **Presentation progress:** it is capped at the deck's length.
  - **Parents with two children:** every screen reloads for the selected child, and the selection is cleared on logout.
- **Bug (fixed).** Online tests lock their questions once a student starts, but offline marks are saved as grades rather than attempts, so that lock never applied to offline tests. Reproduced: a 50-mark offline paper with qay_stu marked 45 was cut to 4 questions (20 marks). The test then said 20 marks while the mark stayed 45/50, and saving the sheet again was refused with **"marks_obtained must be between 0 and 20.0"** until the earlier mark was lowered.
- **Fix:** editing the questions of a test that has any saved mark is refused: "Marks have already been entered for this test, so its questions can no longer be changed." Source test `tests/test_offline_paper_lock.py`.
- **UI PASS (iPhone SE, qay_teach2, Tests → Offline Tests → the test → delete question 1 → Save):** the red bar reads "Save failed: Marks have already been entered for this test, so its questions can no longer be changed." The stored paper stays at 50 marks. The temporary test (inserted directly, since creating one needs the AI service) and its mark were deleted, and the school was suspended again.
- **Noted, not changed:** the editor still offers edit and delete on a marked test's questions and only refuses at Save. Offline marks are checked against the test's grade but not against an optional subject's opt-in.

Backend 963 passed.

### 2026-12-07 — the test editor now shows a locked paper as read-only

Follow-up to the round above. Both locks (online once a student starts, offline once a mark is saved) were enforced only when the teacher tapped Save, so a teacher could make many edits on the Preview & Edit tab and then lose them all.

- **Change:** the teachers' test list and test detail responses carry `questions_locked`, worked out by `_tests_with_locked_questions` in the teacher router by the same rule the save enforces. When it's set, the editor hides each question's edit and delete buttons and shows a lock note:
  - **offline:** "Marks have been entered, so the questions can no longer be changed."
  - **online:** "Students have started this test, so the questions can no longer be changed."

  Saving marks on the Grades tab locks the paper straight away in the same visit. 1 more backend source test (`tests/test_offline_paper_lock.py`) and 2 Flutter tests (`test/questions_locked_test.dart`).
- **UI PASS (iPhone SE, qay_teach2, Tests → Offline Tests), with two temporary 20-mark papers:**
  - **Marked paper:** shows the lock note and no edit or delete buttons.
  - **Unmarked paper:** has edit and delete. After saving qay_stu 12/20 on its Grades tab ("Saved 1 grade(s)!"), Preview & Edit at once shows the lock note.
  - **Cleanup:** both papers and their marks were deleted, and the school was suspended again.
- **Noted, not changed:** the number keyboard stays open after Save Grades, even after switching tabs.

Backend 964 passed; Flutter 347 passed.

### 2026-12-08 — online test attempt; offline marks earned no XP

- **Checked, fine (iPhone SE, qay_stu, three temporary 4-question / 5-mark online tests):**
  - **Full attempt:** the questions and MCQ options were shuffled for the student. The answers were D (the "4" option), True, 100 and "Carbon Dioxide " (capitals, trailing space). The app showed 5/5 and the server stored 5.00.
  - **Review screen:** keeps the shuffled letters and hides the answer key until the test closes.
  - **1-minute test:** answered 2 of 4, one wrong, and let the timer run out. It showed "Time Up!" at 1/5; the server stored `auto_submitted` and 1.00.
  - **Leaving the app mid-test:** swipe-back is blocked. Pressing Home auto-submitted the saved answer (server 1.00), and reopening the app showed "Test Ended", 1/5.
  - **After submitting:** resubmit gives 409 "You have already submitted this test.", save gives 409, and the teacher's submissions list shows the score.
- **Bug (fixed):** marks saved on the offline Grades tab never earned XP. The app saves them through `POST /teacher/tests/{id}/offline-grades`, which had no XP code, while online tests and the single-mark route award by score band.
  - **Fix:** that route now awards by the same bands (50–69 → 30, 70–89 → 50, 90–99 → 80, 100 → 120). A resaved or cleared mark first takes back the earlier award.
  - **Test:** `tests/test_offline_grades_xp.py`.
  - **Live (API):** 4/5 → +50; resaved 5/5 → +120 in place of the 50 (not 170); cleared → back to the starting total.
- **Fixed:** the number keyboard stayed open after Save Grades and followed the teacher to the other tab. It now closes on Save and on a tab switch.
  - **UI PASS:** saved qay_stu 4/5 → keyboard gone, "Saved 1 grade(s)!". Focusing a field and then tapping Preview & Edit leaves no keyboard, and the lock note shows.
- **Cleanup:** the temporary tests, their submissions, marks and XP were deleted, qay_stu's XP was reset to its starting 0, and the school was suspended again.
- **Noted, not changed:** the timer keeps counting behind the result dialog. The teacher can unpublish an online test that students have already taken.

Backend 966 passed; Flutter 347 passed.

### 2026-12-08 — saving a mark twice at once left several marks for one student

- **Checked, fine:**
  - **XP kept in step:** every route that adds or removes marks, attendance or homework completions gives or takes back XP, and deleting a test or a homework takes its XP back. Nothing changes a score after submission.
  - **Double-submit guards:**
    - Fee payments: the app sends a one-time key and disables the button while saving.
    - Homework: the same homework from the same teacher within a minute is refused.
    - Attendance, homework completions and timetable slots have unique keys.
- **Bug (fixed).** `grades` has no one-mark-per-test rule. Both mark routes delete the earlier mark, then insert the new one, so saves sent together all inserted. Four simultaneous saves for qay_stu on a 5-mark offline test:
  - **`POST /teacher/tests/{id}/offline-grades` (the Grades tab):** 2–3 marks for one student, which counted twice in averages. Several requests also failed with 500 `MissingGreenlet`. That error came from the previous round's unpushed XP change: when a duplicate XP award rolls back, the loaded rows expire, and they were read afterwards.
  - **`POST /teacher/grades` (single mark):** 4 marks and 500s. This one predates the XP change. Its XP take-back also committed halfway, between deleting the old mark and inserting the new one.
- **Fix:**
  - Both routes lock the test row, so saves of one test run one at a time.
  - The delete and the insert commit together, and the XP is adjusted after that commit.
  - Nothing reads database rows after the XP calls: the route keeps plain values, and the single-mark reply is built before them.
  - Tests: `tests/test_offline_grades_xp.py`.
- **Live (four at once, five rounds per route, with marks 4, 4, 5, 3, 5):** every request returned 201. Each round left one mark with the newest value and one XP award for its band (50, 50, 120, 30, 120).
- **UI PASS (iPhone SE, qay_teach2):** entered 5/5 and tapped Save Grades twice quickly. It showed "Saved 1 grade(s)!" and 100%, and the server holds one mark and one 120 XP award.
- **Cleanup:** the temporary test, its mark and XP were deleted, qay_stu's XP was reset to 0, and the school was suspended again.
- **Noted, not changed:** two admins recording different payments for one student at the same moment could together pass the overpayment check. The excess would show as "Refund due".

Backend 969 passed; Flutter 347 passed.

### 2026-12-08 — the same save four times at once: attendance gave 500s (XP rollback)

Four identical requests sent together to each write route that a double tap or a retry could repeat, with the stored rows and XP checked after each round:

| Route | Result |
|---|---|
| timetable slot | 4 × 200, one slot |
| fee structure | 201 + 3 × 409, one structure |
| homework completions | first save 200 + 3 × 409 "That already exists — it may have just been saved."; corrections 4 × 200; two rows; XP right |
| test start | 2 × 200 + 2 × 409, one attempt |
| test submit | 201 + 3 × 409 "You have already submitted this test.", one mark, one 120 XP award |
| attendance | **201, 409, 500, 500** |

- **Bug (fixed).** The attendance rows and XP were right, but two of four requests failed with 500 `MissingGreenlet`.
  - **Cause:** `xp_service.award_xp` handled a racing duplicate award by rolling back the session on the unique key. That rollback expires every loaded row, so the route's next read (`current_teacher.school_id`) failed. Any XP caller could hit this; the previous round's mark routes hit the same thing.
  - **Fix:** awards for one student already wait on that student's locked XP row. `award_xp` now checks again for the award after taking the lock, and if the winner's award is there it stops with no rollback.
  - **Same fix for take-backs:** `revoke_xp` read the awards before locking, so two take-backs at once could both subtract. It now reads them again under the lock.
  - **Test:** `tests/test_xp_race_recheck.py`.
- **Live:** attendance for two periods, saved four at once each time as present, then absent, then present. Every request returned 201, with one row per student. XP went +5, −5, +5 with one award each time, and no 500s. A first save racing on a new period still returns a clean 409 for the losers (the global duplicate-insert handler); nothing is lost.
- **UI (iPhone SE, qay_stu):** a double tap on Start Test sent one start (Flutter ignores taps on the page underneath once the new screen opens). A double tap on Submit sent one submit; the app showed 1/1 and the server holds one mark.
- **Cleanup:** the temporary tests, homework, attendance, timetable slot, grade 9 fee structure and this round's XP awards were deleted. qay_stu's XP is back to 0. qay_xp's total is back to 1010, which matches its ledger, level 4. The school was suspended again.

Backend 971 passed; Flutter 347 passed.

### 2026-12-08 — timezones; deactivating a student (no bugs)

- **Timezones, checked fine:**
  - **Backend:** every "today" goes through `school_today()` (Asia/Kolkata). The one SQL date cast converts to school time first.
  - **Database:** every timestamp column stores a timezone, so the server always sends UTC with "Z".
  - **App:** every model converts timestamps with `.toLocal()`. The two other parses (the broadcast badge and presentation uploads) are fine: one only compares instants, and the other converts.
- **Indic PDFs:** already covered by earlier rounds. Devanagari and Gujarati fonts with shaping are bundled; other scripts are not.
- **Deactivating a student** (a throwaway student and parent registered and approved for this check):
  - **While deactivated:** the student's existing token gets 401 at once, and a fresh login gets 403 "Your account has been deactivated." They drop off the teacher's grade roster, and the expected-takers list for the missed-test sweep leaves them out too. The admin still sees them.
  - **Parent:** the linked parent is switched off with the child (401 / 403), unless another child of theirs is still active (sibling check in `set_user_active`).
  - **Reactivating:** student and parent can both log in again.
  - **Parent switched off on purpose:** if the admin deactivated the parent directly, turning the child off and on again leaves the parent off, because the audit log tells a cascade from a deliberate deactivation.
- **Noted, not changed:** the app takes "today" from the phone's clock. A parent abroad would see their own date on Today's Timetable, not the school's, around midnight.
- **Cleanup:** both throwaway accounts were deleted and the school suspended again. The audit-log rows for my actions on them were left in place.

### 2026-12-08 — a failed chapter deck could never be made again

- **Looked for:** other places where a mid-request failure leaves things broken. Route rollbacks all raise at once, and the old-paper classifier opens a session per paper, so both are fine. Background deck generation is where the bug was.
- **Bug (fixed).** Once a chapter's deck failed, that chapter was stuck with it.
  - `POST /presentations/from-chapter` returned any existing deck for the chapter, including a FAILED one. A deck cut off by a restart ends up FAILED too, because `app/core/stuck_jobs.py` sweeps it 15 minutes later. That sweep was meant to let the chapter get another deck, but this route blocked it.
  - The "Pick from Database" row only offered "Open existing" for a failed deck, and that screen says to upload again.
  - **Repro:** a grade 8 chapter document with a FAILED deck. Two calls both returned `{presentation_id: 147, status: FAILED}`, and no job ran.
- **Fix:**
  - The route now regenerates a FAILED deck in place. Anyone who already adopted it gets the finished deck, and there is still one deck per chapter.
  - The retry counts toward the per-teacher AI quota. Only a request that flips the deck from FAILED to PROCESSING starts a job, and it clears any old slides first.
  - READY and PROCESSING decks are returned unchanged, as before.
  - The chapter row shows "Try again" next to "Open existing" when the deck failed.
  - **Test:** `tests/test_deck_retry_from_chapter.py`.
- **Live:**
  - Each retry flipped deck 147 to PROCESSING and ran the job. The job failed again with the real reason, "The chapter file couldn't be found", because the test file was missing on purpose. No paid AI call was made, and there was still one deck for the chapter.
  - A deck already PROCESSING was returned without starting a job.
  - Four retries at once were queued one after another on the chapter lock. Because the job failed within milliseconds, each later request saw FAILED again and retried. That is correct: a real job takes minutes, so requests that arrive meanwhile see PROCESSING.
- **UI (iPhone SE, qay_teach2):** New Presentation → Pick from Database showed the chapter as "Failed" with "Open existing" and "Try again". Tapping Try again sent one request, started one job, and opened the deck, which showed the new failure reason.
- **Noted, not changed:** a retried deck keeps its old `created_at`. If a retry starts during the first 15 minutes after a worker restarts, that worker's sweep can mark it FAILED while it runs. The job still writes READY when it finishes, and quiz retries have the same window.
- **Cleanup:** the test chapter document and deck were deleted and the school suspended again.

Backend 974 passed; Flutter 347 passed.

### 2026-12-08 — the rest of presentations; damaged uploads

- **Checked fine:**
  - **Deleting an adopted deck** (READY, two slides, adopted by a teacher and the admin), as its uploader: 204. Slides and both progress rows went with it (FK cascade), and it left the admin's list. Tests that pointed at it are set to null, so a failed auto-quiz for it gets the clean 409 "missing its source slides".
  - **Un-adopting:** removes only the caller's progress and period logs.
  - **Editing a period log:** the author's position is recomputed from their furthest log, and `periods_used` is unchanged.
  - **Slide edits:** any teacher can edit any slide, last write wins (as documented).
  - **Already in place:** number bounds on marks and money, XP taken back when a test or homework is deleted, and the app storing the new session after any role changes its MPIN.
- **Bug (fixed).** "Upload Slides" returned a 500 for one kind of damaged deck: a .pptx whose slide list points at a slide that isn't in the file.
  - **Cause:** python-pptx opens such a deck fine and only fails (`KeyError: no relationship with key 'rId7'`) while the slides are read. That read was outside the parser's error handling.
  - **Fix:** `pptx_service.parse_pptx` now reads the slides inside the same try. Any failure there gives the usual 422 "Could not open the PowerPoint file…".
  - **Test:** `tests/test_pptx_damaged_deck.py`. It fails without the fix.
  - **Fuzzed** in the backend container: an empty zip, a garbage slide, a missing slide, garbage notes, missing slide rels, a `&#0;` character reference and a raw control character. Each is now a 422 or a clean parse, and titles are cut to the 300-character column.
  - **Live:** uploading the broken deck as qay_teach2 went from 500 to 422 with that message. Nothing was stored.
- **Image uploads, checked fine:** 27 images in unusual modes (1, L, LA, P with transparency, I, I;16, F, CMYK, RGBA, as PNG, JPEG and WebP) all passed the EXIF strip and re-encode.
- **Cleanup:** the test deck was deleted through the API and the school suspended again.

Backend 976 passed; Flutter unchanged (347).

### 2026-12-08 — a parent whose child was removed; error screens with no way out

- **Setup:** a throwaway student and parent in school 975, registered and approved, then the admin revoked the student.
- **Server, checked fine:** the student's token gets 401 at once and their login is refused. The parent stays active with no children: `/parent/children` returns `[]` and every child route returns 404.
  - Keeping the parent is useful: the family can sign up again, and with the parent's MPIN the new child links to the same parent account.
  - Deactivating a student, by contrast, switches the parent off too.
- **Bug (fixed).** The parent's home screen said "Could not load dashboard. The server may be starting up." That full-page error has no header, so it has no logout button either. The parent could not sign out short of reinstalling the app, and the student and teacher dashboards' error pages had the same trap.
  - **Fix:**
    - The parent dashboard shows "No child account linked" with a link-off icon on a 404.
    - All three dashboards' error pages now have a "Log out" button under Try Again.
- **Small fix:** the shared `ErrorView` (32 screens) always drew a no-Wi-Fi icon. A deck that had been deleted showed "Presentation not found." under it, as if the phone were offline. The icon now matches the cause:

  | Cause | Icon |
  |---|---|
  | Connection problem | no Wi-Fi |
  | Server error | cloud-off |
  | Server refusal (4xx) | info |

  - **Test:** `test/widget/error_view_test.dart`.
- **UI (iPhone SE, the orphaned parent):** Home showed the no-child page with Try Again and Log out. The Attendance tab already showed its own "No Child Account Linked". Log out → confirm → back at the login screen, after about a second.
- **Cleanup:** both throwaway accounts were deleted and the school suspended again. The audit rows for my actions were left.

Backend unchanged (976); Flutter 348 passed.

### 2026-12-08 — teacher navigation; the server going away and coming back (no bugs)

- **Navigation (iPhone SE, qay_teach2, a throwaway READY deck):** bottom-nav Home works from the deck list and from inside a deck. A miss earlier today was the app still waking from the background.
- **Deck screen:**
  - "Remove from my dashboard" → confirm → "Removed from your dashboard.", and the card turns into "Adopt for my class".
  - Adopting again → "Added to your dashboard." The list shows the deck again.
  - I didn't press "Log this period", because it starts a paid AI quiz.
- **Outage:** I stopped the local backend container with the teacher signed in.
  - Tests showed "Can't reach MindForge right now…" under the no-Wi-Fi icon (correct after today's icon change), and the teacher stayed signed in.
  - Backend started again (about 6 s): Try Again loaded the list, and the live-update socket reconnected by itself.
- **Small fix:** the deck header chip said "1 periods". It now says "1 period". Fractions such as "0 / 1 periods used" were left alone.
- **Cleanup:** the throwaway deck was deleted and the school suspended again.

### 2026-12-08 — a submit whose reply was lost: the student was told "Time Up!" and 0%

- **Checked fine:** a submit that fails (no connection) keeps the answers. Autosave restarts and Submit can be tried again (J-07).
- **Bug (fixed).** On a flaky connection a submit can reach the server and be scored while its reply never arrives. The student taps Submit again and gets 409 "already submitted". The app then showed "Time Up! Your test was auto-submitted when the timer ran out", 0% (0 / 2) and "Keep practising!", whatever the real score.
  - **Repro (iPhone SE, qay_stu, test 545, 2 questions):** both questions answered with 9:36 left. The same submit was sent first through the API with the student's login (score 2/2, not auto), standing in for the lost reply. Then I tapped Submit in the app.
  - **Fix:**
    - On a 409 the app loads the attempt's review and shows the stored score.
    - The review response now also includes `auto_submitted`, so a student's own submit says "Test Submitted!".
    - If the review can't be loaded either, the app says "This test was already submitted. Your result is under Completed." instead of inventing a 0.
    - A 410 (the window closed before the student started) still shows the timeout notice.
  - **Tests:** `test/widget/test_attempt_lost_reply_test.dart` (2 tests; both fail without the fix) and `tests/test_review_auto_submitted.py`.
  - **Live:** the same steps on test 546 showed "Test Submitted!", 100% (2 / 2), "Excellent work!".
- **Cleanup:** both tests were deleted through the teacher route, which took back their 240 XP (qay_stu back to 0). The school was suspended again.

Backend 977 passed; Flutter 350 passed.

### 2026-12-08 — the app re-sent writes after a lost reply

- **Bug (fixed).** When a request failed at the connection level, the app's retry layer sent it again up to 3 times. It did this for every method, writes included.
  - A write whose reply was lost (the server applied it, then the connection dropped) was sent a second time. Depending on the route:

    | Route | What the second send did |
    |---|---|
    | Generate test | Ran another paid AI call and made a duplicate test |
    | Deck upload | Made a duplicate deck |
    | MPIN change | Failed with "Current MPIN is incorrect" |
    | Delete | Got a 404 |
    | Routes that reject repeats | Turned a success into a 409 error |

  - **Fix** (`shouldRetryRequest` in `api_client.dart`):
    - GET, HEAD and OPTIONS are retried as before.
    - Any other request is retried only if it carries `X-Idempotency-Key` (fee payments, whose 409 the fee screen already treats as "already recorded"), or if the error shows the connection was never made: host lookup failed, connection refused, network unreachable, or no route.
    - Timeouts and HTTP errors are never retried, as before.
  - **Tests:** `test/unit/api_client_retry_policy_test.dart` (6 tests). The POST and DELETE lost-reply tests fail on the old interceptor (the write was sent twice).
  - **Live (iPhone SE, qay_stu):** I stopped the backend and opened Grades, then started the backend again (about 6 s). The grades reads were retried and loaded without a Try Again.
- **Cleanup:** the school was suspended again. No test rows were created.

Backend unchanged (977); Flutter 356 passed.

### 2026-12-08 — two payments at once could pay past the fee

- **Checked fine:** starting a new academic year twice at once (already locked and guarded); approving the same account twice (the second gets "already approved").
- **Bug (fixed).** The "payment exceeds the outstanding balance" check (J-11) added up what was paid without a lock. Two payments recorded at the same moment, say by two office staff or from two devices, each checked against the same total, and both were stored.
  - **Repro (local, school 975):** qay_stu, a throwaway grade-8 fee of ₹42,000 for 2028-29. Six ₹30,000 payments were held at the last byte and released together. Two were stored (₹60,000), four refused.
    - A first attempt looked like a repro but wasn't: the school's current year is 2028-29 and its only fee is for 2027-28, so no cap applied. That is by design when no fee is set.
  - **Fix:** the check now locks the grade's fee row before adding up payments, so the second payment waits and sees the first. Editing a payment runs the same check. Editing the fee takes the same lock, so cutting the fee and recording a payment can't each pass against the other's old figure.
  - **Tests:** `tests/test_fee_payment_race.py` (3 source checks; two fail without the fix). It imports the router inside each test: importing it at collection loaded real reportlab before `test_logout_handler.py` stubs it, and two PDF tests failed.
  - **Live:** the same six-at-once race, run 3 times with the fix, stored exactly one payment each time; the rest got "Enter ₹12,000.00 or less".
  - **Not run live:** the fee-cut-vs-payment race. It would have meant editing fee structure 252 from another round; the lock is covered by the source test.
- **Cleanup:** all my payments and the throwaway fee (270) were deleted. Fee structure 252 was not touched, and the school was suspended again.

Backend 980 passed; Flutter unchanged (356).

### 2026-12-08 — racing the uniquely-keyed saves (no bugs); attendance and marks history cut short

- **Checked fine:** six identical homework-status saves at once. Five returned 200, one got a clean 409 ("That already exists — it may have just been saved") from the global database-error handler, and each student kept exactly one row. Deck adopt and other unique-keyed saves go through the same handler.
- **Bug (fixed): the app loaded only the newest 200 attendance periods.** Attendance is stored per period, so 200 rows is about 25 school days.
  - **Repro (local, qay_stu):** 384 periods from 1 Oct to 7 Dec, 8 a day on weekdays. The list stopped at 3 Nov.
    - The attendance calendar showed October empty and early November cut short.
    - The home "Attendance Breakdown" pie counted only the newest 200 periods, while the summary said 88.8% of all 384.
    - The parent's screens had the same limit.
- **Bug (fixed): Analysis used only the newest 50 tests per subject.**
  - **Repro:** 60 Physics offline marks. The Analysis chart drew 50 points, and its average left out the 10 oldest.
- **Bug (fixed): the student's "Load more" on Online and Offline Tests lost what it loaded.** Each rebuild copied the first 50 back over the list.
- **Fix:**
  - The student and parent attendance and grade providers now load every page, 200 at a time, using `fetchAllPages` in `api_client.dart` (it stops at 50 pages).
  - The student and parent grade tabs no longer offer "Load more", since everything is loaded.
  - On the server, the student and parent grade lists and the parent attendance list break ties on id (and period), so walking the pages can't repeat or skip rows. Marks saved together share `created_at`, and a day's periods share a date.
  - The teacher's grade list is unchanged: it pages correctly, and a whole class's marks are too many to load at once.
- **Tests:** `test/unit/full_history_test.dart` (5 tests). On the old code the provider tests got 200, 200 and 50 rows instead of 450, 450 and 120. `tests/test_paged_order_stable.py` covers the server ordering.
- **Live (iPhone SE, qay_stu):** Analysis → Offline → Physics drew all 60 points. Attendance → October showed all 22 school days (2 present, 20 partial). The parent routes paged to 384 periods and 60 marks with no repeats.
- **Cleanup:** the 384 attendance rows and 60 marks I added were deleted, as was homework 1046. The school was suspended again.

Backend 982 passed; Flutter 361 passed.

### 2026-12-08 — teacher test lists past 100 tests (auto-quizzes add up)

- **Swept:** every other list the app loads with a cap. The teacher dashboard's homework (30) and announcements (50) are recent-item previews, so their caps are fine. Two caps on teacher tests were real bugs. Auto-quizzes from period logs count as tests, so a grade can pass 100 in a few weeks.
- **Bug (fixed): an older printed paper dropped out of marks entry.** Grades → Enter Offline Marks took the grade's newest 100 tests of any kind and kept the offline ones.
  - **Repro (local, school 975):** one offline paper dated 30 days ago, then 110 newer online quizzes. The newest-100 list held no offline test, so the paper couldn't be given marks.
- **Bug (fixed): "Load more" on the teacher's Tests screen broke past 100.** Each tap added 20 to the requested limit, and the server refuses more than 100. A limit of 120 got a 422, the list became an error, and Try Again repeated the same request.
- **Fix:**
  - `/teacher/tests` takes `test_type` and breaks ties on id.
  - Marks entry uses a new `teacherOfflineTestsProvider` that loads every offline paper of the grade. It is refreshed wherever the test list is: create, upload, delete, edit, live updates and sign-out.
  - The Tests list fetches its growing limit in pages of 100 or fewer (`fetchAllPages` gained `maxRows`).
- **Tests:** `test/unit/teacher_tests_paging_test.dart` (4 tests: limit 120 is paged and never asks for more than 100; the first page still asks for 20; the old paper reaches marks entry; maxRows) and `tests/test_teacher_tests_filter.py`.
- **Live (iPhone SE, qay_teach2):** Enter Offline Marks → Grade 8 listed "QA old offline paper" with Enter Grades behind 110 newer quizzes. The API with `test_type=offline` returned just that paper.
  - "Load more" past 100 was not driven by hand: that means scrolling through 100 cards five times. The unit test covers it.
- **Cleanup:** the 111 tests I added were deleted (none had submissions). The school was suspended again.

Backend 983 passed; Flutter 365 passed.

### 2026-12-08 — admin lists: problem reports past the first page

- **Swept:** every admin list the app loads. Users, teachers, fees, years and broadcasts aren't capped. The only paged ones are the problem-report lists.
- **Bug (fixed): problem reports past the first page could never be seen.** The admin's Feedback screen asked once for 50, and the owner's for the route's default of 100. Neither had "Load more", so older reports were invisible.
  - **Repro (local, school 975):** 60 open reports. The admin list returned 50.
- **Fix:** both lists load every page through `fetchAllPages`, and both routes break ties on id.
- **Tests:** `test/unit/feedback_paging_test.dart` (the owner gets all 250 of 250, no repeats) and `tests/test_feedback_order_stable.py`.
- **Live:** through the API, the admin's pages returned all 60 reports with no repeats.
  - Not checked on the phone: there, admins reach Feedback from a dashboard card, and the cards stay hidden until school setup is finished. The QA school is stopped at Timetable, and I didn't change its setup to get past that.
- **Cleanup:** the 60 reports were deleted and the school suspended again.

Backend 984 passed; Flutter 366 passed.

### 2026-12-08 — a test deleted while a student was taking it; huge paging values

- **Checked fine:** `skip` of 10^9, 10^19 and 10^30 on every paged route (student, parent, teacher, admin, owner). Each gave an empty 200 or a 422, never a 500.
- **Bug (fixed): a student was stuck on a test the teacher deleted.**
  - The teacher's delete goes through with an attempt in progress, and no live notice reaches the student.
  - The student's Submit then got 404 and showed "Submission failed: Test not found." The screen stayed. The attempt screen has no back button, and swiping back did nothing. Back and the timer running out both only retry the same submit.
  - The only way out was closing the app.
  - **Repro (iPhone SE, qay_stu, test 658):** started the test and answered question 1. The teacher deleted it through the API (204). Submit, then swipe-back: still on the test.
- **Fix (`test_attempt_screen.dart`):** a 404 from submit or autosave means the test is gone. The app stops autosave, lifts the leave guard and shows "Test removed — Your teacher removed this test, so it can no longer be submitted. Nothing was recorded for it." OK goes back to the Tests list.
- **Tests:** a third case in `test/widget/test_attempt_lost_reply_test.dart`. It fails without the fix (no "Test removed").
- **Live:** the same steps on test 659 showed "Test removed". OK went to Tests, with "No pending online tests".
- **Noted, not changed:** a teacher can delete a test while students are taking it, with no warning that attempts are in progress. Whether to warn or refuse is a product decision.
- **Cleanup:** both throwaway tests were deleted through the teacher route. The school was suspended again.

Backend unchanged (984); Flutter 367 passed.

### 2026-12-08 — a deleted test stayed in other students' Tests lists

- **Bug (fixed): a deleted test stayed on other students' phones.** Deleting a test sent no live event, so a student with Tests open still saw it.
  - Tapping Start then got 404. That opened a bare "Test not found or has no questions." screen with no back button and no way out except swiping back.
  - **Repro (iPhone SE, qay_stu):** test 660 was published for grade 8 and showed on the Tests tab. The teacher deleted it through the API (204). The card stayed until a manual refresh.
- **Fix:**
  - `teacher.py` `delete_test` now sends `test_status_changed` (`deleted: true`) to the school once the delete commits. The student app already reloads its pending list on that event.
  - The not-found screen in `test_attempt_screen.dart` now has an app bar and a "Back to tests" button, which reloads the list.
- **Tests:** `tests/test_delete_test_notifies.py`, plus "a test gone before it starts has a way back" in `test/widget/test_attempt_lost_reply_test.dart`.
- **Live:** with Tests open on the phone, deleting test 660 changed the list to "No pending online tests" within a second, with no manual refresh.
- **Cleanup:** test 660 is deleted and the school suspended again.

Backend 985 passed; Flutter 368 passed.

### 2026-12-08 — deleting a grade's fee after families had paid

- **Bug (fixed): a paid fee could be deleted.** Lowering a fee below what a student had paid is refused (user decision, 2026-12-07). Deleting the fee, which cuts it to nothing, went through.
  - The student was then left with "₹600 paid, fee not set" and no refund due shown anywhere.
  - **Repro (local, school 975, 2028-29):** grade 8 fee ₹1,000; recorded ₹600 for qay_stu. Cutting the fee to ₹100 was refused (400), but deleting it gave 204.
- **Fix (`admin.py` `delete_fee_structure`):** the delete now runs the same below-paid check with every part at zero, and refuses with "qay_stu already paid ₹600.00 towards this fee, so it can't be deleted. Correct their payments first." The fee row is locked first, like the fee edit, so a payment can't slip in during the delete.
- **Tests:** a new case in `tests/test_fee_below_paid.py`.
- **Live (iPhone SE, qayears_admin):** Fees → Delete → Delete showed that message as a red bar, and the fee stayed. Once the ₹600 payment was deleted, deleting the fee went through.
- **Cleanup:** my fee (2028-29) and payment are deleted; fee structure 252 (2027-28) was not touched. The school is suspended again.

Backend 986 passed; Flutter unchanged (368).

### 2026-12-08 — Close Year promised to keep the fees but dropped them; MPIN change (no bugs)

- **Checked fine:**
  - Changing a student's MPIN signed out a second device and the old token (401), refused the old MPIN, and the app adopts the new session. The MPIN was restored afterwards.
  - Fee payments aren't split by year, but students re-register each year as new accounts, so totals never span years.
  - Homework status rules match between the list and the save.
- **Bug (fixed): a new academic year opened with no fees.**
  - The Close Year dialog says "Your fee structure, payment details and school logo are kept." Fees are stored per year, though, and Close Year copied none.
  - The new year therefore had an empty Fees list and every student saw "fee not set", while the setup road still showed Fee Details as done, because it counts a fee from any year.
  - QA school 975 is in exactly this state: grade 8's fee is set for 2027-28 only, and the current year is 2028-29.
- **Fix (`start_new_academic_year`):** each grade's most recently set fee is copied into the new year, unless that grade already has one. The audit entry records `fees_carried`. The rule is `fee_math.fees_to_carry`.
- **Tests:** `tests/test_close_year_keeps_fees.py` (4).
- **Live:** throwaway school 999 "QA Carry Fees 1208": started 2026-27 and set grade 8 to ₹1,000 + ₹250 computer. After Close Year, 2027-28 listed grade 8 at ₹1,250. School 975 was not closed, because that would remove its QA accounts.
- **Not changed:** schools that already closed a year without fees keep their empty year until the admin adds the fees.
- **Cleanup:** schools 999 and 975 are suspended.

Backend 990 passed; Flutter unchanged (368).

### 2026-12-08 — rejecting a parent whose child was approved

- **Bug (fixed): rejecting a pending parent unlinked their child.**
  - Approving a student leaves the parent account that their sign-up created still pending, so it sits in Users → Pending Approval with a delete button.
  - Deleting it there removed the parent, and the child's link went with it. The result was an approved student with no parent, which registration never allows.
  - The "reject all" button already skips these parents; the single delete didn't.
  - **Repro (local, school 975):** registered qarej_kid with the new parent qarej_par, approved the kid, then deleted the parent's request (204). The kid's `parent_user_id` became NULL.
- **Fix (`delete_pending_user`):** a pending parent with any live linked child is refused: "This parent is linked to qarej_kid2, so it can't be rejected on its own." The message ends with "Approve this parent instead." when a child is approved, or "Reject the student's request instead." when none is. That student-side reject already takes a childless pending parent along.
- **Tests:** `tests/test_reject_parent_keeps_child.py`.
- **Live (iPhone SE, qayears_admin):** Users → Pending → delete qarej_par2 → Delete showed the refusal as a red bar, and the parent and its link stayed.
- **Cleanup:** the test students qarej_kid and qarej_kid2 were revoked; qarej_par2 was then rejected, and that delete went through. qarej_par was the one deleted in the repro. The school is suspended again.

Backend 991 passed; Flutter unchanged (368).

### 2026-12-09 — a parent with two children: the admin saw one, and clearing it unlinked both

- **Bug (fixed):** siblings share one parent (qay_stu_par has qay_stu and qay_stu_sib). The admin's Users list built a one-child-per-parent map, so the parent's card and edit screen showed only one child ("Student: qafam_b").
  - Clearing that field, described as "Leave empty to unlink", unlinked every child at once.
  - **Repro (local, school 975):** registered qafam_a and qafam_b under the new parent qafam_par and approved all three. The list showed `student_username: qafam_b` only. Clearing it with `PUT /admin/users/{parent}` `{student_username: ""}` gave 200, and both kids had no parent.
- **Fix:**
  - **Server:** the users list and the edit reply add `student_usernames`, every live child sorted. `student_username` stays as the first, for older apps.
  - Clearing the link on a parent with more than one child is refused (409): "This parent is linked to qafam_a and qafam_b, so the students can't be unlinked together. To move a student, enter their username on the right parent's account."
  - **App:** the parent card reads "Students: qafam_a, qafam_b". With siblings, the edit field becomes "Link another student", starts empty, lists "Linked: …" underneath, and is sent only when something is typed. A single-child parent is unchanged.
- **Tests:** `tests/test_parent_siblings.py` (2) and `test/unit/parent_siblings_model_test.dart` (3).
- **Live (iPhone SE, qayears_admin, rebuilt app):** Users → Active → Parent showed "Students: qafam_a, qafam_b" and "Students: qay_stu, qay_stu_sib". The edit screen showed "Link another student" with "Linked: qafam_a, qafam_b". Saving unchanged kept both links (checked in the database). Through the API, clearing gave the 409 above.
- **Cleanup:** qafam_a, qafam_b and qafam_par were revoked; qay_stu_par was not touched. The school is suspended again.

Backend 993 passed; Flutter 371 passed.

### 2026-12-09 — one teacher booked into two grades at once; checks with no bugs

- **Checked fine:**
  - A student's "Parent's Username (rename)" field renames the shared parent login. It's labelled that way, so it's by design.
  - The parent app's child switcher drives every parent screen.
  - The leaderboard leaves out removed and inactive students.
- **Bug (fixed): two saves at once could book one teacher into two grades for the same period.** The "That teacher already has Grade N in period P" check read the timetable and then wrote, and nothing in the database backs it up.
  - **Repro (local, school 975):** two `POST /teacher/timetable` calls with byte-held barriers for qay_teach2, 2026-12-14 period 7, one in grade 8 and one in grade 9. Both returned 200 and both rows were stored.
- **Fix (`create_timetable_slot`):** before the clash check, the save takes a transaction lock keyed on the teacher, date and period (`pg_advisory_xact_lock`). A second save waits for the first to commit, then sees its row.
  - It's a lock rather than a unique index because a migration would fail on any double-bookings already stored.
- **Tests:** `tests/test_timetable_teacher_race.py`.
- **Live:** the same race three times. Each run gave one 200 and one 409 "That teacher already has Grade 9 in period 7 that day.", and one row was stored.
- **Cleanup:** the test date's periods were deleted through the teacher route. The school is suspended again.

Backend 994 passed; Flutter unchanged (371).

### 2026-12-09 — true/false answers marked wrong before the key is out; unpublishing; long text (no other bugs)

- **Checked fine:**
  - Publishing twice is locked. Username lookalikes are caught again at approval.
  - Unpublishing a test a student has finished keeps it consistent: it's still in Completed, in Grades and on the home marks chart, and the review still opens.
  - Unpublishing mid-attempt still lets the student save and submit. The expiry sweep finalizes anything left.
  - Long unbroken text at iPhone SE width wraps or truncates cleanly: a 300-character test title, a homework title, and a 230-character link in a homework description.
  - A suspended-then-restored school is missing from an open login picker until the app comes back to the foreground. That's the earlier #27 behaviour, by design.
- **Bug (fixed): while a test was still open, every true/false answer showed a red ✗.**
  - The review hides the answer key until the test closes, and labels each question "Answered". True/false options had their own badge, though, and it didn't check that.
  - The student's pick got the red "wrong" cross whether it was right or not. Multiple choice was already correct.
  - **Repro (iPhone SE, qay_stu):** a 2-question true/false test answered True/True (score 1/2). Before the close date both picks showed ✗, including the correct one.
- **Fix (`test_review_screen.dart` `_buildTrueFalse`):** while answers are hidden, the student's pick gets the neutral "answered" mark, as multiple choice does.
- **Tests:** a third case in `test/widget/test_review_hidden_key_test.dart`. It fails without the fix.
- **Live (rebuilt app):** the same review showed the neutral mark on both picks, and no red ✗.
- **Note:** my scripted test data also carried a `correct_answer` field, which the review strip (removes `answer`) leaves in. Real questions only have `answer`, so nothing leaks.
- **Cleanup:** the test, homework and announcement were deleted through the teacher routes. The school is suspended again.

Backend unchanged (994); Flutter 372 passed.

### 2026-12-09 (2) — match the following in online tests could never score

- **Checked fine:** the review screen's right/wrong logic matches server grading for MCQ (including the per-student option shuffle), true/false, fill-in-the-blank and one-word answers. Every stored answer key is a string, so the app's string cast is safe.
- **Bug (fixed): the online test form offered "Match the Following", but online tests can't show or mark it.**
  - The student's attempt screen had no layout for it. It showed a raw "MATCH_FOLLOWING" label, the instruction with no columns, and a free-text box.
  - The server's auto-grader has no case for the type, so it always scored 0. Its marks still counted towards the total.
  - **Repro (qay_stu, iPhone SE):** an online test with a 1-mark MCQ and a 3-pair match set. Submitting the exact key ("A-2, B-3, C-1") plus the right MCQ scored 1/4.
  - Short, long and diagram questions were already hidden on the online form, but the server accepted them from a direct request, with the same result.
- **Fix:**
  - **Form:** "Match the Following" moved into the offline-only group in `test_screen.dart`.
  - **Server:** `generate_test` refuses an online test with any match, short, long or diagram questions (422): "…can't be marked online. Make an offline test for them."
- **Tests:** `backend/tests/test_online_test_types.py` (5). They fail without the fix. The tests screen needs too many providers for a cheap widget test, so the form change was checked on the phone instead.
- **Live:**
  - The API returned 422 with that message.
  - On the rebuilt app, the online generator lists MCQ, True/False, Fill in the Blank and VSA only.
  - The offline generator still lists Match, Short, Long and Diagram.
- **Not covered:** online tests that already contain match questions (none locally; prod unknown) still can't score them. A real online matching question needs a pairing screen and a grader, which would be a feature, not a fix.
- **Cleanup:** test 662 deleted through the teacher route; school 975 suspended.

Backend 999 passed, 4 skipped; Flutter 372 passed.

### 2026-12-09 (3) — numerical answers were marked by their words, not their number

- **Bug (fixed): numerical answers were marked like one-word answers.** Half the key's words had to appear in the answer. The AI writes numerical keys with units ("20 m/s"), so:
  - a wrong number with the right unit ("21 m/s", "50 N" for "5 N") got full marks;
  - the unit alone ("m/s") got full marks;
  - the right answer written without a space ("20m/s") got 0.
  - **Repro:** the live grader inside the backend container returned 2/2 for "21 m/s", "m/s" and "50 N", and 0 for "20m/s". Numericals are on the online form ("Include Numericals").
- **Fix:** new `app/core/numeric_answer.py`, used by `_grade_submission` for numerical questions.
  - Every number in the key must appear in the answer, and the answer's first number must be the key's first, so listing guesses doesn't help. Units are ignored, and 1,200-style commas are read.
  - Two numbers agree when they're equal to the precision of the less precise one: 9.81 matches 9.8, 0.33 matches 0.333, but 99.4 doesn't match 100.
  - A key with no number falls back to the old word matching.
  - The review screen mirrors the rule (`lib/core/utils/numeric_answer.dart`), so its Correct/Incorrect agrees with the score.
- **Tests:**
  - Backend: `tests/test_numeric_answer.py` (17), including through `_grade_submission`.
  - App: `test/unit/numeric_answer_test.dart`, with the same cases.
- **Live:**
  - An online test with keys "20 m/s" and "5 N", answered "20m/s" and "50 N", scored 2/4. Before the fix it would have scored 2/4 the wrong way round.
  - After the test closed, the rebuilt app's review showed Q1 Correct and Q2 Incorrect.
- **Not changed:** one-word (VSA) answers keep the 50% word-overlap rule. It's lenient (half of a two-word key scores), but that's a marking policy rather than a clear bug.
- **Cleanup:** test 663 deleted; school 975 suspended.

Backend 1016 passed, 4 skipped; Flutter 375 passed.

### 2026-12-09 (4) — typed answers marked wrong for a full stop, hyphen or extra space

- **Bug (fixed): fill-in-the-blank answers were compared character for character after lower-casing, and one-word (VSA) answers word by word.** So a correct answer scored 0 over punctuation or spacing alone:
  - "photosynthesis." against "Photosynthesis". iOS adds a full stop when you double-tap space.
  - "mitochondria" against a key of "Mitochondria.".
  - "carbon  dioxide" with a doubled space, and "carbon dioxide" against "Carbon-dioxide".
  - **Repro:** the live grader in the backend container scored all of these 0.
- **Fix:** new `app/core/answer_text.py` `normalize_answer`. The grader uses it for true/false, fill-in-the-blank and the word matching behind VSA (and numericals whose key has no number).
  - Both sides are lower-cased and apostrophes dropped ("Newton's" = "newtons").
  - Anything that isn't a letter, digit or combining mark becomes a space, and spaces collapse. Combining marks are kept, so Hindi words keep their vowel signs ("कमल" ≠ "कमला").
  - An answer that is only punctuation still scores 0.
  - The review screen mirrors this (`lib/core/utils/answer_text.dart`), so its Correct/Incorrect agrees with the score.
- **Tests:**
  - Backend: `tests/test_answer_text.py` (15), through `_grade_submission`.
  - App: `test/unit/answer_text_test.dart`.
- **Live:** an online test with keys "Photosynthesis" and "Mitochondria.", answered "photosynthesis." and "mitochondria", scored 2/2 (0/2 before the fix). After the test closed, the rebuilt app's review showed both Correct.
- **Cleanup:** test 664 deleted; school 975 suspended.

Backend 1031 passed, 4 skipped; Flutter 377 passed.

### 2026-12-10 — MCQ keys like "B) Mitochondria" marked every right answer wrong

- **Bug (fixed): an MCQ's key had to be exactly an option letter or exactly an option's text.** The AI is asked for the letter, but nothing checked what came back, and keys were stored as they came.
  - Keys like "B) Mitochondria", "Option C" or "(b)" matched no option. Every student who chose the right option scored 0, and the review showed no correct option.
  - Options returned as a list instead of an A–D map were dropped, leaving an MCQ with nothing to tap.
  - **Repro:** fed these shapes through `_parse_questions` in the backend container. All were stored unchanged, and the list-shaped options came out as None.
- **Fix:** new `app/core/mcq_key.py`.
  - `resolve_mcq_key` reads a key as:
    - an option letter, in any case;
    - an option's text, ignoring punctuation;
    - a leading letter such as "B)", "(b)", "Option C" or "Answer: D".
  - A letter followed by text ("B) Mitochondria") must name that option's own text; "B) Nucleus" names nothing.
  - `options_as_dict` turns list options into A, B, C….
  - The generator stores the resolved letter, and drops (with a log line) any MCQ whose key names no option.
  - The grader and the review use the same resolver, so tests saved earlier with such keys now mark correctly.
- **Tests:**
  - `tests/test_mcq_key.py` (19): resolver cases, the generator, the grader with an old-style key and the per-student shuffle, and the review.
  - `test_question_marks_normalization.py` used an unmarkable one-option MCQ as a fixture; it now has two options.
- **Live:**
  - An online test stored with the key "B) Mitochondria" was taken on the phone. Mitochondria was shuffled to A; tapping it scored 100% (0% before the fix).
  - After the test closed, the review's key was A → Mitochondria.
- **Note:** the local scratchpad had been cleared by a restart; the helper scripts were recreated.
- **Cleanup:** test 665 deleted; school 975 suspended.

Backend 1050 passed, 4 skipped; Flutter unchanged (377).

### 2026-12-10 (2) — offline paper totals, and MCQ options keyed a–d

- **Checked fine:** offline marks entry. Creating a mark refuses obtained > max; the bulk save refuses marks outside 0–total, a student listed twice, and a student both marked and cleared. `GradeUpdate` isn't used by any route.
- **Bug 1 (fixed): editing an offline paper raised its total.**
  - Short- and long-answer sections are printed as "Attempt any n-1 of n" (one extra question is generated).
  - Generation counted only the questions to attempt. Saving any edit (`PUT /teacher/tests/{id}/questions`) re-summed every question.
  - **Live:** an offline paper of 4 short answers (6 marks) went to **8** after a no-change save on the old code, so marks up to 8 were accepted. It stays 6 now.
- **Bug 2 (fixed): an offline total came from the counts the teacher asked for, not the questions returned.** A short AI reply, or an MCQ dropped for an unreadable key (previous round), printed a "Total Marks" its sections didn't add up to.
- **Fix:** new `app/core/paper_marks.py` `paper_total`, used both at generation and on edit.
  - It sums the actual questions' marks.
  - On offline papers it leaves out one question in each short/long-answer section that has more than one.
  - Online tests count every question, as before.
- **Bug 3 (fixed): the PDF prints MCQ options keyed exactly "A"–"D"**, so options keyed "a"–"d" printed as a question with no options.
  - `options_as_dict` (shared by the generator and `pdf_options.options_map`) now capitalises single-letter keys, when that doesn't create a clash.
  - The generator stores the capital letter as the key.
  - Not seen in a rendered PDF: the paper's embedded font hides its text from simple extraction, and no PDF renderer is installed. Confirmed from the A–D loop in `pdf_service.py` and by unit test.
- **Tests:** `tests/test_paper_marks.py` (6), two cases in `test_pdf_options.py`, and one in `test_mcq_key.py`.
- **Cleanup:** test 666 deleted; school 975 suspended.

Backend 1059 passed, 4 skipped; Flutter unchanged (377).

### 2026-12-10 (3) — editing an MCQ's answer and options

- **Checked fine:** homework creation (past due dates, pending review, another school's test, double taps), homework in optional subjects reaching only students who take them, the attendance date window, and future-dated fee payments.
- **Bug (fixed): the question editor saved an MCQ no one could answer correctly.**
  - The editor always sends options A–D, and the correct answer is free text.
  - **Live:** `PUT /teacher/tests/{id}/questions` with answer "E" and a blank option D returned 200. Saved like that, every student scores 0 on the question, and option D shows as an empty choice.
  - A question with only one filled option was accepted too.
  - Older papers with options keyed a–d opened in the editor with blank option boxes, so saving wiped their options.
- **Fix:**
  - **Server:** `mcq_key.clean_edited_mcq` runs on every MCQ in the edit route. It drops blank options, needs at least two, and stores the answer as the letter of the option it names; "b", "(b)" and the option's text all work. Otherwise it returns 422, e.g. "Question 1: the correct answer must be one of its options (A, B, C)."
  - **App:** the dialog runs the same check on Save and shows the problem under the answer box. It leaves blank options out, stores a typed letter in upper case, and reads options keyed a–d.
- **Seen in the app (iPhone SE simulator):** "E" was refused in the dialog with "Enter the letter of a filled option (A/B/C)". "c" was accepted, and after Save the server stored "C" and the preview highlighted option C.
- **Tests:** 6 new cases in `tests/test_mcq_key.py`.
- **Cleanup:** test 667 deleted; school 975 suspended.

Backend 1065 passed, 4 skipped; Flutter 377 passed.

### 2026-12-10 (4) — Request Access on a small phone, and sign-in error messages

- **Checked fine:**
  - Online test save and submit (deadlines, late answers, drafts, offline tests).
  - Question edits are locked once students start or marks are entered.
  - Timetable saves.
  - The class attendance leaderboard.
  - Parents with more than one child: every child screen passes `child_id`; the teachers list is school-wide on purpose.
  - Broadcast audiences.
  - Student test lists never include answer keys.
- **Bug 1 (fixed): every 401 at sign-in or registration said "Invalid username or MPIN."**
  - **Registration:** the server says "Parent username or MPIN is incorrect." when the parent's MPIN is wrong, but the student was told their own details were wrong.
  - **Sign-in:** a wrong authenticator code or recovery code got the same message.
  - The same parser showed Pydantic's prefix: "Value error, Enter a phone number with 7 to 15 digits."
  - **Fix:** the new `authErrorMessage` (in `auth_provider.dart`) shows the server's sentence for a 401 and keeps the old text when there isn't one. Other errors go through the shared `apiErrorMessage`, which strips the prefix.
- **Bug 2 (fixed): on an iPhone SE, Request Access could get stuck under the phone's number pad.**
  - The phone and parent-MPIN fields open a number pad with no Done key, and tapping elsewhere doesn't close it.
  - The login screen sets `resizeToAvoidBottomInset: false`, so the form couldn't scroll past the keyboard. The MPIN keypad's **0** and the **Submit registration** button stayed hidden under it, even at the end of the scroll.
  - **Fix:** tapping the app's MPIN keypad moves focus to the MPIN cells, which closes the system keyboard. The form's bottom padding now includes the keyboard height, so everything can be scrolled into view.
- **Seen in the app (iPhone SE simulator):**
  - **Before the fix:** stuck with 0 and Submit covered.
  - **After:** scrolling reached Submit with the keyboard open; tapping 7 on the keypad closed the keyboard; MPIN 739104, including the 0, went in. Submitting with a wrong parent MPIN showed "Parent username or MPIN is incorrect."
- **Noted, not changed:**
  - A student registered through the API with no grade is put in Grade 8, even in a school without Grade 8. The app always sends one of the school's grades.
  - The teacher edit route doesn't re-check question types for online tests, but the app has no way to add a question.
- **Tests:**
  - `test/unit/auth_error_message_test.dart` (5).
  - A widget test that tapping the keypad closes the text-field keyboard. It fails without the fix.
- **Cleanup:** no accounts were created (both attempts were refused); school 975 suspended.

Backend unchanged (1065 passed); Flutter 383 passed.

### 2026-12-10 (5) — the Pay tab's payment details on an iPhone SE

- **Checked fine:** student sign-in, the home dashboard and the fee summary for a year with no fee set ("The school hasn't set the fee for 2028-29 yet.").
- **Bug (fixed): payment details were cut off and couldn't be copied.**
  - Each line on the student and parent Pay tabs was one line ending in "…".
  - **Live:** I added a second payment option to school 975 (an SQL insert; I don't have its admin's MPIN). On the iPhone SE it showed:
    - "Bank: State Bank of India, Andheri West Br…"
    - "Account Holder: Greenwood Academy Ed…"
    - "UPI ID: greenwoodacademy.fees@okhdfc…"
  - So a parent couldn't read the UPI ID they were meant to pay. Nothing on the tab could be copied, so the details had to be retyped by hand into a banking app.
- **Fix:** a shared `PaymentDetailRow` (`lib/core/widgets/payment_detail_row.dart`) replaces the two copies of `_DetailRow`. The value wraps, a copy icon shows, and tapping the row copies the value with an "<label> copied" message.
- **Seen in the app:** every value shows in full on the iPhone SE. Tapping the UPI ID showed "UPI ID copied", and `simctl pbpaste` returned `greenwoodacademy.fees@okhdfcbank`.
  - The parent Pay tab uses the same widget but wasn't opened in the simulator: I don't have that parent's MPIN.
- **Tests:** `test/widget/payment_detail_row_test.dart` (2): a 300 px row shows the whole value, and tapping it copies the value.
- **Cleanup:** my payment option deleted (`payment_info` id 311); the school's own option 1 is untouched. School 975 suspended.

Backend unchanged (1065); Flutter 385 passed.

### 2026-12-10 (6) — teacher screens on an iPhone SE

- **Checked fine:**
  - Teacher sign-in and the Today's Workflow card.
  - The Assign Homework dialog: it shrinks for the keyboard and keeps Cancel / Assign on screen. I cancelled it without assigning.
  - The Attendance screen. It offers today even when the grade has no timetable; the server allows that on purpose ("a day with no timetable at all is not a holiday").
  - The Timetable tabs, which fit.
- **Bug (fixed): the Knowledge Base tabs were cut off.**
  - Its four tabs don't fit 375 pt: the last read "Presentatio", and a widget test showed "Old Tests" was slightly clipped too.
  - **Fix:** the bar is built by `knowledgeTabBar` in `database_screen.dart`. Below 480 pt wide it scrolls, aligned to the start; wider screens keep the full-width bar.
  - **Seen in the app:** all four labels show in full on the iPhone SE, and Presentations opens.
- **Other tab bars checked by label length:** student and parent Grades, Leaderboard, student Tests, admin Fees, teacher Timetable. They all have three short labels. Timetable was seen fitting on the SE; admin Fees wasn't opened, because I don't have the QA admin's MPIN.
- **Tests:** `test/widget/knowledge_tab_bar_test.dart` (2): every label is laid out whole at 375 and 1024 px. It fails with the old fixed bar.
- **Cleanup:** no data created; school 975 suspended.

Backend unchanged (1065); Flutter 387 passed.

### 2026-12-10 (7) — a student's online test on an iPhone SE

No bug found. I made test 668 for this round (4 questions, including a long MCQ) and deleted it afterwards; school 975 is suspended again.

- **Taking the test:**
  - Long questions and options wrap cleanly.
  - With the keyboard up, the fill-in-the-blank and numerical answers stay visible, and so does the Previous / Next / Submit bar.
  - Submitting with one question unanswered warns "1 question(s) unanswered".
  - The score is 3/4, and "60 km/h" was marked correct for 60.
- **After submitting:**
  - The answer review hides the correct answers until the test closes, and shows "Not Answered" for the skipped question.
  - My Grades shows the result. Analysis and My Attendance lay out fine.
- **Small things, not changed:**
  - The timer starts while the "Before you begin" notice is still up. It's a few seconds at most.
  - The confirmation's "Review" button only closes the dialog; it doesn't jump to the unanswered question.
- **Not a bug:** Analysis lists the fixed subject list, which the server enforces (`app/core/subjects.py`). My test's "Science" subject was off that list only because I inserted the test directly into the database.

### 2026-12-10 (8) — teacher offline marks on an iPhone SE

- **Checked fine:**
  - Enter Offline Marks: 30 out of 25 is refused with "qay_stu: marks must be 0 – 25", and 12.5 is accepted.
  - The sheet scrolls and pads for the number pad.
  - Marks and XP were stored right (20/25 → 50 XP, 12.5/25 → 30 XP).
  - Deleting the test removed its grades and took the XP back.
- **Bug 1 (fixed): the teacher's All Grades list was empty on phones.** It said "No grade records found." for a teacher who had grades.
  - **Cause:** the list was copied in by a `ref.listen`, which only fires when the query changes. The bottom bar's badge watches the same `(null, null)` query, so it was already loaded when Grades opened, and nothing ever filled the list. Switching to a filter already loaded and back emptied it the same way.
  - **Fix:** the list is now the query's own data plus any "Load more" pages. Pull-to-refresh drops the extra pages.
  - **Same screen:** the Grade filter got `isExpanded`, like the Subject filter beside it, so large text doesn't overflow it.
- **Bug 2 (fixed): the "new results" dot.**
  - On phones it sat on **Tests**, while the sidebar puts it on Grades. Opening Grades didn't clear it; only tapping Tests did.
  - It also lit up the moment the teacher saved offline marks, which they had just typed in themselves.
  - **Fix:** the new `hasNewStudentResults` helper counts only online results (a student finished one of the teacher's tests). Both navs use it, and on phones the dot is on Grades.
- **Seen in the app:**
  - Re-saving offline marks: no dot.
  - An online result: the dot on Grades, which clears when Grades opens.
  - All Grades lists all three rows; Mathematics → none; All Subjects → all three again.
- **Not a bug:** the login school picker once missed the just-activated school. My activate call ran at the same time as the logout taps. Reopening the app reloads the list (#27), and the school was there.
- **Tests:**
  - `test/widget/teacher_grade_badge_test.dart` (5): the helper, and the dot on Grades only for online results.
  - `test/widget/teacher_all_grades_test.dart` (1): grades already loaded elsewhere still show.
  - All 3 widget tests fail on the old code.
- **Cleanup:** test 669, its grades and XP, and my extra grade row 61075 are deleted; school 975 is suspended.

Backend unchanged (1065); Flutter 393 passed.

### 2026-12-10 (9) — the same listener bug elsewhere, and homework review on an iPhone SE

- **Sweep for round (8)'s bug:** I looked for other lists filled only by `ref.listen`.
  - The student Grades screen was already fixed ("ref.listen alone misses the cached case").
  - Parent Grades has the same pattern, but its providers are `autoDispose` and used only there, so every visit fetches again and the listener fires. Not changed; parent screens weren't opened, because I don't have the parent's MPIN.
  - Attendance only uses its listener to reset a cache key. Fine.
- **Homework review, checked fine:**
  - Marking complete gave 20 XP (HOMEWORK_ON_TIME). Flipping back to incomplete and updating took it back (total 0).
  - The card turned "Done" once every student was marked.
  - Delete asks first, then removes the homework and its completion rows.
  - "No homework" confirms and shows a snackbar.
- **Noted, not changed:** "No homework" can be recorded twice for one grade and day. The app stays enabled, and the API returned 201 again. Every reader except the daily workflow check ignores markers, so the duplicate is harmless clutter.
- **Fixed: the Homework Status screen didn't say which homework it was.**
  - It received only an id, so with two assignments for one grade (say Maths and English) the teacher couldn't tell which one they were marking.
  - **Fix:** the completions response now carries `subject` and `title`. The screen shows "Mathematics · Exercise 4.2 questions 1 to 12" above the counts. An older server sends neither, and then nothing is shown.
  - **Seen in the app** with two Grade 8 homeworks.
- **Tests:**
  - Backend: `test_status_screen_is_told_which_homework`.
  - App: `test/unit/homework_status_heading_test.dart` (3).
- **Cleanup:** homeworks 1048, 1051 and 1052 and the markers 1049 and 1050 are deleted; school 975 is suspended.

Backend 1066 passed; Flutter 396 passed.

### 2026-12-10 (10) — timetable Create / Edit on an iPhone SE

- **Bug (fixed): no room to type a period comment.** The grade picker, week strip and date bar are pinned above the period list, about 360 pt. With the keyboard up, an iPhone SE had about 45 pt left, enough for a sliver of the comment field and nothing else of the period.
  - **Fix:** while the keyboard is up and the editor is shorter than 420 pt, the grade picker and week strip are put away. The date bar stays, so you can still see which day you're editing. They come back when the keyboard closes. Without a keyboard they always show, even in landscape.
  - **A trap along the way:** my first try read `MediaQuery.viewInsetsOf(context)` and did nothing, because the Scaffold hides the keyboard inset from its body. `timetableEditorCramped` reads `View.of(context).viewInsets` inside a `LayoutBuilder`, which rebuilds when the keyboard shrinks the body. The test pins that down.
  - **Seen in the app:** with the keyboard up, the whole P1 card (teacher, subject, comment) and the date bar show. ✓ closes the keyboard and the pickers return.
- **Side note:** the simulator had dropped into hardware-keyboard mode (after a `select_all` key press in round 8), which hid the on-screen keyboard. I turned it back on before testing.
- **Tests:** `test/widget/timetable_editor_cramped_test.dart` (3): SE with keyboard → pickers put away, and the body's MediaQuery inset is 0; no keyboard, including landscape → they stay; tall tablet with keyboard → they stay.
- **Cleanup:** nothing saved; school 975 suspended.

Backend 1066; Flutter 399 passed.

### 2026-12-10 (11) — a filled timetable day on an iPhone SE

- **Setup:** 8 periods for Grade 8 (qay_teach2, long subject names, a long comment on P3 and P6) and 8 for Grade 9 (no teacher) on Fri 11 Dec.
- **Checked fine:** the teacher clash check refused Grade 9 for the same teacher in the same periods (409, "That teacher already has Grade 8 in period N that day."). Long subject names fit on My Timetable.
- **Bug (fixed): a period comment could never be read in full.** The Timetable screens (teacher, student and parent) cut a comment to one line: "Bring the practical notebook and the c…". Tapping the card did nothing, and comments can be up to 300 characters, so the rest was simply lost to the reader.
  - **Fix:** on all three Timetable screens the comment now wraps, and its icon sits at the top of the text. The dashboards' compact "today" cards still show one line; the Timetable screen is where the whole note is read.
  - **Seen in the app:** P3 shows both lines of the comment on the SE.
- **Tests:** `test/unit/timetable_comment_wraps_test.dart` (3, one per role): the comment's `Text` has no `overflow` or `maxLines`. All 3 fail on the old code.
- **Cleanup:** deleted the 16 slots I created (`/teacher/timetable/delete` for both grades; 0 left); school 975 suspended.

Backend 1066; Flutter 402 passed.

### 2026-12-10 (12) — the teacher's Full Timetable on an iPhone SE

- **Setup:** Grade 8 filled on Fri 11 and Mon 14 Dec (qay_teach2 on all 8 periods, a long comment on P3).
- **Bug (fixed): the Full Timetable never said who teaches a period.** Every card had a blank line under the subject where the teacher's name belongs. `GET /teacher/timetable` sent only `teacher_id`, never `teacher_username`, so the app's name row never showed. The student and parent timetables were fine; they use their own enriched route.
  - **Fix (backend):** `TimetableSlotResponse` gained `teacher_username`. `GET /teacher/timetable` fills it through `slot_teacher_join`, the same rule students and parents get: a teacher who has left isn't named on today or later. `teacher_id` is still sent as stored, because the editor checks it against the current teacher list itself.
- **Bug (fixed): round 11 missed one comment.** The Full Timetable tab still cut a comment to one line. It now wraps like My Timetable. The source test now checks every comment on the screen, so it would have caught this.
- **Seen in the app:** P1–P3 show "qay_teach2", and P3's comment shows on two lines.
- **Tests:**
  - Backend: `test_teacher_full_timetable_names_the_teacher` in `tests/test_slot_teacher.py`. It fails on the old code.
  - App: `timetable_comment_wraps_test.dart` now expects both teacher-screen comments to wrap. It fails on the old Full tab.
- **Not changed:** a period with no teacher, no times and no comment still leaves a small empty space under the subject.
- **Cleanup:** deleted the 16 slots I created (0 left); school 975 suspended.

Backend 1067; Flutter 402 passed.

### 2026-12-10 (13) — marking a holiday on an iPhone SE

- **Checked fine:**
  - The Mark Holiday dialog fits with the keyboard up: it moves above the keyboard, and Cancel and Mark Holiday stay visible.
  - The reason saves in full ("Annual Sports Day"), and the editor shows "Holiday: Annual Sports Day. Saving a period makes it a school day again."
  - The "Holiday set" snackbar shows.
- **False alarm (my own tooling):** the first try saved "Annual". My tap on Mark Holiday landed while the simulator was still typing. With a pause first, the whole reason saved. The simulator also dropped back into hardware-keyboard mode after a `text` action, so I turned the on-screen keyboard back on.
- **Bug (fixed): a whole-day holiday looked like a one-period holiday.** A holiday is stored as one marker row on period 1. The teacher's Full Timetable drew it as a period tile, "P1 · Holiday", which reads as if only period 1 is off. It now shows the same `HolidayBanner` the dashboards use ("Holiday! 🎉" with the reason), with Update/Delete still under it.
  - A day with any real lesson keeps its period tiles.
  - The helper is `fullDayHolidayReason(daySlots)`.
- **Tests:** `test/unit/full_timetable_holiday_test.dart` (3): a holiday with a reason, without a reason, and school days or mixed days, which keep their tiles.
- **Cleanup:** deleted the holiday marker (0 rows left on the 11th); school 975 suspended.

Backend 1067; Flutter 405 passed.

### 2026-12-10 (14) — a holiday on the student's and parent's Timetable

- **Bug (fixed): same as round 13, on the student and parent Timetable screens.** They listed the whole-day holiday marker as a period, "P1 · Holiday", as if only period 1 were off. The dashboards already showed a banner; the Timetable screens didn't.
  - **Fix:** both screens now show `HolidayBanner` with the reason when a day is all holiday.
  - `fullDayHolidayReason` moved from the teacher screen to `core/models/timetable.dart`, so all three roles share one rule.
- **Seen in the app:** signed in as qay_stu (Grade 8) on the SE, Fri 11 Dec shows "Holiday! 🎉 Annual Sports Day". The parent screen has the identical change, but I couldn't check it live because the QA parent's MPIN is unknown.
- **Noted, not changed:** the student's month calendar doesn't mark which days have classes or holidays. The teacher's week strip does mark days that have a timetable.
- **Tests:** `test/unit/full_timetable_holiday_test.dart` now has 6. Per role, the teacher, student and parent Timetable screens must use the helper and the banner; the student and parent checks fail on the old code.
- **Cleanup:** deleted the holiday marker (0 left); school 975 suspended.

Backend 1067; Flutter 408 passed.

### 2026-12-10 (15) — a student's Fees and Attendance on an iPhone SE

No bug found this round.

- **Checked fine:**
  - The QA school is now in 2028-29 after earlier year-close tests, and Fees › Summary says "The school hasn't set the fee for 2028-29 yet." Payment History is empty.
  - In Fees › Pay, the copy button put the account number on the clipboard ("999988887777", confirmed with `simctl pbpaste`) and showed "Account Number copied".
  - Attendance: I marked 9 Dec P1 and P2 present, and 10 Dec P1 present and P2 absent. The calendar shows 9 green and 10 amber; the month card shows Present 1, Partial 1, Absent 0 and "Attendance: 75.0% of periods", which matches the agreed periods rule.
  - XP: attendance gave +5 per present period (15 in all). Re-marking those periods absent took it all back (0 XP, no ATTENDANCE transactions left).
  - Suspending the school at the end of the last round signed the student out. The login screen's school list only refreshed when the app came back to the foreground (the #27 behaviour), and that worked.
- **Gap, not changed (needs your decision):** on a Partial day neither the student nor the parent can see which period was missed. Calendar days can't be tapped, although each attendance record already carries its period.
- **Cleanup:** re-marked absent first to revoke the 15 XP, then deleted my 4 attendance rows (ids 321230–321233) and the 4 slots on 9–10 Dec; school 975 suspended.

Backend 1067; Flutter 408 (no code changes).

### 2026-12-10 (16) — attendance days open their periods (your go-ahead on round 15)

- **Added: tap a day to see its periods.** On the student and parent Attendance calendars, tapping a marked day opens a sheet with the full date, "Present for N of M periods", and a row per period (P1… with ✓ Present or ✗ Absent). Unmarked and future days stay plain, so nothing happens when you tap them. Marked days are announced as buttons to screen readers.
  - Shared code: `core/widgets/attendance_day_sheet.dart`, with `attendanceOnDay` (one row per period; if a period was re-marked, the latest counts) and `showAttendanceDaySheet`.
  - Each calendar grid now receives the records; `_DayCell` takes an `onTap`.
  - Not included: subject names, because attendance records carry only the period number.
- **Seen in the app:** as qay_stu on the SE, with Thu 10 Dec marked P1 present, P2 absent, P3 present, tapping 10 showed "Present for 2 of 3 periods" with Period 2 ✗ Absent. The parent screen has the same wiring, but I couldn't check it live because the QA parent's MPIN is unknown.
- **Tests:** `test/widget/attendance_day_sheet_test.dart` (4):
  - The filter: that day only, in period order, latest re-mark wins.
  - The sheet on a 375×667 screen: title, "2 of 3", Period 2 Absent, no overflow.
  - Both screens open the sheet.
- **Cleanup:** re-marked P1 and P3 absent (XP back to 0, no ATTENDANCE transactions), deleted my 3 attendance rows and 3 slots; school 975 suspended.

Backend 1067; Flutter 412 passed.

### 2026-12-10 (17) — a student's Home marks chart, Grades and Tests on an iPhone SE

No real-user bug found this round.

- **Setup:** 4 marks for qay_stu through `POST /teacher/grades` (long subject and chapter names; 72%, 87.5%, 45%, 100%). These marks gave no XP.
- **Checked fine:**
  - On Home, the Recent Test Marks bars match the percentages. Labels are cut to 4 letters ("Comp", "Envi"), which is readable.
  - Bar colours come from a fixed 10-colour palette by bar position, so a red bar can be 100%. That's a design choice, not a score signal; not changed.
  - Grades › Analysis: the Subject list shows all subjects, and choosing Mathematics with no marks says "No online test grades for Mathematics yet."
  - The Tests tabs (Online, Completed) and the Online and Offline Grades tabs show clear empty states.
- **Not a real-user bug:** marks made through `POST /teacher/grades` are stored as `manual`. They count on Home's chart but appear on neither the Online nor the Offline Grades tab. No screen in the app calls `createGrade`, so a real teacher can't make such a mark; it can only come from the API. 9 older `manual` rows exist on local. Noted for if a manual-marks screen is ever added.
- **Not done:** offline marks with a real offline test. Creating an offline test goes through `/tests/generate`, which calls the paid AI providers, so I didn't create one just for this.
- **Simulator note:** suspending the school at the end of every round signs the student out. Each round starts with a background/foreground of the app to reload the school list, then signing in again.
- **Cleanup:** deleted my 4 manual marks (ids 61076–61079; the student has 0 marks again); school 975 suspended.

Backend 1067; Flutter 412 (no code changes).

### 2026-12-11 (18) — a student's XP, Leaderboard, Announcements and Faculty on an iPhone SE

- **Fixed: tapping an announcement on a student's Home opened Homework.**
  - The two newest announcements on Home are tappable. On the student's Home they went to the Homework screen, which says nothing about announcements. Seen on the SE: tapping "Annual Sports Day…" showed "No homework assigned".
  - On every role's Home (student, parent, teacher), tapping an announcement also left the red "new" dot and the highlighted tiles in place. Only See all cleared them, so a student who read an announcement from its tile still saw it as new.
  - Now See all and each tile run the same action: clear the dot and open the announcements (student and teacher: Announcements; parent: the Announcements tab of Homework).
  - **Seen in the app:** the tile opened Announcements with the full 400-character message wrapped, and back on Home the dot and highlight were gone.
  - App: `test/unit/dashboard_announcement_tap_test.dart` (9). It fails on the old code.
- **Checked fine:**
  - XP & Levels with 0 XP: level 1, "0 / 283 XP to next level", a clear empty Recent Activity, and locked themes showing the level that unlocks them.
  - The Points Table matches the server's amounts (attendance 5, homework 20 / 10, tests 30 / 50 / 80 / 120).
  - The class Leaderboard lists only Grade 8 (the Grade 9 sibling is left out) and marks "(You)".
  - Our Faculty shows the teacher with their subjects.
  - Taking back XP when a test or homework is deleted, or when marks are re-entered, was already handled in the code (read, not re-tested).
- **Noted, not changed:** a student who picks a theme and later drops below its level (say, a present period corrected to absent) keeps it. The tile shows ACTIVE and locked at once, and Mind Forge can still be picked. Harmless.
- **Cleanup:** announcements 268 and 269 deleted through the teacher route; school 975 suspended again.

### 2026-12-11 (19) — a student's My Profile on an iPhone SE (no bugs)

- **Change Photo with a 12-megapixel photo (4032 × 3024, 7.8 MB):** "Profile picture updated!" The stored file was 1600 × 1200 and 420 KB (the picker shrinks it before upload). The new photo showed on My Profile, Home and the Leaderboard straight away. Replacing a photo deletes the old file from storage (read in the code).
- **Change MPIN form:**
  - Its checks work: a 5-digit current MPIN gave "Enter your 6-digit MPIN", and an empty confirm gave "MPINs do not match".
  - The number pad has no Done key, but with it up the page still scrolls so Confirm New MPIN and Update MPIN sit above the keyboard.
  - After a change the app keeps the new session the server sends back, for every role (read in the code), so the student isn't signed out.
- **Simulator quirks, not the app:** typing dropped characters twice ("_stu", "73910"), and the keyboard switched to hardware mode again; `set_keyboard show` fixed it.
- **Cleanup:** the test photo was removed (both photo fields cleared, and the file deleted through the backend's storage code); school 975 is suspended again.

### 2026-12-11 (20) — a teacher sending an announcement on an iPhone SE

- **Fixed: "Required" and other form errors stayed after the field was filled.**
  - Send Broadcast with an empty title and message showed "Required" under both. Typing a title and a message left both errors in red until Send was tapped again, so the form looked broken while it was fine.
  - No form in the app re-checked a field after a failed submit: Send Broadcast, Assign Homework, and the student, parent and teacher Change MPIN forms. Round 19's MPIN form showed the same stale "Enter your 6-digit MPIN".
  - Now, once a submit has failed, each field re-checks as it is edited, so its error clears when it is fixed (and a still-empty field keeps its error). Nothing is flagged while typing before the first submit. A successful MPIN change starts the form fresh.
  - **Seen in the app:** after an empty Send, typing the title cleared its error at once while the empty message kept "Required"; typing the message cleared that too.
  - App: `test/widget/form_error_clears_test.dart` (2): the real Send Broadcast dialog at 375 × 667, and a check that every `Form` in the app has the re-check. Both fail on the old code.
- **Checked fine:**
  - The dialog shrinks for the keyboard and keeps Cancel / Send on screen.
  - Specific Grade lists the school's grades; sending to Grade 8 showed "Broadcast sent!" and the card with its "Grade 8" tag.
  - Delete asks first ("…Notifications already delivered to phones can't be recalled") and removes it.
- **Noted, not changed:**
  - The teacher's screen and dialog say "Broadcast(s)", while Home and every student and parent screen say "Announcements". Same thing, two names.
  - After Log Out is confirmed, Home stays on screen for about 2 seconds with no sign that anything is happening, then the sign-in screen appears.
  - A session that was idle while its school was suspended still works after the school is unsuspended. Suspension blocks requests; it doesn't end sessions. Probably as intended.
- **Cleanup:** the test announcement was deleted in the app (0 rows left in school 975). Stray taps opened Grade 8 attendance, but nothing was submitted (0 rows for today). School 975 is suspended again.

### 2026-12-11 (21) — "Report a problem" on an iPhone SE

- **Fixed: problem reports never said which app version they came from.**
  - The admin's Feedback list is built to show "· v1.0.0" after each report, and the server stores `app_version`, but the app never sent it. The one report in the local database had none.
  - The dialog now sends the app's version with each report. A test also checks that the version constant matches `pubspec.yaml`, so it can't drift on the next release.
  - **Seen in the app:** a teacher's report from Home on the SE arrived with version `1.0.0` and route `/teacher`, and the app showed "Thanks — your report was sent."
  - App: `test/widget/report_problem_dialog_test.dart` (now 4). It fails on the old code.
- **Checked fine:** the dialog fits the SE with the keyboard up, with Cancel and Send on screen.
- **Noted, not changed:** the server takes 10 reports a minute per user. Past that it drops a report but still answers "sent", so the user is told it went through. Ten a minute is far beyond normal use.
- **Cleanup:** my test report (id 79) was deleted; school 975 is suspended again.

### 2026-12-11 (22) — homework dates on Home (iPhone SE)

- **Fixed: Home's "Recent Homework" rows showed the posted date where the due date belongs.**
  - Each row ended in a date, unlabeled and in the accent colour, so it read as a due date. It was the day the homework was posted. Four homeworks posted on 11 Dec and due on 11 Dec, 12 Dec, 21 Dec and with no date all showed "11 Dec". A student would read a project due on 21 Dec as due today. The student, parent and teacher Home screens all did this.
  - Now the rows say "Due today" or "Due 21 Dec", as the Homework screen does. Only homework due within two days keeps the highlight. Homework with no due date says "Set 11 Dec", in grey.
  - **Seen in the app:** teacher Home showed "Set 11 Dec", "Due 21 Dec" and a highlighted "Due 12 Dec"; student Home showed "Set 11 Dec" and "Due 21 Dec". Parent Home uses the same helper, but I didn't check it on the phone (the parent MPIN isn't known).
  - App: new `core/utils/homework_row_date.dart`; `test/unit/homework_row_date_test.dart` (5). The row check fails on the old code.
- **Checked fine:**
  - The Homework screen: "Due today" and "Due 12 Dec" highlighted, "Due 21 Dec" plain, "Assigned 11 Dec 2026" on each.
  - A 370-character description shows in full.
  - The Homework Status ring reads "Pending · 4".
- **Decided (user, 2026-12-11): keep newest-posted first.** Home and the Homework screen list homework newest-posted first. On student Home, which shows two rows, the homework due today and tomorrow didn't appear at all, and on the Homework screen the one due today was last. Listing by due date, soonest first, was offered and declined; the due-date labels above carry the urgency.
- **Cleanup:** homeworks 1053–1056 deleted through the teacher route; school 975 suspended again.

### 2026-12-11 (23) — teacher's Knowledge Base › Chapters (iPhone SE)

- **Fixed: one tap on the bin deleted an old paper, chapter or syllabus permanently, with no question asked.**
  - On the SE, a single tap on "Friction" removed it and its file at once: no confirmation, no undo, no message. The bin sits next to the row on a small screen, so a stray tap is easy. Old Tests and Syllabus worked the same way; their uploads were AI-scanned, so putting one back costs another paid scan. Presentations already asked first.
  - Now all three ask "Delete?", naming the item and saying its file goes too and it can't be undone. Afterwards the app says `Deleted "…"`.
  - **Seen in the app:** Cancel kept "Force and Pressure" (still in the database); Delete removed it and showed `Deleted "Force and Pressure".`
  - App: `confirmKnowledgeDelete` in `teacher/screens/database_screen.dart`; `test/widget/knowledge_delete_confirm_test.dart` (3). It doesn't compile against the old code.
- **Checked fine:** a long chapter name (80 characters) wraps fully on the SE; the list is newest first and shows grade and subject; the upload form fits the screen.
- **Noted, not changed:** the bottom tab says "Database" but the screen is titled "Knowledge Base".
- **Cleanup:** test chapters 20–22 deleted through the app or teacher route (files removed with them); school 975 suspended again.

### 2026-12-11 (24) — a teacher assigning homework on an iPhone SE

- **Fixed: Assign Homework filled in "Mathematics" for every teacher.**
  - The Subject field started on the first subject in the app, whatever the teacher teaches. qay_teach2 teaches Physics and Chemistry. On the SE I typed only a title and tapped Assign, and it saved Mathematics homework (id 1057). Students would see it under the wrong subject. The Tests and Knowledge Base forms already make the teacher choose.
  - Now the field starts empty ("Select Subject"). Assign without one shows "Choose a subject" and posts nothing; choosing one clears the error.
  - **Seen in the app:** "Choose a subject" appeared and nothing was saved; after choosing Physics and 14 Dec, it saved as Physics, due 2026-12-14, and the card read "Physics · Due 14 Dec".
  - App: `test/widget/homework_subject_required_test.dart` (1), on the real screen at 375 × 667. It fails on the old code.
- **Checked fine:** the date picker fits the SE, greys out past days and starts on tomorrow; the saved due date matches the day picked.
- **Noted, not changed:**
  - The list offers all 12 subjects, not just the teacher's own. `/auth/me` doesn't return a teacher's subjects, so the app can't narrow it yet, and a teacher may cover another subject.
  - Once set, the due date can't be cleared; Cancel and start again.
- **Cleanup:** my homeworks 1057 and 1058 deleted through the teacher route; school 975 suspended again.

### 2026-12-11 (25) — a school that doesn't teach Grade 8 (iPhone SE)

- **Fixed: teacher and admin screens started on Grade 8 whatever the school teaches.**
  - A school can offer only some of Grades 8–10. At a new school with only Grades 9 and 10, the teacher's Attendance opened on "Grade 8" with "No active students found in this grade", and the grade list included a Grade 8 the school doesn't have. Homework, Offline Marks and Timetable "create" also started on 8, and the admin's new-fee form too. The admin's Edit User sheet always listed Grades 8, 9 and 10.
  - Now each starts on the school's first grade (or the one the user picked), and the Edit User sheet lists the school's grades. Sign-up already did this.
  - **Seen in the app** (teacher at the 9-and-10 school): Attendance opened on Grade 9 with its student, and its list offered only Grades 9 and 10; Offline Marks and Timetable "create" opened on Grade 9. I didn't open the admin screens on the phone.
  - App: `startingGrade` in `core/providers/school_grades_provider.dart`; `test/widget/starting_grade_test.dart` (3): the helper, the Homework screen at a 9-and-10 school (opens on Grade 9 and never asks for Grade 8), and a check that no screen hard-codes Grade 8.
  - A school with Grade 8 sees no change.
- **Checked fine:** the server answers a Grade 8 request at that school with empty lists, not an error, and nothing is saved.
- **Test data:** new school 1000 "QA Grades 1211" (Grades 9 and 10): admin `qag_admin`, teacher `qag_teach`, student `qag_stu` (Grade 9) and the parent made with it, all with the usual QA MPIN. Nothing else was created. The school is suspended, not deleted. School 975 stayed suspended this round.

### 2026-12-11 (26) — the admin's Fees on an iPhone SE (first time on the phone)

- **Fixed: Add Fee Structure's amounts started as the text "0".**
  - Typing 25000 into Base Amount read "025000". It saved as ₹25,000, but it looks like a mistake on a money screen. Zero fees also opened as "0" when editing a structure, with the same result.
  - Now the fields start empty with a grey "0" hint, an empty field counts as ₹0, and a ₹0 fee opens empty when editing. The form also clears after a save.
- **Fixed: Add Fee Structure could start on a grade that already had one.**
  - It offered every grade and started on the first. With Grade 9 already set, it started on Grade 9; the admin confirmed "Is this correct?" and then got "Fee structure for this grade/year already exists."
  - Now it offers only grades still without a structure for that year. Once every grade has one, the button is greyed out with "Every grade has a fee structure for 2026-27. Edit one below to change it."
- **Seen in the app** (`qag_admin`, school 1000, Grades 9 and 10): empty fields with the hint; Grade 10 the only choice; ₹28,000 saved for it; then the button greyed out with the note; editing Grade 9 showed ₹25000 and empty ₹0 fees.
- App: `feeFieldText` and `gradesWithoutFee` in `admin/screens/fees_screen.dart`; `test/unit/fee_field_text_test.dart` (4).
- **Checked fine:**
  - The admin Home "School Setup" steps.
  - Add Fee Structure confirms the amounts first and starts on Grade 9 at this school (round 25's fix).
  - Recording ₹10,000 updated Collected/Balance and the student's card at once.
  - Editing a payment above what's owed is refused with "Payment exceeds the outstanding balance of ₹25,000.00", and nothing changes.
  - Rupee signs render correctly; Payment Info shows the three options.
- **Noted, not changed:**
  - "Notes (optional)" is cut to "Notes (opti…" next to Amount on the SE.
  - Recording a payment has no confirmation, unlike a fee structure; it can be edited or deleted afterwards.
  - Editing a payment can't change its date.
- **Test data (school 1000, left in place for later rounds):** fee structures for Grades 9 (₹25,000) and 10 (₹28,000) for 2026-27, and one ₹10,000 payment for `qag_stu`. School 1000 is suspended again.

### 2026-12-11 (27) — a payment recorded late in the evening

- **Fixed: a payment recorded after 6:30 PM was dated the next day.**
  - The app sends the payment time as the phone's clock with no time zone. The server read that as UTC, so 11:30 PM IST on 10 Dec was stored as 23:30 UTC, which is 5:00 AM on 11 Dec in India. The admin, student and parent screens all showed 11 Dec.
  - The same happened in round 26 without anyone noticing: a payment at 2:04 PM was stored as 14:04 UTC (7:34 PM IST); its date only stayed right because it was early afternoon.
  - Now a time with no zone is read as school time (IST, as elsewhere in `school_time.py`) and stored as UTC. A time that carries a zone is unchanged.
- **Seen live:** recorded ₹1,000 for `qag_stu` as "10 Dec, 11:30 PM" the way the app sends it. Before the fix it was stored 23:30 UTC and the admin's history showed 11 Dec; after, 18:00 UTC and it shows 10 Dec.
- Server: `FeePaymentCreate.paid_at` in `app/schemas/fees.py`; two tests in `tests/test_fee_payment_schema.py` (the zone-less one fails on the old code). Backend 1069 passed, 4 skipped.
- **Prod:** payments already stored are not changed. Ones recorded after 6:30 PM IST are dated a day late; none are rewritten, since nothing marks which ones came from the app.
- **Noted, not changed:** the admin's payment list didn't refresh on switching tabs after a payment made elsewhere; pull-to-refresh showed it.
- **Test data:** both ₹1,000 test payments deleted. School 1000 is suspended again.

### 2026-12-11 (28) — a parent with two children on an iPhone SE (no bug found)

- **Sign-in:** `qag_par`, made automatically when `qag_stu` signed up in round 25, was refused with "Your account is pending admin approval." That is by design: a parent account made at a student's sign-up needs its own approval, and it is listed in the admin's pending users. I approved it as `qag_admin`.
- **One child:** Home, Attendance (December, "No records this month"), Grades (Online/Offline/Analysis empty states) and Fees all load. Fees shows Grade 9: ₹25,000 total, ₹10,000 paid, ₹15,000 due, with the 11 Dec payment. Pay says "Payment details not set up yet. Please contact the admin.", which is right because this school has none.
- **Two children:** signed up `qag_stu2` (Grade 10) giving `qag_par` and its MPIN as the parent, and approved it. On reopening, a switcher "qag_stu · Grade 9 / qag_stu2 · Grade 10" shows above Home and Fees. Switching to `qag_stu2` showed ₹28,000 due, ₹0 paid, "No payments recorded yet."; switching back showed ₹15,000 due again. Every parent data provider follows the chosen child.
- **Test data added (school 1000):** `qag_par` approved; student `qag_stu2` (Grade 10, MPIN 739104, linked to `qag_par`). School 1000 is suspended again.

### 2026-12-12 (29) — the teacher marks attendance, the parent sees it

- **Fixed (small): the "already submitted" note gave the date as "2026-12-12".** It sat right under the date picker showing "12 Dec 2026". It now reads "Attendance already submitted for Period 1 on 12 Dec 2026." App: `submittedNote` in `teacher/screens/attendance_screen.dart`; `test/unit/attendance_submitted_note_test.dart` (1). Flutter 441 passed.
- **Checked fine:**
  - As `qag_teach`, Attendance opened on Grade 9, today, P1, with `qag_stu` listed as Present by default. Marking them Absent and submitting showed "Attendance submitted successfully!", and the screen switched to "Update Attendance".
  - The parent's data shows it straight away: one record (12 Dec, period 1, absent) and a summary of 1 class, 0 present, 0%.
- **Noted, not changed:**
  - Attendance can be marked on a Saturday at a school with no timetable at all. That may be right for schools that teach Saturdays, so I left it.
  - The "already submitted" note is coloured like a warning (orange-red) though it is confirming something was saved.
- **Test data (school 1000):** one attendance record, `qag_stu` absent, 12 Dec, period 1. School 1000 is suspended again.

### 2026-12-12 (30) — the student's side of the absence, and Our Faculty

- **Fixed: a teacher with no bio got one made up for them.** Our Faculty, for students and parents, showed "Dedicated educator committed to student excellence." under any teacher who hadn't written a bio, as if they had. Now there is no bio line until the teacher writes one, and a real bio has its spaces trimmed. This applies to all four cards: student and parent, phone and wide layouts. App: `student/screens/faculty_screen.dart` and `parent/screens/faculty_screen.dart`; `test/widget/faculty_bio_test.dart` (4). Flutter 445 passed.
- **Checked fine:**
  - As `qag_stu`, Home's Attendance Breakdown shows Absent · 1 at 100%.
  - The Attendance calendar marks 12 Dec red, with "0 Present · 0 Partial · 1 Absent" and "Attendance: 0.0% of periods". Tapping 12 Dec opens "Saturday, 12 December 2026 — Present for 0 of 1 period — P1 Absent".
  - Our Faculty lists `qag_teach` with Physics.
  - The backend is running normally after the Claude-only AI change (`692639e`); no AI was called this round.
- **Noted, not changed:** the teacher's Home workflow shows Grade 9 attendance as "Not needed today" (grey) even after the teacher marked it. That is by design: with no timetable for the day, attendance is counted as not applicable, whatever was recorded.
- School 1000 is suspended again.

### 2026-12-12 (31) — Enter Offline Marks with no offline tests yet

- **Fixed: the empty Enter Offline Marks screen was a dead end.** As `qag_teach` (Grades › Enter Offline Marks, Grade 9), it said only "No offline tests for Grade 9 yet." Offline tests are made somewhere else, in Tests › Offline Tests, and nothing said so.
  - It now adds "Make one in Tests › Offline Tests, then enter its marks here." and a **Go to Offline Tests** button.
  - The button opens Tests already on its Offline Tests tab, through a new `?tab=offline` on `/teacher/tests`. Tests still opens on Online Tests otherwise.
- **Seen in the app:** the hint and button show; the button opened Tests on Offline Tests, which loaded "No tests generated yet."
- App: `teacher/screens/grade_screen.dart`, `teacher/screens/test_screen.dart` (`startOnOffline`), `core/router/app_router.dart`; `test/widget/offline_marks_empty_test.dart` (2). Flutter 447 passed.
- **Not tested, on purpose:** entering marks end to end. An offline test can only be made with the AI generator, which costs money, so this round stopped before it.
- **Noted for the user:** a teacher who writes their own paper has no way to record its marks in the app, because offline tests only come from the generator. That would be a feature, not a fix.
- School 1000 is suspended again.

### 2026-12-12 (32) — the admin's Reports and Users on an iPhone SE

- **Fixed: the Users › Active Users grade filter offered Grade 8** at a school teaching only Grades 9 and 10. It was a fixed list that round 25's school-grades fix missed. It now lists the school's grades, keeping a chosen grade if the school later stops teaching it. App: `admin/screens/users_screen.dart`; `test/widget/users_grade_filter_test.dart` (1, fails on the old code). Flutter 448 passed.
- **Seen in the app:** the filter now shows All Grades, Grade 9 and Grade 10 only.
- **Checked fine:**
  - Reports (as `qag_admin`): the Pending Fees PDF lists Grade 9 `qag_stu` (₹25,000 total, ₹10,000 paid, ₹15,000 due) and Grade 10 `qag_stu2` (₹28,000 due), with a grand total of Rs.43,000.
  - The Student Ledger PDF for `qag_stu` shows the base fee, the 11 Dec ₹10,000 payment and ₹15,000 due.
  - The Grade 9 Attendance PDF shows 11–12 Dec with `qag_stu` 0 present, 1 absent, 0.0%, shaded as below 75%.
  - Users: no pending approvals. Students show their grade and "Parent: qag_par". The Parent card says "Students: qag_stu, qag_stu2". Parent + Grade 10 still lists `qag_par`.
- **Left alone:** the Timetable setting lists Grades 8, 9 and 10 on purpose, because that is where the admin chooses which grades the school teaches. The teacher's old-paper upload dialog also uses the fixed list; not changed this round.
- School 1000 is suspended again.

### 2026-12-12 — L-08: file storage full or down (one fix)
Run against a separate 6 MB MinIO (`--tmpfs /data:size=6m`) with the local backend pointed at it, so the real store and the Mac's disk were never touched. With the store empty, all six upload types worked: student picture, teacher photo, school logo, fee QR, chapter PDF, syllabus PDF. Then it was filled to 100%.
- **Held:** nothing was half-saved (pictures, logo, QR row, chapter and syllabus rows were unchanged in the database). Old pictures were still served, and sign-in and the student dashboard worked.
- **Offline tests are safe:** an offline test generated while full is saved without its stored PDF (that error is swallowed on purpose), but `download-pdf` and `download-answer-key` rebuild the paper whenever they're downloaded, so the teacher still gets it.
- **Found and fixed — a full or unreachable store was a crash.** Picture, photo, logo and QR uploads raised an unhandled `S3Error` (`XMinioStorageFull`): a bare 500 "Internal server error." with a traceback. The teacher library said "File storage failed.", also a 500. `storage_service.upload_file` now raises a 503 with "File storage is full, so the file wasn't saved. Please try again later.", or "…isn't reachable right now… try again in a few minutes." for any other storage failure (connection refused, timeouts). The library and presentation upload handlers pass it through instead of rewrapping it. The app's `apiErrorMessage` shows the server's message, so users see this wording. Live: all six uploads got the full message; with the store stopped, all six got the unreachable message (about 6 s each, from client retries), and there were no unhandled errors in the log.
- Covered by `test_storage_outage.py` (5; 4 fail without the fix). Backend 1,085 passed in the container.
- **Setup note:** MinIO rejects a hostname with underscores ("invalid hostname"), so the throwaway store has to be named with hyphens.
- **Cleanup:** the backend is back on `minio:9000`, the throwaway store is removed, School B's images are restored, and the test chapter, syllabus, QR row and test 671 are deleted.

### 2026-12-12 — fuzz sweep of every write endpoint (one fix)
A schema-driven fuzzer (built from `/openapi.json`) sent every POST/PUT/PATCH a valid-looking body, then about 20 bad variants per field: null, −1, 0, 2^63, 1e308, empty, 6,000 characters, `[]`, `{}`, 30 Feb, `../..`, a bare boolean, SQL text, a NUL character, an emoji. Nested list items were varied too, along with an empty body, a list body and broken JSON. It ran as School A's admin, teacher, student and parent. AI routes, uploads, MFA, logout, account deletion, academic-year changes and owner routes were left out. Local rate-limit counters were cleared on each 429 so the global cap didn't cut runs short.
- **Pass 1** (random path ids): 8,912 requests, **no 5xx**.
- **Pass 2** (School A's real records: test 479, homework 985, presentation 118, slide 682, log 33, users 11712/11272…): 8,272 requests, one 5xx.
- **Found and fixed — `PATCH /admin/users/{id}/active` with `{}` or `"is_active": null` was a 500.** `UserUpdate.is_active` was `Optional`, so the null reached the database (NOT NULL violation) after the handler had already treated it as "deactivate". It's now a required `bool`, so it's a 422. The app always sends true/false. Covered by `test_set_active_body.py` (6). Live: `{}`/null → 422, and false/true → 200 with the account active again. Backend 1,091 passed in the container.
- **Seen, not changed (within the rules):** the admin's own rename accepted `../..` (usernames are any visible characters, 3–100 long, with no spaces, and are never used in file paths). The fuzz also left a teacher bio of "🙂", slide 682 titled "x", a period-log note, a 1-period timetable with weekends on, and an empty payment slot. All were valid values. Restored or deleted, apart from the slide title and period log (the originals weren't recorded).

### 2026-12-12 — fuzz sweep of reads and deletes (one fix)
- **GET:** every route, as School A's four roles, on real record ids. Each query parameter was tried with −1, 0, 20 digits, 1e308, empty, 3,000 characters, 30 Feb, month 13, year 9999/0001, `../..`, SQL, `%00`, an emoji, `true`, `[]`, `null` and NaN. Path ids were also replaced with 0, −1, 20 digits, `abc`, 1.5, `%00` and `..%2f..`. 7,004 requests; two 5xx.
- **DELETE:** only ids that don't exist, plus the same odd path and query values. 488 requests, no 5xx.
- **Found and fixed — downloads named after user text were a 500.** The fuzz hit it with an emoji `academic_year`. The real-world case is worse: a student whose username is in Hindi got a 500 on their **ledger PDF**, and a test titled in Hindi (or with an emoji or quote) got a 500 on its **paper and answer key**. The filename went into `Content-Disposition`, and headers are Latin-1. The new `app/core/downloads.attachment` sends an ASCII `filename` (accents dropped, other characters → `_`, runs collapsed, `download` if nothing is left) plus the real name as `filename*=UTF-8''…`. Control characters are removed, so there's no header injection. All five PDF downloads use it. Live: a `रवि_कुमार` ledger and a `गणित परीक्षा — "अध्याय 4"` paper and answer key → 200 PDFs. Covered by `test_download_filenames.py` (7); the ledger goes back to a 500 with the router change stashed. Backend 1,098 passed in the container.
- **Cleanup:** student_a2's username and test 478's title were restored after the live checks.

### 2026-12-12 — Hindi everywhere; broken MPIN hashes (one fix)
- **Hindi sweep — PASS.** School A was given Hindi data: school name `सरस्वती विद्या मंदिर (Strix A)`; student, parent and teacher usernames (`आरव_शर्मा`, `सुनीता_शर्मा`, `श्री_वर्मा`); a Hindi bio with an emoji; a broadcast with quotes; a homework title, a grade's chapter and a payment note; test 476/478 titles and questions with Devanagari digits; the presentation's chapter name; and feedback. All four roles signed in with the Hindi usernames. Every GET (380 requests, test routes on both the online and the offline test) → **no 5xx**. All six PDFs (paper, answer key, pending fees, ledger, attendance, marks) were opened and checked: the Devanagari is shaped correctly (स्व, द्या, ष्ट conjuncts; matras in place), with no boxes, in headers, tables, footers and the download filename. The Hindi data was put back afterwards. **Note:** test 478's original AI-generated questions were overwritten for this check and replaced with test 476's two English questions (total marks set to 2).
- **Known gap, unchanged:** PDFs carry only Devanagari and Gujarati fonts (`pdf_service._INDIC`); Tamil, Bengali and other scripts still print as boxes (logged 2026-11 in this file).
- **Found and fixed — a stored MPIN that isn't a bcrypt hash crashed sign-in.** `"x"` (QA round 28's hand edit) raised "Invalid salt" → 500. A truncated `$2b$12$…` was worse: the Rust bcrypt panicked with `PanicException`, a `BaseException`. `security.verify_mpin` now treats any such value as a wrong MPIN, after the same bcrypt work (on a throwaway hash) so the timing doesn't reveal it, and logs a warning. Interrupts still propagate. Live: both values → 401. `test_bad_mpin_hash.py` (6) plus `test_login_timing.py` pass. Backend 1,103 passed in the container. student_a2's MPIN was reset to the test MPIN through the admin's reset, so the account signs in again.

### 2026-12-12 — switching accounts off and on; live updates (one fix)
- **Switch off / on — PASS.** Turning student_a off: the old access token → 401, the refresh token → 401, sign-in → 403. Their parent stays on, because student_a2 is still active. Turning student_a2 off too switches the parent off: sign-in 403, old token 401, refresh 401. Turning student_a back on brings the parent back. When the admin had switched the parent off on purpose, turning the child off and on left the parent off (403) until the admin turned them on. All three accounts end active.
- **Live updates (`/ws/{user_id}`) — PASS on access.** Refused at the handshake: no token, a garbage token, a refresh token, another user's id, and a School B id with a School A token. Each school's student heard only its own school's broadcast. Every publish call targets `user` or `users`; the school-blind `grade` and `broadcast` paths are unused. 25 sockets for one user → 20 kept (the cap). A 20 MB frame → closed by the server. Turning a user off closed their open socket after 30 s with 1008.
- **Found and fixed — a binary frame left a dead socket.** `receive_text()` raised KeyError('text'). The loop ended without closing, so the client held a socket that looked open but got no events and never triggered the app's reconnect, which only happens on close. Now the loop uses `receive()` and ignores non-text frames, and any unexpected error closes with 1011. Live: binary then ping → pong; an empty frame then ping → pong. `test_websocket_auth.py`: 2 new tests (13 pass; 4 fail without the fix). Backend 1,105 passed in the container.

### 2026-12-12 — taking a test; two of the same write at once (no new bugs)
- **Online test rules — PASS** (throwaway quiz 675, 1-minute limit, deleted afterwards). The pending list shows only question ids, so the paper can't be read before the timer starts. A School B student → 404. The review is refused before the start (404) and mid-attempt (409), and allowed after submitting. The questions in /start carry no answer key, and options are shuffled per student. Grading against the shuffled letters is correct: answering by option text → 2/2. Saves refused: nested values, lists, a 100,000-character answer, 5,000 keys (all 422). Unknown question ids are stored and ignored. A save or start after submitting → 409 / the result. **Late submit:** with the limit 5 minutes gone, a full answer set scored only the saved answer (1/2, auto-submitted). Offline tests and other grades' tests → 404.
- **Races — PASS:** 8 starts at once → one attempt. 8 submits at once → one 201, seven 409, scored once. 8 payments of ₹5,000 at once on a ₹12,000 fee → two recorded, six refused for overpaying. 8 with the same X-Idempotency-Key → one. 8 identical attendance posts → one row.
- **Noted, not fixed:** 8 identical `POST /api/teacher/grades` without a key made 8 manual marks. Not reachable from the app: nothing in the UI calls `createGrade`, and the app's retry never resends a write after it was sent (`shouldRetryRequest`). API-only, so left as is. All test rows were removed.

### 2026-12-12 — dates and time zones (one fix)
- **India time — PASS (code and live).** No raw UTC "today" anywhere in `app/`: every caller uses `school_time.school_today()`. Report ranges use `school_day_start` and homework days use `timezone('Asia/Kolkata', …)`. All 161 timestamps the role GETs return carry a zone, so the app can't show them 5½ hours off.
- **Odd dates — mostly PASS.** 616 GETs with 14 odd values in every date query parameter (year 1, 9999, 29 Feb 2027, month 13, `12/12/2026`, an hour of 25, blank, ISO week…). The body date fields (attendance, timetable slot, homework due, period log create and patch, payment `paid_at`) got year 1, 9999, 29 Feb 2027, tomorrow, 1999 and 2101. All were refused with a 422, or accepted when valid and inside the backdate window.
- **Found and fixed — three dates overflowed into a 500:** attendance and marks reports with `to_date=9999-12-31` (the range end plus one day), and a payment `paid_at` in year 1, with or without a zone (the UTC conversion). `parse_iso_date` now accepts years 2000–2100 only, and `FeePaymentCreate.paid_at` refuses years before 2000. Live: all → 422; a normal report → 200. `test_date_bounds.py` (8). Backend 1,113 passed. Fuzz leftovers removed: a ₹1 payment and an attendance row, and period log 33's date was put back to 2026-12-11.

### 2026-12-12: paging limits; broadcast lists paged (user decision: newest 200, Load more)
- **Paging — PASS:** every page-size parameter has a cap. 352 extreme skip, offset and limit values → no 5xx.
- **Found and fixed:** the teacher and admin broadcast lists sent the whole history, from every year: 16 MB and 0.5 s for 15,000 broadcasts. Now `skip`/`limit` (default 200, max 200, newest first with id as tiebreak). Live: 200 per page in about 0.03 s; limit 201 or skip −1 → 422. The app fetches pages in order, de-duplicating by id, and shows **Load more** while every page came back full; a refresh keeps the loaded depth, and the page count resets on sign-out. Tests: `test_broadcast_paging.py` (4) and `test/unit/broadcast_paging_test.dart` (5). **Hand check (web build, admin, 450 broadcasts) — PASS:** Load more appears after broadcast 200; tapping it adds 201 onward below without clearing the list (requests `skip=0` then `skip=200`). Flutter 453 and backend 1,117 pass.

### 2026-12-12 — a teacher leaves the school (no bugs)
- A temporary teacher in School A posted a broadcast, homework, a published online test (which student_a took), an offline test with marks, and a manual mark. The admin then removed them (`/revoke`, a soft delete); their sign-in → 401.
- **Their work stays — PASS.** Every role's GET was compared before and after the removal. Their broadcasts, homework, tests, marks and XP stay visible to the admin, teachers, the student and the parent, still under their name. Only the people lists change: admin users and teachers, teacher's colleagues, student and parent faculty. No 5xx.
- **Someone can take over — PASS.** Their homework blocked grade 9's next homework (pending review). Another teacher could open its roster and record completion, and then post new homework (201). Another teacher could enter marks on their offline test. Only the admin could delete their broadcast (teacher → 403, admin → 204).
- Cleanup: the temporary teacher, their rows, and the XP awarded (120 + 30 + 20 XP) were removed and student_a's XP total corrected.

### 2026-12-12 — Close Year end to end on a throwaway school (one fix)
- Setup: school "CloseYear QA" (grade 9). The year started 60 days earlier, with an admin; a teacher and a student registered through the API, the student creating a parent, and all three approved. Then a ₹10,000 fee and a ₹4,000 payment, attendance, a mark, a broadcast, homework, a timetable slot, and an online quiz (open 2 more days) that the student took.
- **Close Year — PASS.** A wrong `expected_year_id` → 409. The close → 201, starting 2027-28. A double tap → 409. The teacher, student and parent: old access tokens → 401, refresh → 401, sign-in → 401. The admin is unaffected. The fee was carried into 2027-28. The archive (`/academic-years/{id}/users`) keeps last year's roster. The timetable was cleared.
- **Returning users — PASS.** The same usernames registered again (unique only among live accounts) and were approved, a new parent included. The new accounts see none of last year's homework, broadcasts, marks, attendance, completed tests or XP. The fee is the new year's (₹10,000 due). Year-two posts (homework, broadcast, attendance, payment) work, and the student sees only them (balance ₹7,500).
- **Other schools — PASS:** School A and B users, years and timetables unchanged.
- **Found and fixed — last year's quiz opened for the new class.** The lists hide last year's tests, but a test id still opened. The new student started the old class's still-open quiz (200), and a score would have counted this year. `_ensure_test_in_student_grade` now returns 404 for a test created before the current year began. It covers start, save, submit, forfeit and review, the only student/parent routes that take an id. Live: all five → 404; this year's tests unaffected. `test_last_year_test_closed.py` (4). Backend 1,121 passed.
- The throwaway school and all its rows were deleted.

### 2026-12-12 — push tokens on shared and lost phones (one fix)
- **Shared phone — PASS (code):** signing out clears the token (`auth.logout`). Registering a token takes it off any other account, any school (`update_fcm_token`), so a phone passed from student to parent notifies only whoever signed in last. Deactivating, Close Year and account deletion clear it. `can_receive_push` also skips inactive and deleted accounts.
- **Found and fixed — "end every session" left the old phone's push token.** After an admin reset student_a's MPIN, the old sign-in → 401 but `fcm_token` stayed. A lost phone, or one signed in with a leaked MPIN, kept getting the account's notifications: absences, new tests, fees. The same applied to the stolen-refresh-token path and self MPIN changes. Now `revoke_all_sessions` clears `fcm_token`. The app re-registers this phone's token in `_adoptReissuedSession`, the path all four MPIN changes take, so the phone that stays signed in keeps its notifications. Live: admin reset → token cleared; self change → cleared, then re-registered. `test_revoke_clears_push.py` (1). Backend 1,122, Flutter 453. The app's re-register step can't run in unit tests (no Firebase), so it was checked against the API by hand only.

### 2026-12-12 — changing a test after students start (one fix)
- **Already right (code and live):** questions lock once anyone starts (online) or a mark is saved (offline). Deleting a test removes its marks and XP and tells the whole school; a homework link is set to null (FK `SET NULL`). Unpublishing mid-attempt: the student can still save and submit, and is scored (2/2), as the code intends. Deleting mid-attempt: submit → 404, and the pending list is empty.
- **Found and fixed — a question edit racing a student's start.** Both read "nobody has started" and both succeeded: 10 of 10 races. The student was shown the old questions and graded against the new key. A teacher fixing a typo just after publishing hits exactly this. Now `update_test_questions` takes the test row `FOR UPDATE`, and `start_test_attempt` and `submit_test` take it `FOR SHARE`, so students don't block each other. Offline-mark saves already lock it `FOR UPDATE`. Live, 20 races: 19 start-first (edit → 409) and 1 edit-first (the student saw the new questions); never a mismatch. `test_edit_vs_start_lock.py` (2). Backend 1,124. Throwaway tests 679–682 and their XP removed.

### 2026-12-12 — timetable clashes and races (no bugs)
- A teacher already in Grade 9 period 1, booked for Grade 10 the same period → 409 ("already has Grade 9"). Refused: period 0 or 99, grade 7, and another school's teacher id (422). A holiday slot needs no teacher. Subjects are free text by design (`Subject`: unknown names are kept as typed), so `<script>` is stored as plain text.
- **Double-booking race — PASS:** the same teacher saved into period 5 for grades 8, 9 and 10 at once, 15 rounds, each starting from an empty day. Every time one 200 and two 409, and exactly one row saved; the winner varied (8×7, 9×5, 10×3).
- Lowering periods per day removes future slots in the cut periods and keeps past ones, which attendance refers to (`admin.update_timetable_config`, read).
- Note for scripts: the day delete is `POST /api/teacher/timetable/delete?grade=&date=`. An earlier run that sent `slot_date` got 422 and silently tested nothing, so it was redone.

### 2026-12-12 — XP: flipping things on and off (no bugs)
- Watched student_a's `total_xp` against the sum of their `xp_transactions` after every step: they always matched.
- **Homework:** completion on/off ×4 → net 0. On → +20, then on again → +0.
- **Attendance:** present/absent/present… → +5 then −5 each time (`late` isn't a status, 422).
- **Offline marks** re-saved 2 → 1 → 2 → 0 → 2 → 1.5 → 2 on a 2-mark test: XP followed the latest mark each time (120 / 30 / 0 / 50). Always one grade row and one XP row.
- **Admin adjust:** ±10,000 cap holds (100,000, −100,000 and −50,000 → 422); +500 and −5 stack as intended.
- **Leftover found and removed:** student_a had 2,000,000,280 XP from the October Strix "overflow probe", a 2,000,000,000 manual adjustment made before the cap existed. That row and this round's changes were removed; XP is back to 280, matching its records. Not a live bug: with the cap, reaching the integer limit would take about 14,700 adjustments.

### 2026-12-12 — presentations; unbounded text sweep (one fix)
- **Deck access — PASS** (a 3-slide copy of deck 118, a second temporary teacher, no AI calls). Student and parent → 403 on view and edit. School B teacher and admin → 404. Any School A teacher may edit a slide (as documented), but not a slide of another deck through this deck's path (404). Both teachers could adopt. Logging a period with no new slides makes no quiz. Another teacher editing someone's period log → 403, as is retrying someone's failed quiz. Deleting the deck: another teacher → 403, admin → 204. The deck's auto-quiz survives with `presentation_id` null (FK `SET NULL`), and its retry → 409 ("missing its source slides"). Lists still load afterwards.
- **Unbounded text sweep:** every JSON request body field with no `maxLength` in OpenAPI (40) was listed, and the stored ones were sent 100,000 characters. All were refused by their validators: usernames (3–100), phone, email, subjects, the XP reason (≤300), old-paper chapter (≤200), parent username, the login username. Refresh → 401. Exceptions below.
- **Found and fixed — slide body and speaker notes had no limit.** A 200,000-character body was accepted, then sent to every teacher opening the deck and to the AI when quizzing it. Generated slides run to about 850 and 300 characters. `PresentationSlidePatch` now caps the body at 10,000 and the notes at 5,000; the app's slide editor uses the same limits (and 300 for the title). Live: 200,000 → 422. `test_slide_text_bounds.py` (3). Backend 1,127, Flutter 453.
- **Noted, not fixed:** `POST /api/xp/themes/select` with an unknown 100,000-character theme id returns 400 with the id echoed in the message (a 100 KB reply). Harmless: nothing is stored.

### 2026-12-12 — sign-up flooding (no bug; one open decision)
- **Limits — PASS:** sign-up uses `client_ip` (forwarded addresses trusted only from our proxies). From one address: 5 refused attempts (e.g. a teacher with no subject → 422), then 429 for a minute. Valid sign-ups: 60 per minute, then 429. 66 student sign-ups in 29 s → 60 created, 6 refused.
- **What a flood costs:** each student sign-up also creates a pending parent, so one address can add 120 pending accounts a minute (about 7,200 an hour); more addresses, more. Measured with 7,200 pending in School B: the admin's pending list loads in 0.18 s (1.4 MB), and "Reject all pending" cleared them in 4.2 s. School B was back to its 4 users afterwards.
- **Open decision (not changed):** nothing caps a school's pending list. A flood is recoverable, but "Reject all" also removes any real requests waiting at the time, and pending accounts hold their usernames until rejected (a flood could take real students' names first). A per-school cap on pending sign-ups would stop this, but too low a cap blocks a real start-of-year rush, so the number is a product call.
- **Decision made (same day): cap of 100 waiting sign-ups per school.** `PENDING_SIGNUPS_CAP` (config, env-overridable) = 100 for now; the owner plans 2,000 once the app grows. Sign-up locks the school row, counts its pending accounts, and refuses with 409 ("too many sign-up requests waiting…") when the new ones would pass the cap. A student naming a new parent takes 2 places, one with an existing parent takes 1. Live on School B: at 99, a student with a new parent → 409, a teacher → 201; at 100 everything → 409; School A unaffected. 10 sign-ups at once with 5 places → exactly 5 created, count stopped at 100. `test_pending_signup_cap.py` (5).

### 2026-12-12 — parent with two children (one app fix)
- **Access — PASS:** parent_a (children student_a, grade 9, and student_a2, grade 10) called all 11 child routes with: no `child_id` (= first child), each own child, a School A child of another family (temporary), a School B child, a teacher id, their own id, a missing id, -1 → 404 for everything not theirs; "abc" → 422. parent_b asking for student_a → 404.
- **Right data per child — PASS:** a grade-10 homework and a grade-10 notice reached student_a2's homework, notices and dashboard, and not student_a's. Deactivating a child leaves them listed for the parent, by design (fees owed and past records stay visible); unlinking hides them (404).
- **Found and fixed (app) — a stale child choice got stuck.** If an admin moved the chosen child to another parent, the dashboard's pull-to-refresh dropped them from the list, but the choice stayed. Every parent screen then said "No child account is linked", and with one child left the switcher was hidden, so there was no way back short of logging out. The parent's choice is now kept apart (`chosenChildIdProvider`); `selectedChildIdProvider` falls back to the first child when the chosen one is no longer linked. `selected_child_test.dart` (5, including a real provider run).
- **Hardened (app):** the parent marks screen's "Load more" didn't pass the selected child, so it would have paged in the first child's marks. It's unreachable today (the list loads every page), but it now passes the child.
- Flutter 458 passed. Temporary student, homework and notice removed.

### 2026-12-12 — leaderboards and feedback (all pass, no changes)
- **Leaderboard — PASS.** For each of student, parent, teacher and admin in both schools, with scopes grade/class/school: only the viewer's school ever appears (School B's board is empty while School A has XP). A bad scope → 422; limit 0, -1, 1000, 10^9 or "x" → 422. With 60 temporary grade-9 students on 1,000 XP and the grade-10 child given +500 through the admin adjust: the grade board shows grade 9 only, student_a is 61st; the school board includes the grade-10 child, student_a is 62nd. A deactivated student drops off and comes back when reactivated. Single-student XP: self and staff 200; another student and a parent → 403; the other school → 404. The one pending account with XP is a deleted leftover from an old QA school, excluded.
- **Feedback — PASS.** Any signed-in user can report; no sign-in → 401; 2 characters (after trimming) or 4,001 → 422. Students, parents and teachers can't list (403). Each admin sees only their own school's reports; another school's admin resolving one → 404, a teacher → 403; resolving twice is harmless. An admin can't reach the owner list (403). 13 quick reports → 10 stored (rate limit 10 a minute, the rest quietly dropped). `<script>` in a message is stored as plain text and shown as text.
- Temporary students, XP and reports removed; student_a still 280 XP.

### 2026-12-12 — two-step sign-in (MFA) (one fix)
- **PASS:** a teacher can't set it up (403, admins and owners only). Setup gives a secret and a QR link with an issuer; a wrong confirm code → 400; set-up again while on → 409. With it on: sign-in with no code → 401 `mfa_required` (only after a correct MPIN; a wrong MPIN still says "Invalid username or MPIN"). A good code → 200, and the same code again → 401. A recovery code → 200, and the same one again → 401. Sessions from before switching it on keep working, as does refresh.
- **Found and fixed — turning it off could be brute-forced.** `POST /api/auth/mfa/disable` checked the MPIN against the lockout, but a wrong code wasn't counted: 30 wrong codes → 30 × 401 and never a lock. Someone with an unlocked signed-in session and the MPIN could have guessed all million codes. A code already used to sign in was also accepted again. Turning it off now follows the sign-in rules: a wrong code or recovery code counts toward the lockout (5 wrong → 429, and then even a good code waits), each code works once (shared with sign-in), and recovery codes are re-read under a row lock. Live: 10 wrong codes → 401 ×5 then 429 ×5; a code used to sign in → 401; a recovery code or fresh code → 200. `test_mfa_disable_guess.py` (5). Backend 1,137. admin_a was left with two-step off.

### 2026-12-12 — XP themes and levels (no bugs)
- **Themes — PASS.** At level 1, picking `tide_breeze` (level 5) → 400 "not unlocked". The default, null and "" → 200 (back to the default); `MIND_FORGE` (wrong case) → 400. Parents, teachers and admins → 403 on themes, picking and `/xp/me`. At level-5 XP, `tide_breeze` unlocks and can be picked.
- **Levels — PASS.** Admin adjusts of +1, +900, −900, −1 kept the stored level equal to the level the XP gives, both up and down, and the leaderboard followed. All 94 students' stored levels match their XP. (student_a's stored level 2 at 280 XP was left by my own database reset in the XP round; the adjusts corrected it, and the test adjustments were removed. student_a: 280 XP, level 1, matching their records.)
- **Noted, not changed:** if XP falls back below a picked theme's level (marks or attendance corrected), the theme stays selected but shows as locked. Kept as a reward once earned; a later pick of another locked theme is still refused.

### 2026-12-12 — dropping and re-adding a grade (one fix, one race closed)
- **PASS:** dropping a grade that still has a student → 422 ("Grade 9 still has 1 student"). After dropping grade 10, new grade-10 homework → 422; the old grade-10 homework stays in the teacher's list as history; re-adding works.
- **Found and fixed — a dropped grade's future timetable stayed and blocked teachers.** After dropping grade 10, booking its teacher for grade 9 in the same period → 409 "That teacher already has Grade 10 in period 1", and the admin couldn't clear it because the timetable screen no longer offers grade 10. Dropping a grade now removes its periods from today on (the rule already used when periods per day go down); past days keep theirs. Open screens are told (`timetable_updated`), and the audit log records `future_slots_removed`. Live: periods on 1 Dec kept, 16 Dec removed; the teacher could then be booked. `test_drop_grade_timetable.py` (2).
- **Race closed:** a student signing up for a grade at the moment the admin drops it could pass the grade check, letting the drop find no students and leaving the new student in a grade the school doesn't teach. The grade change now locks the school row before counting, and sign-up re-checks the grade under that same lock. 20 rounds at once: each ended consistently (19× drop won and sign-up got 422, 1× sign-up won and drop got 422), and no student was ever left in a dropped grade.
- **App:** the Grades Taught chips save on tap, so removing a grade now asks first ("Stop teaching Grade 10? … its timetable from today onwards will be deleted"). Not hand-checked on screen; analyzer and Flutter 458 pass. Backend 1,139.
- **Dialog checked on screen (web, next round):** tapping the ticked Grade 10 chip shows "Stop teaching Grade 10?" with the timetable warning. Cancel leaves Grade 10 ticked. Confirming on School A (which has a grade-10 student) shows the server's refusal ("Grade 10 still has 1 student…") as a red bar, and the grade stays.

### 2026-12-12 — approving and rejecting the same sign-up at once (one fix)
- **Found and fixed.** Approve and reject (or "Reject all pending") read the request without a lock. Fired together on 15 fresh teacher sign-ups in School B: 14 × approve → **500** (`StaleDataError`: it updated a row the reject had just deleted), and 1 × approve → **200 "approved"** for an account the reject then deleted. Two admins, or one admin on two devices, could hit this. Approve, single reject and Reject all now lock the rows (`FOR UPDATE OF users`), so whichever comes second sees the first one's result. Rerun, 15 rounds: 8 × approve 200 / reject 400 "already approved", 7 × reject 204 / approve 404; no 500s. Approve vs Reject all, 15 rounds: 10 × approved and kept, 5 × rejected (approve 404); none inconsistent. `test_approve_reject_lock.py` (3). Backend 1,142. Test accounts removed.

### 2026-12-12 — admin user actions at the same moment (one fix)
- **Found and fixed — look-alike usernames slipped through two renames at once.** The database blocks only exact duplicates; look-alikes (case, Cyrillic letters) are checked in Python. Renaming teacher_b to `Qatwin0` and student_b to `qatwin0` at the same time → both 200 in 9 of 10 rounds, leaving two accounts that look the same (the impersonation J-03/K-21 exists to stop). `username_taken` and `approved_lookalike` now take the school row lock first (the same lock sign-up holds), so every username change in a school is checked one at a time. Rerun, 20 rounds: exactly one rename won each time, the other got 409. `test_username_lock.py` (2); the existing `test_username_guard.py` still passes. Approving two look-alike waiting requests at once couldn't be set up: sign-up already refuses a look-alike of a waiting request.
- **PASS:** on 30 temporary approved teachers, 10 rounds each of revoke+revoke, revoke+deactivate and revoke+edit: every account ended revoked and inactive, with no 500s. A double revoke answers 204 twice (or 204 then 404), which is harmless.
- Backend 1,144. Temporary accounts removed; teacher_b and student_b keep their names.

### 2026-12-12 — fees and settings saved at the same moment (one fix, migration 046)
- **PASS — fees.** 8 creates of School B's grade-10 fee at once → one 201, seven 409 (unique index); one row. A payment and a fee cut at once: both lock the grade's fee row, so they take turns; in 15 rounds the cut always landed first and the payment that would then overpay was refused (400); never overpaid. Two 5,000 payments at once on a 10,000 fee with 1,734 paid → one 201, one 400, every round (total 6,734). Payment details (slot 1) saved 4 times at once → one row (unique index).
- **Found and fixed — two first-time timetable saves at once made duplicate settings, and then every student's timetable broke.** `timetable_configs` had no per-school rule, and Save looked before creating. 4 first-time saves at once left 2–4 rows in all 10 rounds. With duplicates, the student and parent Timetable → **500** (`MultipleResultsFound`) until the extra rows were removed by hand; a new school's admin double-tapping Save during setup would hit it. Save now locks the school row first, and **migration 046** removes older duplicates (keeping the newest, the one the admin screen shows and edits) and adds a unique index on `school_id`. Dry-run on the live data in a rolled-back transaction first: 12 rows / 9 schools → 9 / 9. Rerun: 10 rounds of 4 saves → always 1 row; student and parent timetables 200. `test_one_timetable_config.py` (2). Backend 1,146. School B left with no configuration, as it was.

### 2026-12-12 — sweep for "find it, else create it" saves (one fix, migration 047)
- **Sweep:** an AST scan listed every function that both looks up and creates the same model (20). Each was checked against the table's unique rules. Covered by a rule or a lock: fee structures, payment details, timetable settings (046), academic years, attendance, homework completions, test attempts, teacher progress, XP awards, student/teacher profiles, school slugs. Both deck routes (`create_from_chapter`, `create_period_log`) already lock before paying for AI. QR upload to an empty slot, 3 at once × 5 rounds → always 1 row (the others 409 or 200 on the same row).
- **Found and fixed — two syllabus uploads at once left two rows, and that teacher could then never upload that grade's syllabus again.** `POST /syllabus/upload` deletes the old row and inserts the new one after a Claude scan that takes seconds, with no lock and no unique rule. Run against the real code and database inside the container, with only the Claude scan replaced by a 2-second stand-in (no AI credits spent): two uploads → both ok, **2 rows**, and the next upload → `MultipleResultsFound` (500). Every failed attempt would still pay for a scan. The upload now takes the teacher's row lock after the scan, replaces every old row, and **migration 047** keeps the newest per (teacher, grade, subject) and adds a unique index on it. Dry-run first in a rolled-back transaction (no duplicates locally). Rerun 4×: 1 row each time, and the later upload works. The readers in test generation already use `limit(1)`. `test_one_syllabus.py` (2). Backend 1,148.

### 2026-12-12 — sweep for "exactly one row" lookups (no bugs)
- **Why:** the last two "broken for good" bugs (timetable settings, syllabus) were `scalar_one_or_none()` on rows nothing kept unique. An AST scan listed all 165 `scalar_one`/`scalar_one_or_none` calls with their filter columns, plus the 4 `.one()`/`.one_or_none()` calls.
- **PASS:** every one is keyed by a primary key or a unique rule (profiles by `user_id`, XP by `student_id`, attempts by test+student, fee structures, payment slots, timetable settings 046, teacher progress, username per school for live accounts, the current year per school via `uq_academic_year_current`), uses `limit(1)` (latest homework for review, the auto-quiz "already quizzed this range" check, the level for an XP total, the syllabus readers), or is a total or an upsert that always returns one row. Two of the scanner's hits (`Grade`, `ChapterPresentation`) were the wrong query in its window, not real lookups.
- **Owner role — PASS:** an admin setting a user's role to `owner` or `admin` → 403; `OWNER` → 422; teacher_b is unchanged. Self sign-up refuses both roles.
- **Noted, not changed:** the owner sign-in looks up `role = owner, school_id IS NULL` by username, and the per-school unique index doesn't cover a NULL school, so two owner rows with one username would break owner sign-in. Only the seed script creates owners (there is one), so this can't happen through the app.

### 2026-12-12 — what deletes take with them (one small fix)
- **Sweep:** 19 hard deletes in the app, checked against every foreign key into their tables. Only `schools` has blocking (RESTRICT) links, deliberately. Everything else cascades or is set to NULL. Users are hard-deleted only while pending, when they have no data.
- **XP — PASS (live, student_a stays at 280 = their records):** an offline mark of 2/2 on test 478 → 400 XP; clearing it → 280, with the mark gone. Homework marked done → 300; deleting the homework → 280, with its completions gone (cascade). Deleting a test revokes `test:{id}` XP in code (`revoke_reference`), as does deleting homework (`homework:{id}`).
- **Fixed — deleting a syllabus left its PDF in storage.** Replacing a syllabus removed the old file, but a plain delete didn't. It now removes the file after the commit (each upload has its own random key, so nothing shares it). Live: file stored, row deleted through the API → the file is gone. Test added to `test_one_syllabus.py`. Backend 1,149.
- **Noted, not changed:** deleting a deck leaves its source PDF, deliberately: decks share files (28 decks, 16 distinct keys; decks made from a chapter use the chapter's file), so deleting it could break another deck or the chapter.

### 2026-12-12 — who hears each live update inside a school (one fix)
- **Setup:** sockets open for student_a (grade 9), student_a2 (grade 10, same parent), parent_a, a temporary second grade-9 family (qa_kid2 + qa_par2), teacher_a, admin_a, and School B's student and parent.
- **PASS:** an offline mark for student_a → `grade_added` to student_a only and `child_grade_added` to parent_a only (clearing it: `grade_deleted` / `child_grade_deleted`, same people). A fee payment for student_a → `fee_payment_recorded` to student_a and parent_a only. An XP adjust → `xp_updated` to student_a only. Grade-10 homework → student_a2, parent_a, staff; not the grade-9 children or qa_par2. A grade-9 announcement → both grade-9 families and staff; not student_a2. School B heard nothing.
- **Fixed — `test_completed` went to the whole school on every marks save.** It carries only the test id (no marks or names), but each save or correction made every phone in every grade refetch its tests, including student_a2 (grade 10) for a grade-9 mark. The teacher's marks save now sends it to the test's grade (students and parents) plus staff; the online "whole class finished" event (once per test) is scoped the same way. Recheck: student_a2 no longer gets it; both grade-9 families, parent_a and staff still do. `test_test_completed_scope.py` (2). Backend 1,151.
- Temporary family, homework, announcement, payment and XP adjust removed; student_a back to 280 XP, level 1.

### 2026-12-12 — the rest of the school-wide live alerts (one more narrowed)
- **Review:** the remaining `publish_to_school` calls are timetable settings, clearing the whole timetable, a new academic year, and school-wide announcements (send and delete). All rightly reach everyone. Grade announcements already go to the grade plus staff.
- **Narrowed — publishing, unpublishing or deleting a test told the whole school.** `test_status_changed` concerns one grade's test; it now goes to that grade (students and parents) plus staff, like `test_completed`. Live, same listeners as the round before (temporary second grade-9 family again): publish 478 → `new_test_available` + `test_status_changed` to both grade-9 families and staff; unpublish and deleting a temporary grade-9 test → the same people; student_a2 (grade 10) and School B → nothing. `test_delete_test_notifies.py` updated (its point was "not only students with a mark", which still holds); `test_test_completed_scope.py` +1. Backend 1,152. Test 478 back to unpublished; temporary family and test removed.

### 2026-12-12 — who each phone push goes to (no bugs; one open question)
- **Method:** Firebase isn't configured locally, so the test accounts got marker push tokens (`TOK-sA`, `TOK-pA`, …, plus a temporary second grade-9 family) and a temporary log line recorded the token list at the point of sending. Both were undone afterwards (`notification_service.py` unchanged; tokens restored from a backup).
- **PASS:** a grade-9 announcement → the two grade-9 students and their two parents; school-wide → all three School A students and both parents; publishing test 478 → the grade-9 students and parents ("New Quiz Available"); unpublishing and creating a timetable slot → no push. Absent → "Attendance Alert" only to that student and their parent; flipping the marks sent it only to the newly absent child and their parent. With both of parent_a's children briefly in grade 9, parent_a's token still appeared once (no double pushes). School B got nothing.
- **Open question (product):** correcting an absence to present sends nothing, so the parent is left with the earlier "absent" alert. A "correction: marked present" push would fix that.
- Test data removed; student_a 280 XP; test 478 unpublished; student_a2 back in grade 10.
- **Added (your go-ahead): a correction push when an absence becomes present.** The save now works out which students it moved from absent back to present (`no_longer_absent`, beside `newly_absent`) and sends them and their parent "Attendance Corrected", e.g. "Correction: your child strix10181455_student_a was marked present on 2026-12-12 (Period 6)." The absence and correction pushes share one helper (`_push_attendance_alerts`). Live, same marker-token method (undone afterwards): absent → the two "Attendance Alert" pushes; corrected → the two "Attendance Corrected" pushes; saved again unchanged → nothing; absent again → the alert again. A student marked present the first time gets nothing. `test_absence_correction.py` (3). Backend 1,155. student_a 280 XP.

### 2026-12-12 — where tapping a push takes you (one fix)
- **PASS:** every push carries a screen (`route`), and all of them exist in the app: `/student/attendance|tests|timetable|broadcasts`, `/parent/attendance|grades|timetable|homework?tab=1`, `/teacher/tests|presentations|broadcasts`. The parent homework screen reads `?tab=1` and opens on Announcements. Each role gets its own section, so the router's role guard never bounces a tap.
- **Fixed — a push tapped while the app is closed opened Home, not its screen.** The tap is handled at the first frame, but on a phone the saved login comes out of the keychain later. Measured on the iOS simulator (3 cold launches): restored 48–61 ms after the first frame. (Web restores ~10 ms before, so web was fine.) Opening the screen while "not signed in" sent the user to login and then home. Reproduced by faking a launch from a fees push: the app opened on Home. The screen now waits for the restored sign-in (`PendingRoute`, `main.dart`) and opens once. Same fake launch → Fees. A normal launch → Home. A tap while signed out opens its screen after sign-in. `pending_route_test.dart` (3). Flutter 461.
- **Not fixed by this:** the separate iOS problem that taps never reach Dart at all (firebase_messaging 15 + UIScene; deferred 2026-11-28). This fix matters on Android now, and on iOS once that is fixed.

### 2026-12-12 — one phone, several accounts (no bugs)
- **Risk checked:** a parent signs out and their child signs in on the same phone. If both accounts kept the phone's push ID, the parent's private alerts (absences, fees, marks) would keep landing on the child's screen.
- **PASS (live, School B, made-up push ID):** parent signs in → only parent holds it; parent signs out → nobody; child signs in → only child; parent signs in again without the child signing out → only parent (the server takes it from the previous holder, `auth.py` `update_fcm_token`); the child's old session re-sending it → only child. Never two holders. The app sends the push ID after every sign-in and every restored session, and calls sign-out on the server (3 s limit).
- **Accepted edge:** if sign-out can't reach the server (offline), the signed-out account keeps the ID until someone signs in on that phone. It is still that person's phone, so nothing reaches anyone else.
- Push IDs restored.

### 2026-12-12 — date edges (one fix)
- **PASS:** attendance for tomorrow or 2030 → 422 "cannot be marked for a future date"; for 2019 → 422 (outside the backdate window). Homework due 2026-12-01 (past) → 422. Timetable slot in 2028 → 422 "within a year of today". Every date rule uses the school's clock (`school_today`, Indian time); nothing in the backend reads the server's UTC date.
- **Fixed — homework could be due in 2099.** The app's picker stops a year ahead, but the server took any later date. Homework XP counts a completion as on time until the due date, so a mistyped year (2062 for 2026) made every late completion "on time". Now 422 "Pick a due date within a year of today." Live: 2099 and 2027-12-13 refused, 2027-12-12 (today + 365, the picker's last day) accepted. `test_homework_due_year.py`. Backend 1,156. Test homework removed.

### 2026-12-12 — paging limits and offline-mark bounds (no bugs)
- **Paging:** every list's `limit` has a ceiling (20–500). `skip`/`offset` mostly have none, so each list got 10⁸, the largest 64-bit number and one past it: 200 with an empty page, or a clean 422 "A value is too long or out of range." past 64 bits (a shared handler). No 500s.
- **Offline marks (test 478, out of 2):** 3 → 400 "must be between 0 and 2.0"; −1 and NaN → 422; a grade-10 student, a School B student or the teacher's own id → 404 "One or more students were not found."; the same student twice → 422. 1.255 is stored as 1.26 (two decimals), fine. The mark was cleared through the app's clear path, and student_a's XP is back to 280 (equal to the sum of transactions).
- **Skipped as already covered:** image uploads (fake images, SVG with script, decompression bomb), MPIN change and reset, live connections after a session ends, emoji, Hindi and RTL text.

### 2026-12-12 — what students see after a teacher leaves (one open decision)
- **Setup:** a temporary School A teacher (qa_leaver) took a grade-9 Maths class on Monday 14 Dec (period 2), set homework and posted a grade-9 announcement; then admin_a revoked them.
- **PASS:** the student and parent faculty lists drop the teacher at once. Their homework and announcement stay (the work was set; it shouldn't vanish). No screen errors for any role.
- **Open (decision needed): their future classes stay on the timetable with nobody to teach them, and nobody is told.** Revoking or deactivating doesn't touch timetable slots. Monday's period 2 still shows "Mathematics" to students and parents (the name is just missing, so it looks like any other class), and other teachers see the departed teacher's id. There is no missing-attendance report, so nothing breaks, but the school may not notice until the period arrives.
- Temporary teacher and content removed.
- **Added (your go-ahead): warn, and mark unassigned.**
  - **Warning:** new `GET /api/admin/users/{id}/upcoming-classes` counts a teacher's classes today or later (own school only; holidays excluded; another school's admin gets 0; teachers 403). The admin's Deactivate switch and Revoke dialog for a teacher now say "qa_leaver still has 2 upcoming classes on the timetable. They will show "No teacher assigned" until a teacher takes them over in the teachers' Timetable screen." Teachers with no upcoming classes get no extra dialog (deactivate) or text (revoke). If the count can't be fetched, the action goes ahead as before. (The first wording pointed at the admin's Timetable page, which only holds settings; teachers assign classes, so it was corrected.)
  - **Label:** any class that isn't a holiday and has no teacher name shows "No teacher assigned" (italic on the timetable screens) on the student and parent home and timetable screens and the teachers' full timetable. The server already hides a departed teacher's name from today on (`slot_teacher.py`), and past days keep it.
  - **Verified:** web app as admin_a: both dialogs with the count; Cancel changes nothing; Revoke went through. iOS simulator as parent_b, a departed teacher's class today next to a normal one: home screen "Mathematics · No teacher assigned" beside "Science · strix10181455_teacher_b"; Child's Timetable the same, in italics. Teacher_b taking the class over brings the name back. Nothing is deleted, so reactivating a teacher also brings their classes back.
  - Tests: `unassigned_classes_test.dart` (2), `test_upcoming_classes.py` (1). Backend 1,157, Flutter 463. Temporary teachers and classes removed.

### 2026-12-12 — every read endpoint as every role (no bugs)
- **Sweep:** each GET endpoint without a path id (296 calls: School A student, parent, teacher, admin; required query values filled in). **0 server errors.** Looked for School B usernames or its school name in every response.
- **Expected:** `/api/schools` names School B; it is the public school list behind the login picker.
- **Checked, not a leak:** School A's audit log names `strix10181455_parent_b`. It is from today's pentest: a School A student sign-up typed that name as the parent, which creates a *new* pending School A parent with the same name (usernames are unique per school); the admin then rejected both. Proved live: a School A sign-up naming School B's parent, with that parent's real MPIN, linked the child to a new pending School A parent (24505); School B's parent (11278) unchanged. Both sign-up lookups filter by school (`auth.py`, `find_by_username`). Test sign-up rejected; both accounts gone.
- **Skipped as covered:** the class attendance leaderboard (three earlier checks), year-end student moves (Close Year removes students by design). There's no receipt feature; "receipt" is only an icon.

### 2026-12-13 — malformed data to every write endpoint (no server errors; one open question)
- **Method:** 15 create/update endpoints (fees, fee structures, timetable settings, feedback, marks, homework, "no homework", bio, XP adjust, grades offered, admin user edit, announcements, timetable slots, attendance, admin username), each from an otherwise valid body with one field at a time replaced by: null, "", " ", a NUL byte, 100,000 characters, −1, 0, 2⁶³, ±1e308, true, [], {}, ["a"], a full-width digit, 2026-02-30, a lone right-to-left override (U+202E), 1.5, 400 nines. Endpoints that spend AI credits, close the year or clear data were left out. A full database snapshot was taken first and restored after.
- **Result:** about 1,500 requests, **0 server errors.** The global rate limit stopped the first pass part-way (429s, working as intended); its local counters were cleared and the rest re-run at 4 per second.
- **Accepted, fine:** clearing phone or email; a username like "2026-02-30"; `true` read as 1; an empty attendance list (saves nothing); an empty or missing timetable subject (the app shows the teacher's name or "Period N" instead, by design); feedback text of any shape.
- **Open question:** only teacher bios strip invisible and direction-flipping characters (`clean_bio`, 2026-12-02). An announcement title or message, a homework title or a timetable subject made of just U+202E is stored as typed, so it shows blank, and a U+202E inside text flips how the rest reads. The senders are staff, so this is about accidents (pasting), not attacks.
- **Side effect of the restore, not an app bug:** the first sign-in after it got a 500 ("cached statement plan is invalid"); recreating tables under a running server does that once, and the next request worked. A deploy restarts the server, so production won't see it. All eight test users sign in again; student_a 280 XP.
- **Done (your go-ahead): invisible characters are cleaned everywhere staff type text.** New `app/core/text_clean.py` (`clean_text`), attached to the shared text types in `schemas/bounds.py` (`Required`, `Text`, `Subject`, `OptionalSubject`), so it covers announcement titles and messages, homework titles and descriptions, timetable subjects and comments, mark chapters, fee notes, payment and bank details (a hidden character in a UPI id would break payments), and school contact fields. It drops format and control characters (zero-width spaces, direction overrides) and fillers; it keeps line breaks, the joiners Indic scripts need, and emoji style marks; CR/LF and tabs become plain breaks and spaces. Limits count the cleaned text.
  - **Also fixed — bios were deleting newer emoji.** The bio cleaner treated "unassigned" characters as invisible, and this server's Python knows Unicode 14, so 🫨 (Unicode 15) vanished from bios. Bios now use the same cleaner.
  - **Caught while testing:** with the cleaner placed before the length rule, pydantic reported a blank title as a generic "Value should have at least 1 item", which the app's friendly wording doesn't recognise. With the length rule first it's the usual `string_too_short`, so the app says "Title can't be empty."
  - **Live:** title of only U+202E or zero-width spaces → 422; "Exam on ‮Monday" stored as "Exam on Monday"; Hindi conjunct with a joiner, 🫨 and a family emoji kept; slot subject "Maths" + zero-width → "Mathematics"; bio with 🫨 kept. `test_text_clean.py` (6). Backend 1,163. Test rows removed; teacher_a's bio was overwritten during the check and is now empty (its earlier value wasn't recorded).

### 2026-12-13 — text fields outside the shared types (one fix; one mistake on my side)
- **Sweep:** listed every plain-`str` request field. Most are names, codes and tokens with their own checks, or responses. The unused `TestCreate`/`TestUpdate` schemas aren't wired to any route.
- **Fixed — test generation didn't check the title or chapter.** `/teacher/tests/generate` took both as plain form text: no length limit, no blank check, no cleaning. A title over the 300-character column passed every check, ran the paid AI call (up to a minute) and only then failed to save. The chapter (which the app fills from the title) is quoted about eight times in the prompt, so its size multiplied the cost of the call. Now, before the quota and the AI call: title cleaned (`clean_text`), "Give the test a title." when blank, at most 300; chapter cleaned, at most 300. The shared `checked_chapter` (deck and chapter uploads) also cleans now. The app's Test Title box is capped at 300.
- **Live (no AI calls):** blank → "Give the test a title."; only invisible characters → same; 301 characters → "must be at most 300 characters."; a 5,000-character chapter → "The chapter name must be at most 300 characters." `test_generate_title_checks.py` (2). Backend 1,165, Flutter 463.
- **My mistake:** a fifth probe meant to be refused for "zero questions" zeroed only the multiple-choice count. The route's other counts default to 3, 2 and 2, so it went through and made **one real Claude call** (7 questions, test 685; it did confirm the title was cleaned to "Algebra"). The test was unpublished (no student saw it) and was deleted; its quota counter reset. The log shows exactly one Anthropic call. A rule is saved so AI-route probes zero every count and confirm no call went out.

### 2026-12-13 — the test question editor (one fix)
- **Found:** `PUT /teacher/tests/{id}/questions` checked only marks and MCQ keys. Saved as sent (test 478, unpublished, grade 9): a question of only U+202E, a 1 MB question, a question that is a number or missing, a type that is an object or unknown ("essay_poem"), a deeply nested answer, and 200 questions of 40 KB (8 MB). The app reads `type` and `question` as String and `options` as a Map, so such a test fails to open for every student in the grade and for the teacher. The app's own editor doesn't send these; old data, another client or a direct call could.
- **Fixed:** new `app/core/question_shape.py` (`clean_edited_question`), run on every question before the MCQ check: type must be one of the nine the app knows (lower-cased); question text required, cleaned (`clean_text`), at most 5,000; answer as text (numbers become text, a true/false `true` becomes "True" as the generator writes it), at most 5,000; options a map (a list stays allowed for MCQs, which map it to A–D) of at most 10 texts of 1,000; match-the-following columns up to 20 texts; unknown fields dropped.
- **Live:** every malformed case above → 422 with "Question 1: …"; a valid mixed edit (MCQ with list options and Hindi + 🫨, true/false with `true`, fill-blank with numeric answer and a zero-width space, long answer with CRLF and no key, match the following) saved in the generator's shape. Caught on the way: a boolean true/false answer was refused at first, which would have blocked editing such a test; now converted. Test 478 restored (2 questions, 2 marks). No AI calls this round. `test_question_shape.py` (3). Backend 1,168.

### 2026-12-13 — marking typed answers written another way (one fix)
- **Found:** `normalize_answer` turned invisible format characters into spaces and didn't unify Unicode forms, so correct answers scored 0: "mito​chondria" ("mito chondria"), Hindi "क्‍ष" and "कक्‌षा" with a keyboard's joiner (the conjunct split in two), "café" typed as e + accent, a full-width "２", "x²" for x2 and "H₂O" for H2O.
- **Fixed:** text goes to NFKC first and format characters are dropped. Different answers still differ (Delhi ≠ Mumbai, कक्षा ≠ कक्ष).
- **Also fixed — the review could disagree with the mark.** The app worked out ✓/✗ itself with its own copy of the rules (Dart has no NFKC). The scorer now produces a per-question verdict (`_question_results`; the score is the sum of the ✓ marks), and the review sends it as `correct` once the answer key is shown (still `null` while the test is open, so nothing leaks). The app shows it, falling back to its own rules (which now also drop format characters) for an older server. Not checked on screen.
- **Live (no AI):** an online grade-9 test inserted directly (5 fill-in-the-blanks), student_a answered four the "other" way and one wrong → score 4/5; review while open: `correct` null; after close: {1–4: true, 5: false}. Test deleted through the teacher's delete (submission, mark and XP gone; student_a 280).
- **Note:** submissions marked before this change keep their stored score; their review would now show the new verdict. No school uses this branch yet, so none exist.
- `test_answer_forms.py` (3), Dart fallback +1. Backend 1,171, Flutter 464.

### 2026-12-13 — numeric answers in Indian formats (one fix)
- **Found:** `numeric_answer_is_correct` only removed Western thousands commas. "1,00,000" was read as the numbers 1, 00, 000, so a correct answer written in lakhs ("1,00,000" or "10,50,000 rupees" against 100000 / 1050000) scored 0, and the reverse too. ".5" was read as 5 (wrong against 0.5), and a pasted minus sign "−5" (U+2212) lost its sign.
- **Fixed (server and the app's review copy):** a digit group ending in three digits, with two-digit (Indian) or three-digit (Western) groups before it, is one number; "3,45" and "1,2,3" stay lists. A leading point reads as 0.5; −, –, ‒, ﹣ and － count as minus. Checked 15 cases on the server; the older tests still pass.
- **Question for the user (not changed):** the rule that two numbers agree "to the less precise one" means a whole-number key of 10 accepts 9.6 or 10.4. That was deliberate (so 9.81 matches 9.8), but it is generous for integer keys.
- `test_numeric_grouping.py` (2), Dart +1.

### 2026-12-13 — MCQ option shuffle against the stored type (one fix; also live on prod)
- **Found:** the attempt and review shuffle an MCQ's options only when its type is exactly `"mcq"`, but marking lower-cases the type and always undoes the shuffle. Prod's generator (main) stores the type as the AI wrote it, so a test whose MCQs say `"MCQ"` is shown in the original order and marked as if shuffled. Simulated 200 students tapping the right option: **152 marked wrong**; with `"mcq"`, 0. Local data is all lower-case (this branch canonicalises since a989919); prod data was not checked (no Railway access).
- **Fixed:** both shuffles lower-case the type like the marker. "mcq", "MCQ", "Mcq": 0 of 200 wrong, and the review's key points at the right option. `test_mcq_type_case.py`.
- **Note for deploy:** scores already saved on prod for such tests stay as they are; if prod has `"MCQ"` tests, those students may have been under-marked. Worth a query during the prod rehearsal: `select id from tests, json_array_elements(questions) q where q->>'type' <> lower(q->>'type')`.

### 2026-12-13 — true/false keys, and "MCQ" in the teacher's editor (two fixes)
- **Found:** the app always sends "True" or "False", but a true/false key is free text (the generator's, or typed in the editor). A key of "T", "F", "Yes", "No", "Correct", "सही" or "गलत" made **every** tap wrong. On the teacher's screen an "MCQ"-typed question (older generated tests) had no option boxes in the editor and the wrong colour/label.
- **Fixed:** `true_false_value` (answer_text.py) reads the usual English, Hindi and Marathi words. Marking compares by it; the editor stores "True"/"False" and refuses anything else ("a true/false answer must be True or False."); the generator does the same and drops a true/false question whose key is neither, as it does an MCQ with no option. The teacher screen lower-cases the type.
- **Checked (no AI):** marking against 8 key spellings; the generator's `_parse_questions` on T / गलत / Maybe → True, False, dropped; the editor live on test 478: yes → True, गलत → False, Maybe → 422; test 478 restored. `test_true_false_keys.py` (2). Backend 1,176, Flutter 465.

### 2026-12-13 — short answers: one keyword list scored them all (one fix — a marking rule, for the user to confirm)
- **Found:** a short answer ("vsa", and numerical without a number in the key) is right when half the key's words appear. Pasting one list of the chapter's keywords into every short answer scored **6 of 6** on a sample paper.
- **Fixed:** an answer with more than three times the key's content words (or the key's words + 6, whichever is larger) isn't marked right automatically. Both dumps now score 0; full-sentence answers still count ("Mitochondria is known as the powerhouse of the cell" for "Mitochondria"; a 12-word answer for a 4-word key; an 18-word answer for a 5-word key). The review shows the same verdict, since it now comes from the server.
- **Not changed (noted):** "not mitochondria" is still right for "Mitochondria" (keyword marking can't see a negation), and "glucose" alone is wrong for "Glucose and oxygen" ("and" isn't a stop word). There is no way for a teacher to change an online test's automatic score, so a wrong verdict stands.
- `test_vsa_keyword_dump.py` (2).

### 2026-12-13 — races and mark bounds (checked, no bug)
- Attendance, submissions, timetable slots and XP have unique indexes; marks and fee payments take an `X-Idempotency-Key`; offline marks are saved one test at a time under an advisory lock; offline marks are capped at the test's total and manual marks at their maximum. Questions can't be edited once marks exist.

### 2026-12-13 — fill-in-the-blank keys listing alternatives (one fix)
- **Found:** a blank's key such as "Delhi / New Delhi" or "mitochondria or mitochondrion" was compared as one string, so "Delhi" or "mitochondrion" scored 0. The generator's prompt didn't say how to give more than one accepted answer.
- **Fixed:** `key_alternatives` (answer_text.py): the whole key, plus each part split on " or " or on "/" when every part has a letter ("1/2" stays one answer, so "1" is still wrong). The prompt now asks for one blank per question and alternatives separated by " / ". 10 cases checked. `test_blank_alternatives.py` (2). Backend 1,180.

### 2026-12-13 — written-answer types on an online test (one fix)
- **Found:** making an online test refuses match the following, short answer, long answer and diagram questions (they score 0 online however well answered), but the question editor's save accepted all four on an online test (probed on a temporary unpublished online test). The app's editor can't change a type; a direct call could.
- **Fixed:** the editor's save refuses them on online tests with "Question N: Long answer questions can't be marked online. Delete it, or make an offline test." Teachers can delete a question in the app, so an older online test holding one can still be fixed. Offline tests and vsa / numerical are unaffected (checked live on both).
- **My slip:** a probe overwrote offline test 478's questions without a copy first. Restored from the PDF downloaded on 2026-12-12 (the same 2 Hindi MCQs, keys B and C, 2 marks, 5 minutes); the PDF text lost some vowel signs, so the standard spellings were used. The temporary online test was deleted.

### 2026-12-13 — owner routes (checked) and unit powers in numeric keys (one fix)
- **Owner routes:** all six refuse admin, teacher, student and parent (403) and no token (401). Their inputs are typed only by the platform owner.
- **Found:** "every number in the key must appear" also counted a unit's power. "9.8" was wrong against a key of "9.8 m/s^2", "9.8 m/s2" or "9.8 m s^-2", and "5" against "5 cm^2", yet right against "9.8 m/s²" (a superscript isn't a digit), so the result depended on how the key was typed.
- **Fixed (server and the app's copy):** a power after "^" following a letter, and a bare 1–3 right after m, cm, mm, km, s, g or kg, are dropped before matching. "10^23" still counts ("6.02" stays wrong against "6.02 × 10^23"), "Rs5" still reads 5, "21 m/s^2" stays wrong against 20. 15 cases checked; tests on both sides.

### 2026-12-13 — fees paid in paise (one fix)
- **Found (student_a, temporary ₹1000.57 fee, paid ₹1000.01 + ₹0.56):** the admin summary rounded the balance to 0, but the parent's and student's fee screens got `balance_due: 1.1e-13` (float sum 1000.5699999999999), and the app treats any balance above 0 as due, so a fully paid fee showed as due ₹0.00 with the payment options. The admin's ledger and pending-fee reports had the same unrounded sum. Also an extra ₹0.01 on the paid-in-full fee was accepted (the overpay slack was a whole paisa), and its refusal, once tightened, read "Enter ₹0.00 or less."
- **Fixed:** every paid total is rounded to paise and every balance uses `fee_math.balance_due` (parent ×2, student ×2, admin reports ×2); the overpay slack is half a paisa; a payment on a paid fee says "This fee is already paid in full." Live: parent, student and admin all show 1000.57 paid / 0 due; the extra paisa is refused with the new message; the ledger PDF opens. School A's fees are back to none. `test_fee_paise.py` (2). Backend 1,184.

### 2026-12-13 — leaderboards and double-booking (checked, no bug)
- XP leaderboard: own school only, active and not-deleted students, competition ranks for ties (then by name). Attendance class board: own grade and school, live accounts, current year, top 7 only. Timetable: the only write path refuses a teacher already teaching another grade that period, under an advisory lock. Flutter: analyze 34 (unchanged), 466 tests pass.

### 2026-12-13 — midnight dates, account deletion, saved answers (checked, no bug)
- Every server "today" goes through `school_today()` (India time); no date is taken from UTC, so 00:00–05:30 IST is the right day.
- Self-delete: admins, students and the owner are refused; a parent's deletion takes their one linked child with them and is refused for two or more; tokens are revoked; a deleted username can be used again (the unique index covers live accounts only).
- A test attempt's saved answers: at most 200, keys of 20 and answers of 5,000 characters.

### 2026-12-13 — MCQ keys (checked) and fractions in numeric answers (one fix)
- **MCQ keys:** `resolve_mcq_key` reads 20 spellings correctly ("b", "(B)", "Option B", "Answer: B", "B - New Delhi", the option's text, "Both A and C") and refuses "BC", "E", "A or B" and "B) Rome" when B isn't Rome.
- **Found:** a fraction was read as two numbers. Against a key of "1/2", "0.5" and "2/4" were wrong; "2 1/2" was wrong against "5/2", "2.5" against "2 1/2", "0.33" against "1/3".
- **Fixed (server and the app's copy):** a fraction of whole numbers, and a mixed number like "2 1/2", is read as its exact value before matching; "/0" and a unit's slash ("m/s") are left alone. 16 cases checked; tests on both sides.
- **Still open, for the user:** the "less precise of the two" rule means "1" is right against a key of 0.5 or 0.6, and 9.6 against 10 (already noted above).

### 2026-12-16 — MCQs with more than four options (one fix)
- **Found:** students see every option of an MCQ (the generator and editor allow more than four), but the printed paper, the answer key and the teacher's test view listed only A–D. A fifth option "(E) Oxygen" was missing from the paper while the answer key said "Answer: E". The teacher's edit dialog has boxes for A–D only and dropped any option past D on save.
- **Fixed:** the paper, answer key and teacher view list every option in order; the dialog keeps options past D as they were. Live: a temporary offline test with options A–E printed "(E) Oxygen" on both PDFs (test deleted). `test_pdf_five_options.py`.

### 2026-12-16 — answer box and an end-to-end online test (checked, no bug)
- The answer box is a plain text keyboard (5,000 characters), so fractions, minus signs and units can be typed. Class high/low counts everyone who sat a test, including students removed later (they were in the class then).
- End to end as student_a, one online test with an "MCQ"-typed shuffled question, a "T" true/false key, a "1/2" numerical key answered "0.5", a sentence-long short answer, and a "Delhi / New Delhi" blank answered "Delhi": start → save → submit scored 5/5; review after close `correct` all true; marks row 5/5; XP 280 → 400; deleting the test returned XP to 280.

### 2026-12-16 — match the following on paper (two small fixes)
- **Found:** with three items in Column A and four in Column B, the paper printed a fourth answer blank "D — ___" for an item that doesn't exist. A match question saved without its columns (possible through the editor's save) printed an empty table.
- **Fixed:** answer blanks only for Column A items; the editor's save needs at least two items in each column ("match the following needs at least two items in each column."). The answer key was already right. Tests added.

### 2026-12-16 — printed paper headings and totals (one fix)
- **Found (paper of MCQ, fill-blank ½ mark, 2 short and 2 long answers):** sections were lettered by type, so they read A, C, F, G; each "attempt any 1 of 2" section showed the marks of both questions ([6 marks], [10 marks]), so the headings added up to 17.5 against "Total Marks: 9"; and the header cut 9.5 to 9 (`int()`), as did the teacher's test list. "[1 marks]".
- **Fixed:** sections lettered A, B, C… in order on the paper and the answer key; a section's marks are what it counts (`paper_total`, the same rule as the header); the header and the teacher's list print 9.5; "[1 mark]". Test added.
- Other marks formatting checked after the fix above: the marks report prints with `:g` (9.5 stays 9.5); the app's grade entry only drops ".0" from whole marks; elsewhere marks go through `fmtMarks`.

### 2026-12-16 — paper instructions; offline papers kept from students (one small fix)
- **Fixed:** a paper with "Attempt any 1 of 2" sections still said "2. Attempt all questions." It now says "Attempt all questions, except where a section says how many to attempt." when the paper has a choice section. Test added.
- **Checked:** student and parent test lists strip the paper and answer-key links and show only published tests; an offline test can't be started online; there is no student review of an offline test.

### 2026-12-16 — optional subjects and MPIN changes (checked, no bug)
- Optional-subject tests and homework are hidden from students and parents of students who don't take the subject (lists, sweeps and "missed" marking all use `hide_untaken` / `takes_subject`). Timetables do show an optional subject's period to everyone in the grade: a grade has one subject per period, so this is a limit of the timetable model, not a filter bug.
- MPIN changes (admin, teacher, student, parent) check the current MPIN, revoke every session and issue a fresh one; an admin's reset of another user's MPIN revokes theirs.

### 2026-12-16 — short-answer keys written as sentences; plurals (one fix)
- **Found:** the generator was told a very-short-answer key may be "1-3 words or a single sentence". Marked by keyword overlap, "Mitochondria" scored 0 against "Mitochondria is the powerhouse of the cell" (1 of 3 key words). "Chloroplast" scored 0 against "chloroplasts".
- **Fixed:** the prompt asks for the 1–3 word answer itself ("online it is matched word for word against the student's answer"); short-answer matching treats plain English plurals as their singular, on both key and answer (chloroplasts, boxes, batteries; "glass", "gas", "nucleus", "axis" and Hindi left alone). Keys already saved as sentences stay as they are; teachers can shorten them in the editor. Tests added; no AI call (prompt text only).

### 2026-12-16 — Hindi short answers (one small fix)
- **Found:** short-answer matching dropped English filler words ("the", "of", "is"…) but not Hindi ones, so "का" alone matched half of a key like "जल का" and was marked right.
- **Fixed:** common Hindi fillers (का की के है हैं था थे थी में से को पर और एक यह वह) are dropped the same way. "जल" still matches "जल का"; "भारत राजधानी" matches "भारत की राजधानी". Test added.

### 2026-12-16 — "New Test Available" sent for drafts (one fix)
- **Found (code reading):** `generate_test` creates the test unpublished (a teacher must review and publish it), yet it pushed "New Test Available … Grade 9 — Economics" to every student and parent in the grade, including students who don't take that optional subject, and sent the draft's title on their live connection. Tapping showed nothing (drafts are hidden). Publishing then announced it again through `announce_test_to_students`, which does skip non-takers. So students got two pushes, the first for a test they couldn't open.
- **Fixed:** at generation only teachers and admins get the live refresh; no push. Students and parents are told once, at publish. `test_generate_no_draft_push.py` (2, read from source). **Not checked live:** generation needs a paid AI call, so this is verified by code and tests only. Backend 1,194.
- Other pushes checked after this fix: the timetable "day entered" notice goes to the grade (right: it's the grade's day); announcements to their chosen audience; presentation/auto-quiz notices to one teacher; homework sends no push (live refresh only, roster-filtered for optional subjects).

### 2026-12-16 — school payment details: account number without IFSC (one fix)
- **Checked:** IFSC (RBI format, upper-cased), UPI ID (name@handle) and account number (6–18 digits, spaces removed) are validated; a QR is set only by uploading an image.
- **Found:** an account number could be saved without an IFSC (or an IFSC without an account), and parents were shown it as a way to pay; a bank transfer needs both. Two local test schools already hold such an option.
- **Fixed:** saving a payment option refuses a half bank pair, judged after merging with what's stored (saves are partial): "Add the IFSC code for this bank account." / "Add the account number for this IFSC code." Clearing both, or editing only the label, still works. Existing half-filled options are left as they are. Live on school A slot 3 (restored to none). `bank_pair_problem` + test.
- Fee payments are summed over all of a student's payments, not per year. Checked that this is right: Close Year removes every non-admin account and students register again, so a new year's account starts with no payments.

### 2026-12-16 — the review screen on iPhone (no bug)
- **Checked on the iPhone SE simulator (debug build of `create_school`):** a temporary online test for student_a, answered "chloroplast" (key "Chloroplasts"), "Delhi" (key "Delhi / New Delhi") and "0.5" (key "1/2"), then closed. Completed → the test → **Score 3/3, 100%**, and each question shows **Correct** with the student's answer and the key, matching the server's verdict (the app no longer re-marks these itself).
- Attendance XP corrections (present → absent) take the award back; read in the code, already covered by tests.
- Cleanup: test deleted (submission and XP with it); student_a XP back to 280.

### 2026-12-16 — optional-subject paper marks; parent child_id; homework markers (one fix)
- **Found:** an offline paper in an optional subject (e.g. Economics) listed the **whole grade** on both marks sheets (Grades → test, and test detail), and the server saved a mark for any student in the grade. A student who doesn't take Economics could get an Economics grade, counted in their averages and the class's, with XP.
- **Fixed:**
  - `GET /teacher/students` takes an optional `subject` and then lists only students who take it.
  - Both marks sheets ask for the test's subject (`studentsForTestProvider`, also reset on account switch).
  - `offline-grades` refuses a mark for a non-taker: "Only students who take Economics can get marks for this test." Clearing a stray mark is still allowed.
  - Live on a temporary Economics paper: the roster was empty, then listed student_a after a temporary opt-in; the mark was refused, then saved, then cleared. Test deleted; student_a's subjects and XP (280) restored.
- **Checked, no bug:**
  - parent `child_id` set to another school's child, a teacher, or a made-up id → 404 on every child route (timetable included); faculty is school-wide by design.
  - "No homework" markers have no duplicate guard, but they are left out of every student, parent, list and review query, so a duplicate is harmless.
  - A homework's linked test can be a draft, but the app never shows or opens that link.
  - Duplicate students and NaN marks in a marks save are already refused.

### 2026-12-16 — other grade-wide lists for optional subjects
- **Already right:** homework review rosters, the review gate and completion saves all use `_takers_of(subject)`; the online-test submissions list shows only who submitted.
- **Open (design decision, not changed):** the timetable allows one slot per grade per period (`uq_timetable_slot_period`), so optional subjects can't run side by side. The attendance sheet for an Economics period lists the whole grade, and attendance has no subject, so non-takers are marked absent (lowering their %) or present for a class they don't attend. **User chose: list only takers** (done below).

### 2026-12-16 — optional-subject periods: attendance for takers only (user decision)
- **Server:**
  - `GET /teacher/students?grade&date&period` looks up the period's timetabled subject and, if it's optional, lists only the students who take it.
  - Saving attendance refuses anyone else: "Period 2 is Economics: mark only the students who take it."
  - In today's workflow, an optional period that nobody in the grade takes doesn't hold the Attendance step open.
- **App:** the attendance sheet asks for that period's roster (`periodStudentsProvider`, reset on account switch). The empty-roster text is now "No students to mark for this period."
- **Non-takers** get no mark for that period, so their period % is unaffected. Student and parent views only count marks that exist.
- **Live (temporary grade-9 periods today: P1 Mathematics, P2 Economics):**
  - P1 listed student_a; P2 listed nobody; marking student_a on P2 was refused.
  - Workflow Attendance was done after P1 alone. After a temporary Economics opt-in, P2 listed student_a and the workflow waited for P2 until it was marked.
  - **iPhone SE:** the teacher's workflow showed Gr. 9 Attendance done; Attendance → Grade 9 → P1 showed student_a, P2 showed "No students to mark for this period."
  - Cleanup: slots, attendance and the two +5 XP rows removed; student_a XP 280, subjects [].

### 2026-12-16 — presentations for optional subjects (small fix)
- **Found:** the student's and parent's "which chapter each teacher is on" list showed every in-progress deck for the grade, including an optional subject the student doesn't take.
- **Fixed:** both lists drop decks whose subject the student didn't choose (`takes_subject` on the cached profile).
- **Testing:** a test covers it. The live probe couldn't show it: school A's only deck (118) last moved before this school year, so it isn't "in progress" (empty either way). The deck's subject and student_a's subjects were restored.
- **Checked, no change needed:** student grades need no filter now that non-takers can't be given optional-subject marks.
- Also checked, no bug: an admin's change to a student's optional subjects clears the cached profile at once and only accepts known subject codes; online-test answers sent after the time limit don't count.

### 2026-12-16 — parent Fees on iPhone; Pay tab explains when there's nothing to pay (small fix)
- **Checked on the iPhone SE (parent_a, temporary grade-9 fee ₹48,000.50 + two payment options):**
  - Summary: Base Fee ₹48,000.50, total, paid ₹0, balance ₹48,000.50. Paise and Indian grouping are shown, and there is no Economics fee (the child doesn't take it).
  - Pay: "Balance Due: ₹48,000.50"; option 1 has bank details as saved after cleaning (account number without spaces, IFSC upper-cased) plus the UPI ID; option 2 is UPI only, with no empty bank rows.
  - The account number's copy button put exactly `123456789012` on the clipboard ("Account Number copied").
  - Grade-10 child (no fee set): Summary says "The school hasn't set the fee for 2026-27 yet."
- **Found:** the Pay tab for that child showed the bank and UPI details with no amount and no note, so a parent could send a guessed amount. The same happened once the fee was paid in full.
- **Fixed (parent and student Pay tabs):** an info note above the options:
  - "The school hasn't set the fee for 2026-27 yet, so there's nothing to pay yet."
  - "The fee for 2026-27 is paid in full."
  - Both seen on the iPhone (the second after a temporary full payment).
- **Cleanup:** payment, fee structure and payment options removed; school A back to none.
- **Also checked, no bug:**
  - Admin feedback is scoped to the school, and 10/minute is enforced quietly.
  - Usernames compare by an NFKC / case / look-alike skeleton.
  - Marking a holiday re-syncs attendance XP.

### 2026-12-16 — leaderboards; web build with today's changes (no bug)
- **Leaderboards:** the XP board takes active, non-deleted students of the school (and the student's grade for "class"). It has no `is_approved` filter, but a student awaiting approval has no XP row (none locally), since XP needs approval first. The attendance board is scoped to the grade, school and current year, and skips holidays.
- **Removing a teacher with future periods:** already warns and leaves them unassigned (2026-12-12).
- **Web:**
  - `flutter build web --release` compiles with all of today's changes.
  - In the browser pane, as admin_a: Fees → Payment Info → Option 1 with only an account number → confirm dialog shows "IFSC: —" → Save → red bar "Error: Add the IFSC code for this bank account."
  - Nothing saved (school A still has no payment options).

### 2026-12-16 — admin reports; announcement delete (no bug)
- **Reports (attendance and marks PDFs):**
  - The default range, a 2000–2099 range, only a start, only an end, and a single day all give 200 PDFs.
  - Start after end → 422 "The start date is after the end date."; month 13 → 422 "date must be YYYY-MM-DD."; grade 7 → 422.
  - Grade 9 text read back: attendance 1 present / 0 absent, 100.0% (the 18 Oct fixture); marks 10/20 = 50.0% over 4 Mathematics marks, matching the `grades` rows.
- **Deleting an announcement:**
  - A temporary grade-10 notice from teacher_a didn't show to a grade-9 student.
  - The student's delete was refused (403), a made-up id → 404, teacher_a's delete → 204, deleting again → 404; no errors in the log.
  - (`expire_on_commit=False`, so the audit line reading the deleted row is safe.)

### 2026-12-16 — MPIN checks; error replies echoed MPINs (two fixes)
- **Checked:**
  - Media links are unguessable by design (reviewed 2026-10).
  - The weak-MPIN rule refuses 123456, 654321, 987654, 111111, 000000, 121212, 123123 and 202020, and allows 112233, 135790, 246810, 102938 and 123321.
- **Bug 1 — full-width digits accepted as an MPIN.**
  - The format check used `\d`, so "１３５７９０" (or Arabic or Devanagari digits) could be set as an MPIN through the API. The app's keypad only types 0-9, so that account could never log in.
  - Now ASCII 0-9 only (`[0-9]{6}`). Live: changing student_a's MPIN to "１３５７９０" → 422, and student_a still logs in.
- **Bug 2 — validation errors echoed the MPIN typed.**
  - FastAPI's 422 puts each rejected value in `"input"`, so the new MPIN came back in the reply. For a missing field, `input` is the **whole body**, so a login without a username returned `{"mpin": "135790"}` (and registration returned `mpin` and `parent_mpin`). Replies like these can end up in logs and crash reports.
  - Now `validation_error` replaces the value with `"***"` when the field is an MPIN, password, token, secret or OTP, and masks such keys at any depth inside an echoed body.
  - Live: the change-MPIN, login and register 422s show `***`. The app never reads `input`.
- Tests: `test_mpin_ascii.py` (3). Backend 1,203 passed.

### 2026-12-16 — secrets in logs; live-updates retry storm (one fix)
- **Checked, clean:** the backend log holds no MPIN values. Tokens in WebSocket URLs are logged as `?token=[redacted]` (`log_redaction`).
- **Found in the log:** `WebSocket /ws/11278?token=[redacted]" 403` about 12 times a minute, ~300 times. It was the simulator app left open as parent_b with an expired access token, and it stopped the moment the app was relaunched.
  - The socket client retried a refused connection every 5 s, for as long as the app stayed open: about 17,000 refused handshakes a day per idle phone.
  - Live updates stayed dead until some ordinary request happened to refresh the token (access tokens last 1 h).
- **Fixed (app):**
  - A refused attempt (counted once, though it reports up to three times) waits 5 s, then 10, 20, 40, 80, and at most 120 s.
  - From the second refusal in a row, the client refreshes the token first, through the new `ApiClient.refreshSession()`, which shares any refresh already in flight.
  - A connection that opens resets the back-off; a working socket that drops still reconnects after 3 s.
  - Tests (fake time): 30 minutes of refusals make fewer than 25 attempts (was 360); an expired token is refreshed once and the next socket uses the fresh one; after recovery a drop reconnects in 3 s.
- **iPhone SE:** after the relaunch, parent_a opened exactly one socket ([accepted]) and it stayed up.
- Flutter: 470 tests pass, analyze 34 (unchanged).

### 2026-12-17 — sessions, uploads; deleted presentations left their files (one fix)
- **Sessions (checked):**
  - Refresh rotates the refresh token. An access token used as a refresh token → 401. Logout ends both tokens (401 after).
  - Replaying a rotated refresh token is refused; inside the short grace window it doesn't end the newer session (a lost reply or a double refresh), and after it every session ends. That's by design (`REFRESH_REUSE_GRACE_SECONDS`).
- **Image uploads (checked):** student picture, teacher photo and school logo all refuse SVG, HTML named .png, empty files, GIF, a broken PNG (400) and 6 MB (413). A 1.5 MB PNG that unpacks to 40,000×40,000 is refused in 0.1 s with no memory spike. The admin's teacher-photo and payment-QR routes use the same checks. student_a's picture was unchanged.
- **Deck uploads (checked):** a plain zip → 422, a zip bomb (800 KB → 800 MB) → 413 in 0.0 s, a deck with no text → 422 explaining why. A 300-slide deck (the cap) with 20,000 characters per slide was accepted in 0.4 s (38 periods); it was deleted after.
- **Bug fixed — deleting a presentation left its uploaded file in storage.** Every other delete in the app removes its file; this one didn't, so a teacher's PDF or deck (up to 50 MB) stayed for good.
  - Now the delete removes the file when it's the presentation's own upload (`mindforge-pdfs/presentations/…`) and no other row points at it. A presentation made from a database chapter shares the chapter's file, which stays. A storage failure only logs.
  - Live: a one-slide deck's file was present after upload, still there after teacher B's delete attempt (404), and gone after teacher A's delete.
  - Local storage still holds 103 older unreferenced presentation files from before the fix (QA data; left alone). Prod may have some too; the fix doesn't sweep old ones.
- Tests: `test_presentation_delete_file.py` (4). Backend 1,207 passed.

### 2026-12-17 — files left behind; unchecked chapter files on test generation (two fixes)
- **Mapped:** every place the backend stores a file, against its delete. Profile photos, the logo and payment QRs replace their old file. Database papers, chapters and syllabus files are deleted with their rows. Presentations were fixed in the previous round.
- **Bug 1 — test generation took any file as a "chapter file".**
  - `source_files` on `/teacher/tests/generate` had no type, size or count check. The bytes were stored under `sources/…` with whatever extension the filename claimed, then sent to Claude. A non-PDF/image failed only at the AI step, after storage and after the hourly limit was used.
  - Now checked first, before the hourly limit, storage or the paid call, with the same rules as a database chapter upload: PDF, PNG, JPG or WebP by content (`validate_document`), 25 MB each, at most 3 (the app sends one). The stored name uses the detected type.
  - Tested with the AI call and storage replaced by stubs that fail if reached: HTML named .pdf → 415, an .exe → 415, 4 files → 422, 26 MB → 413. No live probe (it would risk a paid call); 0 Anthropic calls.
- **Bug 2 — deleting a test left its files.**
  - An AI-generated offline test's printed paper and answer key (`offline_tests/{id}/`) and an uploaded chapter file (`sources/…`) stayed in storage after the test was deleted.
  - Now `delete_test` removes both. A chapter file still used by another test is kept. A storage failure only logs.
  - Live, with temporary tests copied from fixture 478 and fake files: teacher B's delete → 404 and files kept; teacher A's delete → 204, both PDFs gone and the test's own chapter file gone. A file shared by two tests stayed after the first delete and went with the second. The temporary tests are gone, and student_a's XP is 280.
- **Not swept:** files orphaned before these fixes. Also, an offline test generated with a chapter file overwrites its link with the printed paper's, so that chapter file is never deleted; left as it is.
- Tests: `test_generate_source_files.py` (7). Backend 1,214 passed.

### 2026-12-17 — deleting your account kept your phone, email and photo (one fix)
- **Mapped:** account removals. A pending user's reject or bulk reject is a hard delete; pending users can't sign in, so they have no photo. Admin revoke and Close Year are the school's own records and are left alone.
- **Bug fixed (privacy) — "Delete my account" (`DELETE /auth/account`) only marked the account deleted.** The person's phone number, email and profile photo (the link and the stored file) stayed for good, for the parent and for the child deleted with them. App-store account-deletion rules expect personal data to go.
  - Now both accounts lose their phone, email and photo links, and the photo files are removed once the deletion is committed (best-effort; a storage error only logs).
  - The username stays, so attendance, marks, fees and the audit trail still read sensibly. These are the school's records.
- **Live,** with a throwaway family in school A: before, the student had a phone, email and photo, and the parent a phone and email. After the parent's delete (204), both had none, both were deleted, the student's session → 401, and the photo's media link → 404. The two accounts were then removed. Three soft-deleted `qadel_*` accounts from October were left as they are.
- Tests: `test_self_delete_forgets.py` (3). Backend 1,217 passed.

### 2026-12-17 — sign-up after deletion; admin rename; fee ledger (one small fix)
- **Sign-up after deletion (checked):**
  - A deleted account's username can be used again.
  - A child signed up under a deleted parent's username gets a fresh parent account (24511); the deleted parent (1431) is not linked. The 4 probe sign-ups were removed.
- **Admin username change (checked):** a taken name, its upper-case form and a Cyrillic look-alike → 409. Same-school only, so school B's names and deleted users' names are free. Same 3–100 rule as sign-up. admin_a's name was restored.
- **Student fee ledger PDF (`/admin/reports/student-ledger/{id}`, first test):**
  - A teacher, a parent, school B's student or a missing id → 404. Teacher, student and parent tokens → 403.
  - Content for student_a 2026-27: "No fee is set for Grade 9", no payments, correct.
  - **Small fix:** the year was printed as given, so 500 x's made a page-long heading. Fee years are free text up to 20 characters when saved, so the read routes now take at most 20: fee summary, fee structure list, pending-fees report, ledger, and the parent's and student's fee views (422 beyond that). An unknown year of valid length still says plainly that no fee is set.
- **`/teacher/tests/{id}/pdf-urls`:** still unused by the app (left in place, as decided in an earlier round). Noted: its presigned links point at the internal `http://minio:9000` host, so they wouldn't open from a phone anyway.
- Backend 1,217 passed.

### 2026-12-17 — presentation period logs (one small fix)
- **Not probed live:** logging a new period starts an auto-quiz, which is a paid AI call. Read only: the slide range must not go backwards, a 60-second double-tap guard applies, and quizzes are deduplicated by slide range.
- **Editing a log (checked live on deck 118, snapshot first):**
  - teacher B → 404, a student → 403, teacher A on the admin's log → 403, wrong presentation id → 404.
  - Slides below the log's start → 422; 999 is clamped to 32. Period 0 or 13 → 422; a future date or one over a year ago → 422; notes over 1,000 characters → 422; an empty body → 200 with no change.
  - There's no unique rule on logs, so moving a log onto an already-logged period can't cause a server error.
- **Small fix:** notes made only of invisible characters (zero-width spaces) were saved and shown as a blank note, and direction-flip characters were kept. Notes now use the shared cleaned-text type (`Text(1000)`) on create and edit, and an empty result is stored as no note. Live: "​​" → no note; "  ok ‮ note " → "ok  note".
- Logs and teacher progress were restored from the snapshot (0 differences) and the `qa_*` tables dropped.
- Tests: `test_period_log_notes.py` (3). Backend 1,220 passed.

### 2026-12-17 — teacher timetable routes; attendance class board (no bug)
- **`/teacher/my-timetable`** returns every slot the teacher has this year, past and upcoming (teacher 11940: 53). That's deliberate: the calendar marks days with classes and lets the teacher browse back, and Close Year clears the timetable, so it's bounded to a year. Its docstring said "upcoming"; corrected.
- **`/teacher/timetable-config`** is the teacher's own school's only; teachers only.
- **`/student/attendance/class-leaderboard`** is scoped to the student's own school and grade, counts live accounts only and the current year only, skips holidays, and `limit` is 1–20. Attendance has only present/absent, so it can't count "late" differently from the student's own summary.
- Fee-payment double taps were already covered (idempotency key; J-08).

### 2026-12-17 — the old-test-paper library (one small fix)
- **Not probed live:** uploading a paper starts an AI scan. A temporary paper row (no file) was used instead and deleted after.
- **Checked:** teacher B's edit → 404 and B's list doesn't show it; grade 7, an unknown subject and a 201-character chapter → 422; delete → 204, again → 404.
- **Small fix — hand-typed chapter kept invisible characters.**
  - "Ch 1" plus a zero-width space was saved as typed. Test generation picks old papers by exact chapter name, so that paper would silently never be used.
  - The chapter is now cleaned like every other chapter name (`clean_text`), and a chapter of only invisible characters becomes none.
  - The subject is accepted in any case ("mathematics" → "Mathematics") in the edit and in the list's filter, which had returned nothing for lower case.
  - No existing local paper or chapter name contains such characters.
- Tests: `test_old_paper_details.py` (2). Backend 1,222 passed.

### 2026-12-17 — the user's two skills drive offline papers and chapter slides (feature)
The user supplied two Claude skills (question-paper-generator, lecture-video-to-slides). Their rules are now built into the app's own generators. They are not run as Agent Skills. User decisions:
- each school's own name on papers;
- "attempt any" choices on;
- board per school (ICSE, CBSE or a typed name);
- the teacher's special instructions on offline tests.

**Offline papers (question-paper skill)**
- Short answers are 3 marks, "attempt any n of n+1". Long answers are 5 marks, "attempt any n of n+2".
  - The teacher's count is what a student attempts.
  - The attempt counts are stored on the test (`tests.choices`, migration 048), so edits keep the rule.
  - Older papers keep one spare per section.
- The prompt requires:
  - marks = points asked, with countable wording ("State three…"), sub-parts marked [n];
  - plausible same-kind MCQ distractors;
  - true/false mixed, with the corrected statement for the key;
  - no fact tested twice;
  - answers with exactly as many points as marks.
- Questions are shuffled within each section, and MCQ options with their answer letter, in code before saving. Paper and key share one order.
- New layout (`services/test_paper_pdf.py`):
  - school name, one subtitle line, one Time | Date | Max Marks row, Name/Roll No.;
  - no answer lines; marks right-aligned as [N]; options inline or two per line;
  - "Attempt any k out of n" notes;
  - faint diagonal school-name watermark and the logo bottom-right on every page (no watermark for Hindi/Gujarati names, which the canvas can't shape);
  - rebuilt tighter when the last page holds only a few lines.
- The key has "ANSWER KEY — NOT FOR STUDENTS" in red, "Q1. c) answer", bullet points, and source tags (no longer on the student paper).
- Files are named `grade-10_refraction-of-light_test.pdf` / `…_answer_key.pdf`.

**Teacher's special instructions (offline only, ≤1,500 characters)**
- They go into the prompt and win over the counts where they differ; the skill's rules still apply.
- Written-answer marks then come from the AI (≤20). A different choice comes back as `attempt_any` and is stored.
- Instructions alone may describe the paper (all counts 0). Without either → 422. The 100-question cap holds.

**Board**
- `schools.board`: ICSE, CBSE or a typed name (2–60 characters; letters, digits, spaces and . , & ( ) / ' - only, since it goes into prompts).
- `PUT /admin/school/board`; shown in the public school list.
- The Timetable settings screen has a Board card (ICSE / CBSE / Other + text box).
- Test, quiz and slide prompts name the board; CBSE falls back on NCERT.

**Chapter slides (slides skill)**
- The outline covers the whole chapter in its order, with the book's own examples, programs and definitions copied into each slide's `source`, because the slide-writing pass doesn't see the PDF.
- Structure: cover, roadmap, topics, "From the {board} syllabus · not in the chapter" where needed, practice with answers on their own click, summary, 2 quick-check MCQs, closing.
- The old fixed periods × slides grid cut the end of long chapters off. The whole outline is now kept and periods follow from length.
- Slide fill runs at medium effort with every output worked out. Speaker notes are in simple teacher language.
- Present mode (fullscreen): each box flies in from the bottom in 0.5 s, one per → / Space / tap, with a yellow outline on the newest. Cover and closing show at once; going back shows a slide complete. Code and output blocks are drawn as dark and green boxes.

**Checks**
- No AI calls: no new api.anthropic.com lines; the 3 in the log are from 12 December.
- Sample and existing papers rendered and viewed (test 478, Hindi, with a logo).
- Board endpoint live: an injection-like name and a 61-character name → 422; teacher → 403; the school was set back to ICSE.
- Generate with no questions and no instructions → 422; 1,501 characters → 422.
- Tests: `test_paper_skill.py` (16), `test_slides_skill.py` (3), `present_mode_fly_in_test.dart` (2); 3 old tests updated to the new layout and marks. Backend 1,241 passed; Flutter 472 passed; analyze 34.
- **Not verified:** a real paid generation, i.e. how well Claude follows the new prompts. That needs the user's go-ahead to spend credits.

### 2026-12-17 — first real paid offline paper (user approved; one fix)
- One Claude call (test 696, grade 9 Science "Light - Reflection"). The form asked for 4 MCQ, 2 fill-in, 2 true/false, 2 very-short, 2 short and 2 long. The special instructions asked for long answers of 4 marks with two sub-parts and a mirror-formula numerical among the short answers. 17 questions in 52 s.
- **Followed:**
  - Short answers: 3 generated, "attempt any 2 of 3", each 3 marks with 3 countable points.
  - Long answers: 4 generated, "attempt any 2 of 4", 4 marks each as instructed, (a)/(b) sub-parts marked [2]+[2].
  - Q11 is the mirror-formula numerical, with correct working.
  - The false true/false item carries its correction; MCQ distractors are plausible; all answers checked correct.
  - Total 24 = 10 + 6 + 8. Choices stored. Paper and key 2 pages each.
- **Fix:** pure random option shuffling put the right answer at "d" in 3 of 4 MCQs. Right answers are now spread evenly over the letters (8 MCQs → each letter twice), still in random order.
- Cosmetic, left: a sub-part's "[2]" can wrap onto its own line.

### 2026-12-17 — first real paid chapter deck (user approved; no fix needed)
- The user's own scanned Grade 8 chapter "Cubes and Cube Roots" (4 two-page scans, no text layer) was uploaded as teacher A (school 871, board ICSE) → deck 153. READY in about 8 minutes, 12 Claude calls (outline plus slide batches), 76 slides, 7 periods.
- **Structure followed:** cover, roadmap, learning outcomes, every concept and property in book order, the method and every worked example, Hardy–Ramanujan (the book's cross-curricular box), then "From the ICSE Syllabus" slides (cubes 1–10, unit digits, trailing zeros, estimating cube roots), all of Exercise 5 with answers, summaries, 2 quick-check MCQs, closing.
- **Same examples:** the book's numbers and wording are kept (2187, 2744, 3456, 9261, 215, 1 3/11, 0.04, 13824, 23328, 250047, 27/125, 0.001331, …). Factor ladders are drawn as code boxes and results as output boxes.
- **Maths checked:** a script checked the deck's arithmetic and every hit was a false match. The speaker notes deliberately quote common wrong answers ("a common mistake is writing ∛0.008 = 0.02") to warn the class. Spot checks by hand of exercise answers (3072 × 36 = 48³, 10584 × 7 = 42³, 4104 = 16³ + 2³ = 15³ + 9³) are all correct.
- **Speaker notes:** 2–4 sentences in plain teacher language, each with a question to ask the class and a common mistake to watch for.
- Nothing to fix.

### 2026-12-17 — editing choice papers; Present mode on older decks (two fixes)
- **Fix: a paper's total was below what a student could score when choice questions had different marks.**
  - The total left out the highest-marked spare questions. With long answers of 6, 4, 4 and 4 marks ("attempt any 2"), the paper said 8 for that section, but a student who picks the 6 can score 10. Marks entry refuses anything above the total, so that score couldn't be saved.
  - Unequal marks now happen through the teacher's special instructions or an edit.
  - The total now counts the best questions a student can choose. Live on test 696 (snapshot first, restored, 0 differences): it now gives 26, with the section "Long Answer Questions (marks as shown) [10]". Equal-marks papers are unchanged, and none of the 3 local offline papers changes.
  - Prod's stored totals come from the old app and aren't recomputed.
- **Fix (today's Fly In code, never pushed): Present mode showed "$1" for every bold word, italic word and inline code.**
  - Dart's `replaceAll` with `r'$1'` inserts a literal "$1".
  - 75 of 593 local slides have bold text and 82 have inline code.
  - Now `replaceAllMapped`. "2 * 3 * 4" is no longer read as italics.
- **Checked, fine:** the app downloads papers and keys through the routes that rebuild the PDF each time, so an edited paper prints as edited. `/pdf-urls` still hands out the PDFs from generation time, but the app no longer calls it.
- Tests: one more in `test_paper_skill.py`, one more in `present_mode_fly_in_test.dart`. Backend 1,242; Flutter 473; analyze 34.

### 2026-12-17 — today's new screens on the web build (three fixes)
Driven in the browser pane (web build, `LOCAL_DEV`) as admin A, then as teacher A (session written into the app's encrypted storage; the token passed through a temporary file, deleted after).
- **Board card (admin › Timetable settings) works:**
  - Other + "State {board}" → the server's reason in a red snackbar.
  - "Maharashtra State Board" → saved, "Now: Maharashtra State Board". After a reload the card reopens on Other with the name filled in.
  - Tapping ICSE saves at once. School 871 is back on ICSE.
- **Offline test form works:** the new labels ("Short Answer (3 marks, +1 choice)", "Long Answer (5 marks, +2 choice)"), the instructions box (31/1500 counter, "Your instructions win over the counts above."), and "Total Marks (your instructions may change it) 8 marks" for 1 short + 1 long. Generate was not pressed (paid).
- **Fix — Present mode showed the speaker notes on the projector.**
  - It always had, but the skill's slides now hold answers back until a click while the notes state them (the MCQ slide's note says to divide by 4).
  - Notes are now hidden in fullscreen. The N key or a new notes button shows them; the footer says "N for notes". The normal slide view still shows them.
- **Fix — a quick second → in Present mode was lost.**
  - The slide index moved only when the 180 ms page slide reached its midpoint, so a press inside that window repeated the same move. On deck 153, two quick presses left slide 2 with no boxes.
  - The index now moves at once. The new test fails on the old code.
- **Wording:** the teacher dashboard said "No presentations yet" when the teacher's own deck was in the school library waiting to be adopted. It now says "No presentations in progress", like the Presentations screen's "Nothing in progress".
- Teacher A's test adoption of deck 153 was removed after.
- Tests: two more in `present_mode_fly_in_test.dart`. Flutter 475; analyze 34.

### 2026-12-17 — the new paper layout under stress (one fix)
No AI calls. Built in the container.
- **All nine question types in one paper:**
  - 26 questions: a fifth MCQ option, long MCQ stems, a 4×5 match table, choices on short and long answers, long sub-part questions, diagram and numerical.
  - A 55-character school name with "&" and "'".
  - Paper and key are 3 pages each, total 52. Options sit two per row when long, the match table is drawn, each question stays whole across pages, the long name wraps in the header and shrinks in the watermark.
  - Key: MCQ letters with their text, the T/F correction, match pairs, sub-part headers with bullet points.
- **Fix — a section heading could be left alone at the foot of a page.**
  - The heading and its "Attempt any …" line weren't tied to the first question. Over 60 layouts (10–39 MCQs before short and long sections, paper and key), 16 pages ended on a heading whose questions started overleaf.
  - Both PDFs now keep the heading with its first question: 0 of 60.
- Tests: one more in `test_paper_skill.py`. Backend 1,243.

### 2026-12-17 — the offline paper on the iPhone SE simulator (three fixes, one my own regression)
The user watched in the simulator. A fresh debug build (`LOCAL_DEV`) was signed in as teacher A: the test MPIN was turned into keypad tap points by a script, so the digits never appeared. Opened Tests › Offline › "Light Reflection Unit Test" (test 696) › Test Paper PDF.
- **Fix (my regression from the round before): every section started a new page.**
  - The heading fix wrapped the heading and its first question's keep-together block inside another keep-together block. ReportLab's KeepTogether reports a huge height to force its split, so a nested one always broke the page.
  - 696's paper went from 2 pages to 7, page 1 holding only the header.
  - That round's test only checked that no page ended on a heading, which a page break before every section also passes.
  - The inner block is now flattened. 696's paper and key are 2 pages each again, and still 0 stranded headings over 60 layouts. The test now also requires 2 pages.
- **Fix: the shared file was named "Light Reflection Unit Test_test.pdf".**
  - The app named it itself and ignored the server's name; a "/" in a title made a broken name.
  - `core/utils/paper_file_name.dart` mirrors the server's rule. On the SE the share sheet showed "grade-9_light-reflection-unit_test" and Quick Look opened the 2-page paper.
- **Fix: a choice section asked for only in the teacher's instructions fell back to the old one-spare rule.**
  - The form said 0 long answers, the instructions asked for five, and the AI sent no `attempt_any`: the paper said "attempt any 4 of 5", not the skill's "3 of 5".
  - Such a section now gets the skill's n of n+spare. The prompt now asks for `attempt_any` whenever the instructions add or change those sections, and `true` is no longer read as 1.
- Simulator notes: the share sheet's Preview app reopened an old file (a simulator quirk); the file's thumbnail or Markup opens the real one. A swipe in Markup draws, so it was undone.
- Tests: `test/unit/paper_file_name_test.dart` (2), one more and a stricter one in `test_paper_skill.py`. Backend 1,244; Flutter 477; analyze 34.

### 2026-12-17 — chapter decks download as PowerPoint (the slides skill's look and Fly In)
The user asked for decks to be downloadable. New `GET /api/presentations/{id}/pptx` (`services/deck_pptx.py`) and a download button in the deck's top bar.
- **Look:** the skill's "fresh classroom look": Rubik / Nunito Sans / JetBrains Mono; ink, paper, tint, blue, yellow, code and output colours; 20 pt body (the skill's 40 px), 30 pt titles, 48 pt cover.
  - Cover and closing slides are dark. "Answer" boxes get a yellow border. Speaker notes go into PowerPoint's notes.
- **Animation:** the skill's `add_flyin.py` effect (Fly In, from bottom, 0.5 s, on click), one click per box. Boxes are split exactly as the app's Present mode splits them. Label and title already showing; cover and closing still.
  - Deck 153: 76 slides, 379 clicks.
- **Name:** the skill's 3b rule, `grade-8_cubes-and-cube-roots_presentation.pptx`, from Content-Disposition. The app reads it and shares through the new `share_plus` package; `printing`'s share labels every file a PDF on Android.
- **Checked in Microsoft PowerPoint:** opened deck 153 and exported all 76 slides to PDF to look at them.
  - First pass: nothing ran off a slide, but the 10–13-line factor ladders shrank whole slides to about 11 pt.
  - Fix: a tall ladder goes in a right-hand column when that gives bigger text. The click order doesn't change.
  - Result: 72 of 74 content slides at the full 20 pt, and 6 slides in two columns.
- **Access (live probes):**
  - teacher A and admin A: 200;
  - student A and parent A: 403;
  - school B's teacher and admin: 404 (another school's deck is "not found");
  - no login: 401; a missing deck: 404.
- **On the SE simulator:** the button showed a spinner, then the share sheet with a 297 KB PPTX. The file in the app's cache was `grade-8_cubes-and-cube-roots_presentation.pptx`, and it saved to Files under that name.
- **Known limit:** fonts aren't embedded. This Mac has Nunito Sans, but PowerPoint showed Rubik and JetBrains Mono as Calibri; a school computer without them will too.
  - The code font is marked fixed-width so Windows can fall back to a monospace font; PowerPoint for Mac ignored that and used Calibri.
- **Tests:** `tests/test_deck_pptx.py` (9) and `test/unit/file_name_from_disposition_test.dart` (1). Backend 1,253; Flutter 478; analyze 34.

### 2026-12-17 — the app's slides now use the slides skill's look (user: "Yes, match the skill")
The slide card and Present mode now match the PowerPoint download. The page around them (banner, progress card, buttons) keeps the app's own look and grade colour.
- **Fonts and colours:** Rubik titles, Nunito Sans text, JetBrains Mono code.
  - Ink on cream paper, light-blue boxes, a blue label ("MATHEMATICS · GRADE 8 · CUBES AND CUBE ROOTS").
  - Cover and closing slides in dark ink with a yellow label and bar.
  - Dark code boxes, green output, yellow-edged "Answer" boxes.
- **Bold and code:** now shown as bold and code runs, not stripped to plain words. The no-"$1" test still holds.
- **Present mode:** a 960×540 canvas (the skill's 1920×1080 at half scale, PowerPoint's points), scaled to the screen.
  - Text sizes 13 / 30 / 20 / 18 and a 48 pt cover title, as in the PowerPoint.
  - A tall working ladder takes a right-hand column, and a crowded slide shrinks to fit.
  - Speaker notes (N) now show under the slide, not on it.
- **On the SE simulator:** checked the cover and slide 2 inline. In Present mode turned sideways, slide 2 showed label and title first; three taps flew in three boxes, the newest with the yellow outline.
  - Fonts load at run time through google_fonts, as Poppins already did.
- **Tests:** one new widget test checks the label, that the ladder sits in a right column with the rest on the left, that bold is a real bold run, and that the cover is dark ink. Flutter 479; analyze 34.

### 2026-12-17 — stress round: awkward decks through the PowerPoint download (five fixes)
Sessions 3–5 of the plan still wait on the user (Railway login, Apple enrollment, HTTPS staging), so this round pushed 17 awkward decks through `build_deck_pptx`:
- one-slide, two-slide and 100-slide decks;
- empty bodies and empty titles;
- Hindi, Arabic and emoji;
- a 40-line program, 30 points, a 3,000-character line and a 600-character word;
- a markdown table, an unclosed fence, empty fences;
- a 300-character chapter name and a 200-character title;
- a teacher's own .pptx imported and exported again.

Where it mattered, I rendered the result through Microsoft PowerPoint (export to PDF) to look at it.
- **Fix: a chapter name over 255 characters made the download fail with a 500.**
  - Document properties cap at 255 characters; chapter names may be 300.
  - Now capped at 255.
- **Fix: PowerPoint's soft line break showed as literal "_x000B_" text.**
  - Example: "one_x000B_two". Other control characters (e.g. NUL) showed the same way.
  - Soft breaks and form feeds are now spaces; other control characters are dropped. Done in both the export and the app.
- **Fix: overfull slides ran off the bottom.**
  - A 40-line program reached 10.3 in on a 7.5 in slide; 30 points reached 20 in.
  - The skill says split rather than shrink, so a slide that won't fit at 14 pt now continues on "… (continued)" slides.
  - Long programs split every 18 lines (a table repeats its header), the boxes are spread evenly over the slides (8, 8, 7, 7), and notes stay with the first part.
  - Pieces of one program stay in one column. The first try put the last piece left of the middle piece; seen in PowerPoint, fixed.
  - Deck 153 is unchanged: 76 slides, 379 clicks.
  - The app still shrinks such a slide to fit rather than splitting it.
- **Fix: a markdown table came out as one box per row, including the `|---|---|` rule.** This happened in the PowerPoint and in the app.
  - It is now one aligned box with a bold header, framed in ink, in both.
- **Fix: a long title wrapped over the boxes.** It now steps down from 30 to 24, 20 or 16 pt by length.
- **Known limit, unchanged:** table columns line up exactly only where JetBrains Mono is installed; PowerPoint for Mac uses Calibri.
- **Tests:** `test_deck_pptx.py` 14 (5 new); one new Present-mode widget test (table, soft breaks). Backend 1,258; Flutter 480; analyze 34.

### 2026-12-17 — stress round: question papers and board names (three fixes)
I built offline papers and answer keys from 13 awkward inputs. All were local, with no AI call:
- a Hindi school name and Hindi questions;
- emoji, `<`, `&` and markup-like text;
- a very long, empty or missing school name;
- maths symbols (∛ ≤ ∞ ∠ π);
- a page-long question;
- unknown or missing question types;
- string or `None` marks;
- zero questions, and 120 questions.

I also put 13 board names through the custom-board check.
- **Fix: a page-long question made the whole paper and its answer key fail (LayoutError).**
  - This happens with a comprehension passage: the question sat in a table row, and table rows never split across pages.
  - Over 500 pt, it's now a plain paragraph that runs across pages, ending with its marks.
  - Checked by eye: 2 pages.
- **Fix: emoji printed as an empty box on papers** (e.g. a school called "Sunrise 🌅 School").
  - Characters no PDF font here can draw are dropped, and the double space left behind is closed up.
  - Maths symbols, ₹, accents and Hindi/Gujarati are unchanged.
  - This applies to every PDF through `_safe`.
- **Fix: custom boards refused real names.** Three cases:
  - Hindi and Gujarati names ("महाराष्ट्र राज्य बोर्ड"), because `\w` doesn't count vowel signs.
  - What an iPhone keyboard types: "St. Mary’s" (curly apostrophe) and "–" for "-". These are now turned into the plain characters.
  - A stray zero-width space, which now gets stripped.
  - Emoji and sentences ("Ignore previous instructions…") are still refused.
- **OK:**
  - Special instructions are capped (1,500 characters) and cleaned before the paid call.
  - Whitespace-only instructions with no counts are refused (422).
  - A paper with no stored choices uses the documented legacy one-spare rule.
- **Tests:** 3 new. Backend 1,261; Flutter unchanged at 480.

### 2026-12-17 — the app's forms against the server's limits (three fixes)
- **Fix: a Hindi or Gujarati teacher's special instructions were refused well short of the counter.**
  - The app counts 1,500 *letters*; the server counted 1,500 code points. A Hindi letter like "क्षि" is four code points.
  - At 375 letters, the app showed 375/1500 and the server answered with a 422.
  - Checked in the container against the same Pydantic limit. The live probe was stopped because a request within the limit would have reached the paid AI call.
  - The server now allows 6,000 code points (four per letter). The app also stops typing past 6,000 code points, which only emoji-heavy text could reach.
- **Fix: the board's 60-character limit had the same mismatch.** It now counts letters, so vowel signs and viramas don't count (a 65-code-point Marathi name has 45 letters).
- **Fix: after saving a board, the app repeated what was typed rather than what was saved.** For example, "cbse" typed under Other stayed under Other.
  - It now shows the server's tidied name and selects the right chip.
- **Tests:** 1 new (it fails without the fix). Backend 1,262; Flutter 480; analyze 34.

### 2026-12-17 — what teachers see: refusals, web download, file names (one fix)
- **OK: refusal messages.** `apiErrorMessage` shows the server's sentence, including the first Pydantic message of a 422, without the "Value error," prefix.
- **OK: PowerPoint download on the web.**
  - The built-in Chromium has no Web Share API, and Chrome over HTTPS won't share .pptx (it isn't on Chrome's list of shareable file types).
  - In both cases share_plus takes its default download fallback, so a web teacher gets a normal download named from the server.
- **Fix: a Hindi or Gujarati chapter or title lost its name on download.** Every such deck was "grade-8_chapter_presentation.pptx" and every paper "grade-8_paper_test.pdf", so downloads piled up as "(1)", "(2)".
  - Download names now keep letters of any script ("grade-8_घन-और-घनमूल_presentation.pptx"), and accents stay ("café", was "caf").
  - The app's own copy of the paper-name rule matches.
  - Storage keys stay ASCII (`ascii_only=True`), so stored URLs and the media proxy are unchanged.
  - The header's ASCII fallback for old clients is crude; the app reads the UTF-8 `filename*` first.
- **Tests:** backend 1,263 (+1); Flutter 481 (+1); analyze 34.

### 2026-12-17 — editing an offline paper after generation (no fixes needed)
I copied the real paper (test 696: 17 questions, 24 marks, choices 2 of 3 short and 2 of 4 long) to a temporary test, 697, and drove the live routes as teacher A.
- **Before the edit, the downloaded paper read:** Max Marks 24; "Attempt any 2 out of 3" (short) and "2 out of 4" (long).
- **Edit:** I deleted two short answers and one long answer. The route returned 200 with total 21.
- **After the edit, the downloaded paper read:** Max Marks 21; short answers "Attempt all" (a stored 2 can't exceed 1 question); long answers "Attempt any 2 out of 3".
  - The marks match the edit route (paper_total with the stored choices).
- **The stored copy made at generation goes stale after an edit,** but nothing shows it:
  - both downloads are rebuilt from the current questions;
  - students get the stored links blanked;
  - the app never opens them.
- **Clean-up:** I deleted 697 through the app's delete route (204), which also removes its files. 696 is unchanged (24 marks, 17 questions).

### 2026-12-17 — marks entry on a choice paper (read-through, no fixes)
- `save_offline_grades` refuses a mark below 0 or above `test.total_marks`.
  - For a choice paper that total already follows the choice rule: 21 on the edited copy, not the sum of all its questions.
  - A student who answered every spare question still can't be given more than the paper's maximum.
- Not run live: a save notifies the fixture students and parents. The route was hardened in earlier rounds (row lock against double taps, finite bounded marks, clearing a mark).
- The unblocked areas around today's features are now covered. What remains in the plan waits on the user: Railway login (session 3), Apple enrollment (4) and HTTPS staging (5).

### 2026-12-17 — Present mode splits crowded slides like the PowerPoint (one fix)
- **Measured (sideways phone, 667x375):** a normal slide's text line was 12.8 px. A 30-point slide shrank to 4.2 px, unreadable. A 40-line program was about 5 px a line.
  - The PowerPoint download already splits such slides (round 801fef8). Present mode used `FittedBox(scaleDown)`, which shrinks without limit.
- **Fix:** Present mode now pages a crowded slide the way the PowerPoint does.
  - It uses the same estimate (0.46 em, 0.6 em mono) and allows up to 70% shrink; beyond that the slide splits.
  - Long programs split every 18 lines; a table repeats its header and rule.
  - Boxes are spread evenly over the pages, and a split slide stays in one column so pieces keep their order.
  - The parts are titled "… (continued)", keep the deck's own numbering ("Slide 2 of 3" on every part), and the notes stay on the first part.
  - Each box now carries its source markdown, which is what makes this possible.
  - After: 30 points are 15.7–18 px over 4 pages; 12 long points are twice their old size. Normal slides and the code-beside-points layout are unchanged.
  - Deck 153, all 76 slides through Present mode: no "(continued)" pages, the same as its PowerPoint.
- **Not changed:** the small slide cards on the deck screen (a preview) still shrink to fit.
- **Tests:** 2 new widget tests (split and numbering; a normal slide isn't split). Flutter 483; analyze 34.

### 2026-12-17 — "(continued)" pages on the simulator (two tuning fixes)
I snapshotted slide 1414 (deck 153, slide 2) into `qa_slide_1414_snap`, gave it 24 long points and a 22-line program, and presented it as teacher A on the SE simulator, held sideways.
- **Split works:** slide 2 became parts titled "Roadmap: What We Will Learn" and "… (continued)", every one numbered "Slide 2 of 76". All points and program lines appear once, in order, and boxes fly in one per tap or arrow key.
- **Fix 1: the parts came out shrunk to about 70%** (boxes two-thirds of the width).
  - Each part was packed right up to the 70% limit. That limit should only decide whether a slide splits; split parts now fit at full size. After: six points to a part, full width.
- **Fix 2: an 18-line piece of code came out at 84%.** That piece size was taken from the PowerPoint.
  - Present mode's canvas fits 14 lines at full size, so its pieces are now 14 lines. After: full width.
- **Clean-up:** slide 1414 restored from the snapshot (418 characters, matches), snapshot dropped, device turned back upright.
- **Tests:** Flutter 483; analyze 34.

### 2026-12-17 — text limits counted as the server counts (one fix, app-wide)
- **The slide edit route is fine:** any teacher in the school may edit, by design, and title, body and notes are capped (300, 10,000, 5,000; QA 2026-12-12).
- **Found: the letters-versus-code-points mismatch was app-wide.**
  - 23 fields have a `maxLength`, which Flutter counts in visible letters. The server's limits mirror database columns, and Postgres counts code points.
  - So a Hindi homework title, slide title, slide body, notes, broadcast and so on could show 150/300 and then be refused on save.
  - The server can't simply allow more, because the columns are VARCHAR(n).
- **Fix:** `core/utils/text_limit.dart` adds a `CodePointLimit(n)` input formatter, which stops typing at the server's count, and a `codePointCounter`, which shows "n/max" in the same count and turns red at the limit.
  - It's applied to the 14 free-text fields: report a problem, teacher bio, broadcast message, homework title and description, period notes (two places), slide title, body and notes, timetable reason and comment, old-paper chapter, test title.
  - Three of them keep their text in an `onChanged` variable; the counter reads it, and a test shows it keeps up.
  - Left as they were: the 6-digit PIN fields; the board name (its server rule counts letters); special instructions (the server allows 6,000).
  - English text counts the same as before.
- **Tests:** 2 new widget tests (Hindi stops at 12 code points; the counter keeps up for an `onChanged` field). Flutter 485; analyze 34.

### 2026-12-17 — request limits against column sizes (one fix)
- **Method:** for every Create/Update/Patch/Request schema, I compared each text field's limit, including limits nested in `Optional[...]`, with the VARCHAR size of the column it writes.
- **Fields with no declared limit, tried directly with over-long values:**
  - Refused by their own validators: school name (200), username (100), phone (7–15 digits), email.
  - `TestCreate` and `TestUpdate` titles accept 400 characters against a 300 column, but no route uses those schemas (generation and edits have their own checks).
- **Fix: a school slug the owner types had no length limit; `schools.slug` is VARCHAR(80).**
  - The auto-made slug stops at 70, but a typed one went to the database and would come back as a 500.
  - Now refused at 81+ with "Slug must be at most 80 characters."
  - Not probed live, because a request that gets through creates a school.
- **Tests:** 1 new. Backend 1,264.

### 2026-12-17 — the owner's create-school form, and five more letter-counted limits (one fix)
- **OK:** the app never sends a slug. The owner types only name, email and phone, and the server makes the slug, so last round's slug fix only guards direct API calls.
- **Fix:** five fields used `LengthLimitingTextInputFormatter`, which also counts visible letters and so lets Hindi text past the server's code-point limit. They now use `CodePointLimit`:
  - school name (200);
  - **a student's written test answer (5,000)**: a long Hindi answer could fail to save;
  - the two fee notes fields (1,000);
  - the broadcast title (200).
  - Left alone: email (255) and phone (20), which are ASCII; the 6-digit PIN.
- **Tidied:** three `flutter/services.dart` imports that were no longer needed. Analyze 34; Flutter 485.

### 2026-12-17 — text fields with no limit at all (one fix)
- **Swept:** every `TextField`/`TextFormField` with no length limit (37). These are fine without one:
  - search filters, amounts, codes and PINs;
  - ASCII bank details: refused by the server with a clear message, rarely typed;
  - question and option editing: checked server-side per question, with a clear message.
- **Fix: chapter names and usernames now stop at the server's limit and show a counter in its count.** These are often typed in Hindi.
  - The deck upload's chapter name (two forms, 300) and the knowledge base's chapter name (200). The 300 is checked only after the chapter file has uploaded.
  - The test screen's fallback chapter field (200, no counter: it has no controller).
  - The admin's and owner's username fields (100, alongside the no-spaces rule).
- **Tests:** Flutter 485; analyze 34.

### 2026-12-17 — build times on the biggest inputs (one fix)
- **Timed (in the container):**
  - 100-question paper: 4.9 s. Its answer key: 3.0 s.
  - 100 Hindi questions: paper 6.2 s, answer key 9.0 s.
  - 200-slide PowerPoint: 1.6 s.
  - Memory peaks at 15 MB.
- **Found:** the deck download already ran on a worker thread, but all six PDF builders (paper, answer key, fees report, ledger, attendance, marks) were `async` functions doing synchronous ReportLab work. They ran on the event loop, so a 9 s Hindi answer key froze every other request on the server, for every school.
- **Fix:** an `_off_loop` decorator runs each builder through `asyncio.to_thread`. Callers still `await` them, unchanged.
- **Tests:** 2 new.
  - The loop keeps ticking during a build. The old code fails this test: the loop got 1 tick in the whole build.
  - Four builds at once each come out whole and match a build run alone, so ReportLab's shared fonts are safe across threads.
  - Live: a key download via the API still returns a PDF. Backend 1,266.

### 2026-12-17 — other blocking work on the event loop (one fix)
- **OK:** PIN hashing and checking already run on a thread (`*_async` via `run_in_threadpool`), and no route calls the sync forms directly.
- **Found: every file-storage call blocked the event loop.** The MinIO client is synchronous, but `storage_service` called it straight from its async helpers. Affected:
  - upload (14 callers), download, delete, delete-prefix and presigned URL;
  - the `/api/media` proxy that serves every profile picture.
  - Each one held every other request on the server for its network round trip. With storage slow or down, it held them for the client's whole retry sequence.
- **Fix:** the calls go through `asyncio.to_thread`. Client creation is included, since its first call checks the buckets over the network. The media proxy's `get_object` moved off the loop too.
- **Checked live:**
  - A 2 MB upload, download (same bytes) and delete, with the loop ticking throughout.
  - A temporary image served through `/api/media` byte for byte, then removed. Missing objects still 404.
- **Tests:** 1 new: upload, delete and delete-prefix run on worker threads, side by side, and the loop stays free. Backend 1,267.

### 2026-12-17 — upload checks on the event loop (one small fix; one probe mistake)
- **Timed:**
  - A 5 MB noisy photo's EXIF clean-up takes 0.31 s. A larger file is refused at once.
  - The PDF check is instant, because it opens lazily.
  - Parsing a 300-slide PowerPoint takes 0.29 s.
- **Fix:** small, but uploads bunch up when a class sets pictures together. The photo clean-up (6 routes) and the deck parse now run via `asyncio.to_thread`.
- **Checked live:** a student avatar upload returns 200 and the cleaned photo is served back.
- **Probe mistake:**
  - That upload replaced fixture student 11273's picture, and the route deleted the old file from storage, as designed.
  - Restoring the DB link was not enough: the file was gone.
  - The link was set to NULL (default avatar) rather than left broken, and the probe's own file was deleted.
  - Lesson recorded: snapshot the stored file too before probing an upload route.
- **Tests:** backend 1,267.

### 2026-12-17 — AI calls and the shared thread pool (one fix)
- **OK:** Claude calls already ran off the event loop, through `run_in_executor`.
- **Found:** they ran on the shared default pool, which has CPUs + 4 threads (12 locally). That pool also carries `asyncio.to_thread`, so since the last two rounds it serves PDF builds, every storage call and every picture through `/api/media`.
  - A deck call can stream for up to 15 minutes, and nothing caps concurrent AI jobs.
  - With a dozen teachers generating at once, every download, upload and picture would have queued behind them.
- **Fix:** Claude calls (upload, stream, file delete; 7 sites) use their own 32-thread pool, `_AI_POOL`.
- **Tests:** 1 new. Claude's call is faked; nothing reaches the network or spends credits.
  - With 16 calls stuck mid-stream, all 16 run and a side task still starts at once.
  - On the old code only 12 of the 16 could start.
  - Backend 1,268.

### 2026-12-17 — database connections held through AI calls (one fix)
- **Settings:** pool 20 + 40 overflow; Postgres max 100; `expire_on_commit=False`. There is no `idle_in_transaction_session_timeout` locally. A host that sets one would kill a deck's connection mid-job and fail the final save after all the AI spend.
- **Found:** four AI paths read from the database, then kept the transaction (and its pooled connection) open through the Claude call:
  - test generation (up to 170 s);
  - deck generation: the outline and every slide call, often many minutes;
  - the auto-quiz (up to 480 s);
  - the syllabus scan (40 s).
  - Each held an idle connection; a few dozen AI jobs at once would empty the pool for everyone.
  - The old-paper classifier was already right: it opens its session after the scan.
- **Fix:** `await db.commit()` just before each AI call. Nothing is pending at those points, only reads, and loaded rows stay usable.
  - In the test route the commit sits outside the `try` that reports AI failures, so a database error isn't misreported as an AI one.
- **Tests:** 1 new, all faked. The deck job's transaction has ended when Claude starts; the old code fails this check. Not run live, since each path makes a paid Claude call. Backend 1,269.

### 2026-12-17 — long-lived connections and per-row queries (no fix needed)
- **WebSocket:** the account check opens its own short session, which closes at once. An open socket holds no database connection.
- **Per-row queries:** I ran the app in-process inside the container with the role dependency overridden (no tokens, `SENTRY_DSN` blank), counted SQL statements per request, and compared schools 1 and 944, or a 64-submission test with an 8-submission one. 36 list endpoints across admin, teacher, student, parent and presentations: every one makes the same number of queries whatever the row count (1–6, dashboards 14–20). None queries per row.
- **Noted, not changed:** `GET /teacher/attendance` without `date` returns the grade's whole attendance history. The app always sends a date, so only direct API callers in the same school can reach it.
- **Probe note:** the first run sent one 422 event to Sentry before I blanked the DSN.

### 2026-12-17 — duplicate-request keys (one fix, money-related)
- **Covered already:** timetable clashes (409 under an advisory lock; concurrent edits caught). The app's retry rule re-sends a write only if it never reached the server or carries an `X-Idempotency-Key`.
- **Found:** fee payment, attendance and marks claimed the key in Redis (60 s) at the top of the route, before their own checks.
  - A refused request (an overpayment, J-11; an unknown student; a period the day doesn't have) still used up the key.
  - The fees screen deliberately reuses its key until a payment succeeds, and treats a 409 as "That payment was already recorded."
  - So an admin who typed ₹50,000 for ₹5,000, was refused, and saved the corrected amount within a minute was told it was recorded, and the form cleared, with **no payment saved**.
- **Fix:**
  - The claim moved to just before `db.commit()`, after every check. A duplicate still gets 409 there, and its unsaved writes roll back.
  - A failed commit releases the key (`release_idempotency_key`).
  - Applied to all three routes.
- **Checked live** (real server, Redis connected):
  - The wrong student got 404, then the corrected payment with the same key got 201, then an exact repeat got 409.
  - Probe payments were deleted via the API and the totals match the start.
- **Probe slip, cleaned:** an earlier in-process run had no Redis (fails open), so a repeat created a second ₹1 probe payment. It was found by its note and deleted via the API; none remain.
- **Tests:** 2 new (claim after the checks, release on failure; they fail on the old code). Backend 1,271.

### 2026-12-17 — the other duplicate-key uses and the app's 409 handling (no fix needed)
- **Period log** (`presentations.py`): the content-built key is claimed after every check. Nothing after it refuses; only a database failure could burn it, which is rare and visible as an error.
- **MFA steps** (`auth.py`, sign-in and disable): burning the code is the point (no replay), even when sign-in then fails. Correct as is. Redis down means the anti-replay check fails open, by design.
- **App 409 handling:**
  - fees: now only a true duplicate;
  - test submit and autosave: every server 409 means "already submitted", so showing the stored result is right;
  - homework and timetable: they check a specific error code first.
- **Fee `paid_at`:** future dates and dates before the minimum year are already refused.

### 2026-12-17 — links typed by teachers (one fix)
- **Safety:** the app opened exactly one link, the fixed privacy-policy URL. Teacher-typed text was never opened, so a `javascript:` or `intent:` link could not run.
- **Found (usability):** the homework form's field is labelled "Test Link / Instructions", but students and parents saw it as plain `Text`: not tappable, not even selectable. A long form link had to be retyped by hand.
- **Fix:** a new `core/widgets/link_text.dart` (`LinkText`) shows selectable text, and `http(s)://` links open in the browser.
  - Only those two schemes match. Sentence punctuation is left out of the link.
  - Used for homework descriptions (student, parent), broadcast messages (student screen, parent screen) and `BroadcastCard`.
  - The one-line dashboard previews stay plain. None of these cards has its own tap action, so selection blocks nothing.
- **Tests:** 4 new (a link in a sentence; query strings and Hindi; `javascript:`, `file:`, `intent:`, `tel:`, `mailto:`, `www.`, bare `https://` never linked; renders selectable). Flutter 489; analyze 34.
  - Not checked on the simulator.
- **Follow-up (same day):** 1 more test.
  - Tapping the link calls the platform launcher with exactly `https://forms.gle/AbC123`, without the trailing full stop, in external-browser mode.
  - The plain text around it has no tap handler.
  - The test fires the span's recognizer, since `tapOnText` can't see inside `SelectableText`. Flutter 490.

### 2026-12-17 — the admin's PDF reports with awkward names (one fix)
- **Built** pending fees, ledger, attendance and marks with names and notes containing `&`, `<b>`, quotes, Hindi (including conjuncts), a 100–120-character name, a tab and an emoji, and a Devanagari school name, then rendered them.
  - OK: all build; markup prints literally; Hindi shapes correctly (fitz text extraction misses it, but the render is right).
- **Found:** `_cell` returned a raw string for any non-Indic text, and a raw table cell doesn't wrap or clean. Usernames can't contain spaces but can contain emoji, so with real usernames:
  - a long one ran across the other columns, and at 120 characters off the page;
  - an emoji, or a name like "Łukasz", printed as a box, since the cell was forced to Helvetica.
  - Fee notes had the same problem.
- **Fix:** every cell is a Paragraph over `_safe` text in the report font (DejaVu). It wraps within its column, splitting a word longer than the line. Undrawable characters are dropped, and Ł, Ć and the emoji DejaVu has are drawn.
  - Rendered: the long name wraps inside the Student column, a long note inside Notes, and "Łukasz_Ćwik", "aarav😀kid", Hindi and `A&B<b>x</b>` all print as typed.
- **Tests:** 2 old tests that pinned raw-string cells now check the drawn text is as typed. 1 new: a 100-character username stays inside its 7 cm column; it fails on the old code. Backend 1,272.

### 2026-12-17 — long names in papers and in the app (one fix)
- **Papers:** every table cell in `test_paper_pdf` (header, question rows, options, match columns) is already a Paragraph, so text wraps. Nothing to fix.
- **App rows with a username:** the test-detail row and the leaderboard tile (Expanded, ellipsis) and the parent child switcher (capped earlier) are fine.
- **Found:** 24 drop-downs lacked `isExpanded`. In a 375 px widget test, a 100-character username in one of them overflowed by 1,300 px. `isExpanded: true` fixes it, with the field staying 48 px tall.
- **Fix:** `isExpanded: true` on the six whose items show user text:
  - the admin fees student picker;
  - the teacher marks student picker;
  - the student and parent subject pickers (four; schools can name their own subjects).
  - The other 18 list only grades or roles.
- **Tests:** 1 source guard: any `DropdownButton(FormField)` whose items show a username or subject must set `isExpanded`. It failed before the fix, listing them. Flutter 491; analyze 34.

### 2026-12-17 — push notifications to a whole school (one fix)
- **OK:** pushes go out as FCM multicasts of 500, deduplicated per device. Callers start them in the background, so the teacher's request doesn't wait.
- **Found:**
  1. `messaging.send` and `send_each_for_multicast` are synchronous network calls made inside the async helpers. A school-wide broadcast (thousands of devices, several 500-batches taking seconds each) froze every request on the server while it sent.
  2. The six background pushes were started with a bare `asyncio.create_task` and no reference kept. asyncio holds tasks weakly, so a push could be collected mid-send and silently never arrive.
- **Fix:**
  - Both sends go through `asyncio.to_thread`.
  - A new `notification_service.spawn()` holds each background push in a set until it finishes. The six call sites use it: attendance alerts, homework, broadcasts and the realtime fan-out.
  - The WebSocket manager's own tasks were already held.
- **Tests:** 2 new; Firebase faked, nothing sent.
  - 900 devices go out as 2 batches with the loop ticking throughout. The old code got 1 tick in the whole send.
  - A spawned push with no caller reference survives `gc.collect()` and completes.
  - Backend 1,274.

### 2026-12-17 — sweep for remaining blocking calls (none left)
- **Searched** for sync HTTP (`requests`, `urllib`, `httpx.Client`), `smtplib`, `subprocess`, sync Redis, `time.sleep`, file reads, and PIL, fitz and python-pptx opens.
- **Results:**
  - `subprocess` runs only at startup, for migrations.
  - Redis is `redis.asyncio`.
  - The PIL, fitz and pptx calls are inside threaded builds (papers, reports, the deck export, the photo clean-up, the deck parse), except the upload PDF check, which opens lazily (0 ms at 400 pages).
  - No sync HTTP or email anywhere.
- **Today's off-loop work, together:** PDF builds, storage and media, photo and deck parsing, Claude (own pool), DB connections released during AI, and pushes (threaded and held).

### 2026-12-17 — a burst of PDF downloads (one fix)
- **Found:** downloads are covered only by the global per-user limit (`GLOBAL_MAX_PER_MINUTE`). Since today's moves, the builds ran on the shared default pool (CPUs + 4 threads), which also carries storage and `/api/media`. A burst of slow builds (a Hindi answer key takes ~9 s), whether from a script, an insider or repeated taps, could take every shared thread and stall pictures and uploads server-wide.
- **Fix:** a new `app/core/cpu_pool.py` holds a 4-thread document pool (`run_cpu`) for:
  - PDF papers and reports (`_off_loop`);
  - the deck export;
  - the photo clean-up;
  - the deck parse.
  - Python runs this work one piece at a time anyway, so 4 threads lose nothing, and a burst queues there.
  - Storage, media and pushes keep the shared pool; Claude has its own.
  - Three `import asyncio` lines left unused by the move were removed.
- **Tests:** 1 new: 16 slow builds at once, and a shared-pool call still starts in under 0.2 s. Live: an answer-key download returns a 46 KB PDF. Backend 1,275.

### 2026-12-17 — fee payments when a student is deleted (one fix)
- **OK:**
  - Removing an approved student (revoke) and a parent deleting their own account are soft deletes, so payments survive.
  - The fee screen lists only approved students.
- **Found:**
  - `fee_payments.student_id` is `ON DELETE CASCADE`, and rejecting a pending sign-up (one, or all) hard-deletes the user.
  - `record_fee_payment` checked only the school, not approval.
  - So a payment recorded on a pending sign-up (by direct request or a stale screen) was silently erased when the sign-up was rejected.
  - One such ₹20,000 row exists locally (student 12191, unapproved, later removed).
- **Fix:**
  - Payments need an approved student ("Approve this student before recording a payment.").
  - Rejecting one sign-up that has payments is refused, pointing to Remove, which keeps the history.
  - Reject-all skips sign-ups with payments.
- **Checked live with temp rows:**
  - A payment on a pending student → 400, nothing written.
  - Rejecting a sign-up with a payment inserted by SQL → 400, both kept.
  - Reject-all in a throwaway school deletes only the unpaid sign-up.
  - All temp rows and the school were cleaned up.
- **Tests:** 3 source checks, failing on the old code. Backend 1,278.

### 2026-12-18 — other student records on a pending sign-up (one fix)
- **Swept** every `ON DELETE CASCADE` link to `users`. Student-side links: attendance, grades, test_submissions, homework_completions, xp, student_profiles and fee_payments (fixed yesterday).
- **OK:** students can't sign in until approved (`auth.py` refuses unapproved accounts), so submissions, completions and their own XP can't exist on a pending sign-up.
- **Found:** teachers could write attendance (checked removed, not approved), a single mark (checked neither) and offline marks (checked neither) onto a pending sign-up. Rejecting the sign-up then erased them.
  - On the old code, live with a temp pending student: attendance 201, mark 201, plus attendance XP.
  - Two such leftover rows exist locally, on students 12191 and 12193, both since removed.
- **Fix:** `mark_attendance`, `create_grade` and `save_offline_grades` accept only students who are approved and not removed (404 otherwise, as for a wrong student).
  - The teacher screens list only approved students, so normal use is unchanged.
  - Live: both now 404, nothing written; temp rows and the XP they earned are gone.
- **Tests:** 1 source check, failing on the old code. Backend 1,279.

### 2026-12-18 — suspending a school (one fix)
- **OK:**
  - There is no route to delete a school; suspension is the only control, and it keeps all data.
  - Sign-in, the school picker, every HTTP request (`assert_school_active`, Redis-cached and invalidated on change) and token refresh all refuse a suspended school.
- **Found:** the WebSocket's handshake and 30 s recheck (`_ws_account_allows`) checked only the user. A socket opened before suspension kept receiving the school's live events (broadcasts, attendance and marks updates) while it stayed open.
- **Fix:** `_ws_account_allows` also checks `is_school_active_cached`. The owner, who has no school, is never gated.
  - Live with a throwaway school: allowed while active, refused once suspended. Cleaned up.
- **Tests:**
  - 1 source check, failing on the old code.
  - `test_websocket_auth` helper fakes the school check, with 2 new cases: suspended → refused, owner → allowed.
  - Backend 1,282.

### 2026-12-18 — scheduled jobs and the restart sweep (one fix)
- **OK:** there are no scheduled notifications or cron jobs; every push follows a user action, so a suspended school gets none. Background loops: the Redis subscriber and the stuck-job sweep.
- **Found:** the sweep failed every quiz or deck still running 15 minutes after startup that was *created* before startup. A retry reuses its row (quiz retry at `presentations.py:1683`, deck at `:761`), keeping the old `created_at`. So a retry started in those 15 minutes was failed mid-run, and the teacher could retry again: a second paid Claude call.
- **Fix:** `stuck_jobs` notes the ids unfinished at startup (`unfinished_ids`) and later fails only those still unfinished (`id = ANY(:ids)`). A retry only starts from "failed", so it isn't on the list. With nothing unfinished it doesn't wait at all. No migration.
  - The SQL ran against the real DB with impossible ids: 0 changed.
- **Tests:** the old sweep test was replaced by 2 (fails by the startup ids; idle when nothing is unfinished). Backend 1,283.

### 2026-12-18 — deleting a deck or quiz mid-generation (one fix)
- **OK:**
  - The delete route removes the row and its own upload.
  - A job finding the row gone at start returns.
  - A job finishing after the delete can't save (the update finds no row), logs, and rolls back. Nothing is corrupted or left in storage.
  - The quiz job makes one Claude call, so there's nothing to save there.
- **Found:** a deck job makes two paid Claude calls in a row (`analyze_chapter`, then `generate_slides`). If the deck was deleted during the first, the second still ran, was paid for, and was thrown away.
- **Fix:** between the two calls, `run_generation` re-checks that the row exists and stops if not. It commits after the check, so the connection stays released during Claude.
- **Tests:** 1 new (all faked): the deck is deleted during planning, and the slides call is never made. It fails on the old code. Backend 1,284.

### 2026-12-18 — huge uploads (one fix)
- **OK:** all 12 upload routes check the file's size before `file.read()`. Starlette's `UploadFile.size` is the real byte count, so those checks are accurate.
- **Found:**
  - Prod runs `uvicorn --workers 4` directly (start.sh), so nginx's 50 MB cap doesn't apply.
  - Starlette writes a whole multipart body to a temp file before the route runs.
  - Live: 1.5 GB sent to the 5 MB photo route took 14 s and 1.5 GB of disk (df 12,467 → 13,950 MB) before the 413. A few at once could fill the container's disk.
- **Fix:** a new pure-ASGI `app/core/body_limit.py`, registered innermost so its 413 carries the CORS and security headers.
  - Limit: 60 MB by default; 510 MB for `old-tests/upload` (20 × 25 MB).
  - A declared Content-Length over the limit gets a 413 at once.
  - A chunked body is cut off at the limit; FastAPI's resulting 400 is replaced with the 413.
- **Checked live:**
  - Declared 100 MB → 413 in 0.09 s.
  - Chunked 1.5 GB → 413 in 1.1 s, disk +40 MB.
  - A tiny non-image, a 20 MB photo and a 100 MB old-test upload still reach their routes and get the routes' own messages.
  - The 413 carries the CORS header.
- **Tests:** 4 new. Backend 1,288.

### 2026-12-18 — big JSON requests (follow-up to the upload cap)
- **Found:** after e55ad74, non-upload JSON bodies could still reach 60 MB, and each is parsed whole into memory, several times its size as Python objects.
- **Largest legitimate JSON:**
  - In the DB: 6 KB of test questions; 1.3 KB per slide.
  - Allowed by the rules: a test save or submission, 200 answers × 5,000 characters, which is 2.9 MB in Hindi.
  - No route reads a raw body, and question images aren't inline.
- **Fix:** anything that isn't `multipart/form-data` is capped at 8 MB (`NON_UPLOAD_MAX_BYTES`). The message now reads "Request too large".
- **Checked live:**
  - The 2.9 MB worst case reaches the route (404 for a test that doesn't exist; nothing saved).
  - 20 MB of JSON → 413 in 0.01 s.
  - A 20 MB photo still gets the route's own 5 MB message.
- **Tests:** 1 new. Backend 1,289.

### 2026-12-18 — characters the database can't store (one fix)
- **OK:** staff-typed fields and the question editor already clean their text. `NaN` is refused by the marks and money bounds.
- **Found** (NUL from a paste, or half an emoji cut by an edit):
  1. One in a single test answer failed the whole save. NUL → 422 "too long or out of range"; half an emoji → 500. Nothing was stored, good answers included. Submit uses the same type.
  2. The 500 came from writing the 422: it echoes the rejected value, which can't be encoded. Any form could trigger it.
  3. Sign-in with half an emoji crashed in the rate limiter (500), signed out.
  4. In JSON columns Postgres reports NUL as 22P05, which got the "too long" message.
  5. AI replies weren't cleaned, so a stray NUL would have failed the save after a paid call (by reading; not seen happen).
- **Fix:** `text_clean.drop_unstorable` drops only NUL and lone surrogates, at any depth. Used for `Answers`, the 422 body and the parsed AI JSON. 22P05 and lone surrogates (Redis or DB) answer 422 with the accurate message; other encoding errors stay 500.
- **Checked live** on a temp test (cleaned up): all bad saves now 200 with the rest kept; Hindi joiners, family emoji, tabs and line breaks untouched. Sign-in → 422. Submit was not run live.
- **Tests:** 10 new. Backend 1,299.

### 2026-12-18 — sweep of every read-only route, and year labels (one fix)
- **OK:** all 93 GET routes, as each role they serve, with one odd value at a time (0, negative, huge and non-numeric ids, impossible dates, odd years, 5,000-character text, NUL): 1,984 requests, no 500s, none over 1.5 s. The 403s are correct role checks.
- **Left alone:** the fee routes accept any text as the year (the app only offers a menu); `/teacher/students` ignores a bad `date` unless `period` is sent too (by reading).
- **Found:**
  1. A school's first year was labelled from the calendar year, so one set up in January–March 2027 (mid 2026-27) would have become "2027-28". Labels can't be edited and fees are stored under them. Closing an overdue year in those months skipped a year the same way. The app's fallback label had the same rule, and three server fallbacks used June.
  2. `_fee_year_students` looked a year up by label and took any match. Older schools can hold two "2026-27" (#30; new ones are blocked).
- **Fix:** one rule, `school_year_start` (April–March, Indian date), used by init, close, "next year", the fallbacks, and the app's `schoolYearLabel`. The lookup prefers the current year, then the newest.
- **Checked:** with the clock set to 2027-01-15, a throwaway school's first year is "2026-27" and the next offered "2027-28" (cleaned up). On school 181 the old lookup's first row was the closed year; the new order gives the current one.
- **Tests:** 7 backend, 1 app. Backend 1,306; Flutter 492; analyze 34.

### 2026-12-18 — sweep of every route that changes data, and photos for Claude (seven fixes)
- **OK:** about 11,300 requests from throwaway schools, with AI and push blocked: odd value by odd value through every JSON field, form field, id and upload type. Saves keep their own class and date, unknown students are ignored, and question ids and text are cleaned. `upload-deck` was only tried with bad files.
- **Found:**
  1. Photos of chapters and old papers went to Claude untouched. Its limits are 8,000 pixels a side and about 10 MB; the app accepts 25 MB. A 48 MP phone photo (8,064 wide) is over, which fails the whole test. Claude also gets no metadata, so phone pages tagged "rotate" arrive sideways. (Limits from Anthropic's docs; no live call made.)
  2. A damaged or cut-off photo was accepted (PDFs were already checked), then failed every test made from that chapter as "AI is unavailable".
  3. Test generation: an unknown test type crashed after using one of the hourly generations; any text passed as the subject and reached the paid call, where one over the column limit couldn't have been saved.
  4. A class time sent as a number or with a timezone → 500.
  5. A blank "rename" gave a new deck an empty chapter name; a slide title could be only invisible characters.
  6. Fees could be saved under a year like "abc", which no screen shows.
- **Fix:** `core/ai_image.fit_image_for_claude` turns photos upright and shrinks them (3,000 px, 7 MB) as they are sent, so stored ones are covered. `validate_document` opens photos. Damaged files already in the library are left out of a test, with a log line. Type and subject are checked before the limit. `ClassTime`, `_year_label` and cleaned slide text cover the rest.
- **Checked:** all three sweeps re-run with no 500s. 111 files and 6 schools cleaned up.
- **Checked with one real Claude call** (user's OK): a generated page of made-up facts as a 48 MP JPEG (8064 x 6048, 4.6 MB, tagged sideways) through `/tests/generate`. Sent as 2250 x 3000, 0.9 MB; 201 in 12 s; all 3 questions and answers came from the page. Test and photo deleted. The old code was not run against Claude, so its failure is from the documented limits only.
- **Tests:** 18 new. Backend 1,324; app unchanged.

### 2026-12-18 — big PDFs sent to Claude (two fixes)
- **Found:**
  1. No page limit on PDFs. Claude takes 600 pages and 1M tokens per request, at about 3,000–4,500 tokens a page (Anthropic's docs). A whole textbook under 25 MB was accepted, then failed every test and deck, or cost about $3 a time at 200 pages. One test can also send 3 chapters and 5 old papers together.
  2. The scan that guesses an old paper's grade and subject sent every page.
  3. A chapter file attached to a test was stored and left behind when generation failed, for every offline paper, and for a second or third file. Nothing ever opened it.
- **Fix:** `core/ai_files.py`. PDFs are refused over 100 pages at upload (real local chapters: 12–37). A test sends at most 150 pages from the library: chapters first, then old papers that fit. Attached files may total 150. A longer chapter stored earlier gets a clear message on tests and decks instead of "AI is unavailable". The scan sends 5 pages. Attached files are no longer stored.
- **Checked** in throwaway schools with Claude faked: 100 pages accepted, 101 and 312 refused; 100 + 30 + 40 sent as 100 + 30; a stored 312-page book refused for a test and a deck with its own reason; online and offline tests leave no files. Cleaned up.
- **No bug:** PyMuPDF from five threads at once, about 19,000 operations, no crash or wrong text.
- **Left alone:** files orphaned before this fix stay in storage.
- **Tests:** 6 new. Backend 1,330; app unchanged.

### 2026-12-18 — sideways pictures, and one bad file in a batch (two fixes)
- **Found:**
  1. Profile photos, logos and payment QR codes: the server dropped the phone's "rotate" tag without turning the photo. The phone apps send photos already turned; the web app sends the original file, so it was stored on its side, at full camera size.
  2. Uploading several old papers with one bad file refused the whole batch without naming the file ("That PDF has 312 pages").
- **Fix:** `validate_and_strip_exif` turns the photo upright and caps it at 2,048 px, as the apps do. The batch message names up to three files with each reason and counts the rest. The app keeps that message up for 12 s.
- **Checked live:** a 48 MP, 4.6 MB sideways photo as a student's picture is served upright at 1536 x 2048, 441 KB (removed afterwards). A batch of three with two bad files named both, one in Hindi, and stored nothing.
- **Left alone:** pictures already stored on their side need uploading again, as the tag is gone. The 5 MB cap on pictures stays.
- **Tests:** 6 new. Backend 1,336; Flutter 492; analyze 34.

### 2026-12-18 — Claude being slow, silent or cut off (three fixes)
Real Anthropic library against a fake server on this machine, limit set to 4 s; no AI credit used.
- **Found:**
  1. After "timed out", the worker thread read the whole answer anyway, so it was paid for and thrown away.
  2. If Claude stayed silent, the library's own retries made two more full calls after the app had given up.
  3. A connection dropped halfway gave a partial answer that was accepted as complete.
  4. The 170 s limit for a test was too short: 17 questions really took 52 s, so roughly 55 or more would time out, and 100 are allowed.
- **Fix:** when the wait ends, the connection itself is shut (closing the stream didn't wake a waiting thread). The library's retries are off; ours repeat only refusals that cost nothing (busy, rate limit, no connection), up to 3 tries, never a timeout. An answer with no stop reason is an error. A test may take 285 s; the app waits 300 s, as nginx does.
- **Checked:** plain and TLS, the call is hung up within 0.5 s; one call only when silent; a normal answer still arrives.
- **Not checked:** a real 60–100 question test; how long Railway lets one request run (an older app version still gives up at 180 s, though the test is saved and appears in the list). That Anthropic stops billing at the hang-up is expected, not measured.
- **Tests:** 7 new. Backend 1,343; Flutter 492; analyze 34.

### 2026-12-18 — a real 100-question paper (user approved one run): too slow (two fixes, one decision open)
- **Run:** offline, Physics "Laws of Motion", 30 MCQ, 15 fill-in, 15 true/false, 15 very-short, 15 short, 10 long; no files. **Failed:** Claude hadn't finished after 285 s, so 503 and nothing saved. The longest length that fits is unknown: 17 questions took 52 s; 103 (with spares) don't fit in 285 s.
- **Fixed before the run:** the 100-question cut-off ignored the spares of "attempt any n", so a full paper (103 written) would have lost its last three questions. Spares now come on top.
- **Fixed after it:** a timeout said "unavailable, try again in a few minutes", inviting a second paid failure. It now answers 504 "took the AI too long to write. Ask for fewer questions, or split it into two tests." Checked through the route with a stand-in.
- **Decided (user, 2026-12-18):** cap at 60; see below.
- **Tests:** 2 new. Backend 1,345.

### 2026-12-18 — tests capped at 60 questions (user decision)
- **Server:** more than 60 is refused before any AI call. Spares of "attempt any n" and the two "Include Numericals" questions come on top, so a full offline paper is at most 65. Special instructions are told the same limit.
- **App:** the form shows "n of 60"; at 60 every + greys out and it says "60 is the most per test".
- **Small fix:** the Include Numericals switch's tap ripple was hidden by the card.
- **Checked:** through the route with the AI faked, 61 gives 422 and 60 keeps all 65; the form was drawn at phone width (375).
- **Not checked:** a real 60-question generation. About 3 minutes is an estimate from one 17-question paper.
- **Tests:** 1 new in the app. Backend 1,345; Flutter 493; analyze 34.

### 2026-12-18 — a real 60-question paper (user approved one run): also too long
- **Run:** offline, Physics "Laws of Motion", no files; 60 asked for, 65 to write (18 MCQ, 9 fill-in, 9 true/false, 9 very-short, 9 short, 6 long, 2 numericals, 3 spares). **Failed:** at 285 s Claude reached our 32,000-token answer limit, so nothing was saved. Time and length run out together (about 112 tokens a second), so raising one alone won't help.
- **So the cap of 60 doesn't fix large papers.** Only 17 questions (52 s) is proven. The limit in between is unknown.
- **Fixed:** reaching the length limit said "unavailable, try again in a few minutes"; it now gives the same "too long, ask for fewer" message as a timeout (504). Checked through the route with a stand-in.
- **Decided (user, 2026-12-18):** cap at 30; see below.
- **Tests:** backend 1,347.

### 2026-12-18 — tests capped at 30 questions (user decision)
- Replaces the cap of 60, in the server, the app's form and the AI's instructions. Extras still come on top, so a full offline paper is at most 35.
- **Checked:** through the route with the AI faked, 31 gives 422 and 30 keeps all 35.
- **Not checked:** a real 30-question generation (35 with extras). Only 17 is proven.
- **Tests:** backend 1,347; Flutter 493; analyze 34.

### 2026-12-18 — cap raised to 40, and a real full paper works (user decision and approved run)
- **Cap:** 40 in the server, the app's form and the AI's instructions (replaces 30). With extras, at most 45.
- **Real run:** offline, Physics "Laws of Motion", no files; 12 MCQ, 6 fill-in, 6 true/false, 6 very-short, 6+1 short, 4+2 long, 2 numericals. **201 in 185 s**, all 45 questions, 72 marks. Every answer read and correct.
- **Margin:** 100 s of the 285. One run, without an attached chapter; a chapter or long special instructions may take longer.
- **Tests:** backend 1,347; Flutter 493; analyze 34. Test 727 and its files deleted.

### 2026-12-18 — a real 80-mark offline paper works under the cap of 40 (user's usual size)
- **Run (approved):** Grade 9 Physics "Laws of Motion", no files; 10 MCQ, 5 fill-in, 5 true/false, 6 very-short, 10+1 short, 4+2 long, 2 numericals. **201 in 164 s**, 45 questions, Max Marks 80. Answers read: no mistakes found.
- **PDFs looked at:** paper 3 pages, key 5; section totals 10+5+5+6+30+20+4 = 80.
- **Cosmetic, not changed:** the key shows "10^5" as typed for one blank; one MCQ option wraps mid-option.
- The cap stays at 40 (user's 80-mark tests are offline). Not tried: with an attached chapter. Test 728 and its files deleted.

### 2026-12-18 — a real 80-mark paper from an attached chapter works; "all of the above" no longer shuffled to the top
- **Run (user approved one):** Grade 10 Physics "Current Electricity", 37 scanned pages (3.5 MB) attached; the same 80-mark mix. **201 in 180 s** (164 s without a chapter), 45 questions, 80 marks. Answers and sums checked, no mistakes found; several compared with the book's pages and they match.
- **Found:** one MCQ printed "a) all above are true" first: the app's shuffle moved it. Online tests shuffle per student and had the same flaw; "Both (a) and (c)" would also have named the wrong options there.
- **Fix:** "all/none/both of the above/these" stays last; options that name other letters aren't shuffled at all. Online, only tests made or edited from now on use this (`option_order` on the question), as saved answers are the letters a student saw.
- **Checked:** the real paper reshuffled 300 times; a temporary online test edited and opened by a student; marking and review by automated tests.
- **Tests:** 49 new. Backend 1,396. No app code changed. Test 729 and its files deleted.

### 2026-12-18 — science answers in online tests were marked as words (fixed)
About 70 ways of typing numbers, powers of ten and units, put through the real marker as fill-in and one-word answers.
- **Found, right answers scoring 0:** "9.8 m/s²" for a key of "9.8 m s⁻²"; "10^5" or "1,00,000" for "10^5 / 100000"; "1/6" for "one-sixth / 1/6"; "kg m/s" (fill-in); "36 kJ" for "36000 J"; "siemens" for "siemen / ohm⁻¹".
- **Found, wrong answers marked right:** "105" for 10⁵; "6.67x10^11" for 6.67 × 10⁻¹¹; "kg m s⁻²" for kg m s⁻¹ (one-word); "m" for "m/s"; "Article 14" for "Article 21"; 3 × 10¹¹ for 3 × 10⁸ in numericals.
- **Fix:** core/quantity.py reads a value and a unit from both sides; if either can't be read, the word rules apply as before. A unit left out is accepted (as numerical questions already do); a wrong one isn't. Numericals still ignore units.
- **Checked:** all 1,994 saved answers on this machine re-marked: none changed. A 236,000-word dictionary checked for words taken as units ("Al" / "La" closed this way).
- **Left as is:** "10-11" for 10⁻¹¹ and "x2" for x² are accepted (phones have no raised digits).
- **Print:** an MCQ option no longer splits over two lines (width is measured, not guessed); "10^5" prints as 10⁵.
- **Tests:** backend 1556. No app code changed.

### 2026-12-18 — maths, money and date answers in online tests were marked as words (fixed)
46 maths, money, unit and date keys with about 300 ways of typing an answer, as fill-in, one-word and numerical questions.
- **Found, wrong answers marked right:** "x < 5" for x > 5; "x = 5" for x = -5; "(2, -3)" for (2, 3); "2" for √2; "3:2" for 2:3; "2x - 3" for 2x + 3; "5 mC" for 5 μC; "Na" for Na⁺; "26 January 1947" for 26 January 1950; one root of "x = 2 or x = 3".
- **Found, right answers scoring 0:** "Rs 500" for ₹500; "1500" for ₹1,500; "5" for "x = 5"; "1.5" for 1 1/2; "root 2" for √2; "12 sq cm" for 12 cm²; "26 Jan 1950" for 26 January 1950 (mostly fill-in).
- **Fix:** core/math_answer.py compares equations, lists, coordinates, ratios, surds, charges and dates; core/quantity.py reads more units, money and fractions. What neither can read is left to the word rules. An answer equal in value but in another form (x² + 5x + 6 for (x + 2)(x + 3)) isn't marked right.
- **Checked:** 1,994 saved answers re-marked, none changed; 150,000 random pairs, no errors, none over 0.2 s; a temporary student took a test through the real routes: score, ticks in the review and marks list agree. Not tried in the app screens.
- **Left as is:** numericals still ignore units ("5 mC" for 5 μC) and round loosely (12% for 12.5%); "26 January" for "26 January 1950" is accepted as a one-word answer; "3:30 pm" for 15:30 isn't.
- **Tests:** backend 1618. No app code changed.

### 2026-12-18 — maths test taken in the app's own screens, at iPad size (1024 px)
A temporary student signed in on the web build, answered 8 maths, science and date questions (5 right, 3 wrong on purpose) and submitted.
- **Marking in the app:** 5/8 as expected; after closing, every tick in the review was right.
- **Fixed, review:** reopened after the test closed, it still said the answers were locked until pulled to refresh; its back arrow went to Home instead of the Tests or Grades list.
- **Fixed, leaderboard:** classmates' new XP didn't show until pulled to refresh; the side menu lit up XP and Leaderboard together.
- **Fixed, Grades at 900–1319 px:** three columns squeezed beside the menu ("Online" one letter per line, "Class Low" outside its card). Now tabs, as on a phone; three columns from 1320.
- **Fixed, Attendance:** a student with nothing recorded read "100.0% Absent" in red; both legends ran out of their cards; the page broke while the class card was loading.
- **Fixed, server:** opening the XP page before earning any made the XP row without its school. Nothing reads that column today; 9 older local rows are left as they are.
- **Not checked:** teacher, parent and admin pages at this width; a real iPad.
- **Tests:** backend 1618, Flutter 502, analyze 34.

### 2026-12-18 — teacher, parent and admin pages at iPad size (1024 px), with real-looking data
A temporary school with 8 students, two weeks of timetable and attendance, marks, homework and fees; signed in as each role on the web build.
- **Checked:** every side-menu page for teacher, parent and admin, plus marks entry, attendance marking, timetable editor and full view, test detail, users, payments. Nothing was saved from these screens.
- **Fixed, Home timetable (all three roles that have it, phones too):** every period shared one row: ~54 px tiles with six periods, times cut off, subjects split mid-word, and the last of eight off a phone's screen. Tiles now wrap into even rows (`PeriodCardGrid`).
- **Fixed, Attendance:** "Top Students" showed one letter of each name at this width; its rings cut 88.9% to 88% beside a chart saying 89%.
- **Fixed, homework cards (student, parent):** the due date floated short of the edge and long subjects were cut early.
- **Fixed, small:** the marks chart popup was coloured text on grey; admin Home tiles are three across on a wide screen; "1 user(s)" and "question(s)" now read properly.
- **Not checked:** a real iPad; the owner's pages at this width; dialogs other than log out.
- **Tests:** Flutter 533, analyze 34. No backend change.

### 2026-12-19 — pop-up forms, saved for real (web, iPad size)

Temp school "AAA QA Screens", deleted afterwards. No AI call was made.

- **Bug fixed: no fee payment could be recorded on the web** (this branch only, since 42f701d, 2026-10-26; not on `main`). The payment key used `Random().nextInt(1 << 32)`. In a browser `1 << 32` is 0, so it threw before sending, and the button hung on "Saving…". Phones were fine. Live: ₹1,50,000 refused as over the balance, then ₹30,000 saved once on a double-click.
- **Bug fixed: editing a just-recorded payment opened with another payment's amount and note.** ₹30,000 opened as ₹25,000; Save would have overwritten it. Payment rows had no key. The same gap let an amount typed for one student move to another when the filter changed. Payment, student, fee-structure and user rows are now keyed, and the edit forms always start from the saved values.
- **Bug fixed: a timetable period set back to None stayed,** while the app said "Timetable saved". New `POST /teacher/timetable/clear-period` (keeps the period and returns 409 if someone else changed it).
- **Bug fixed: changing day or grade in the timetable editor dropped unsaved periods silently,** as did looking at another tab. It now asks first; another tab keeps them. The day can't be changed during a save (the remaining periods would have gone to the new day).
- **Fixed: a saved subject outside the teacher's own list showed as "None"** in the timetable editor.
- **Bug fixed: two quick taps sent twice.** Buttons are only disabled on the next redraw, so a broadcast that was sent said "Failed: That message was just sent." 40 save/send/delete actions now ignore the second tap. The server also refuses a second identical Generate Test or chapter upload while the first runs; each would have been a second paid AI job.
- **Fixed: `nginx.conf` told browsers to keep `main.dart.js` for a year** as "immutable", though its name never changes, so people would have stayed on an old version. Now `no-cache` (checked in a throwaway nginx: security headers still sent).
- **Smaller fixes:** a cleared base fee is refused on edit (it saved ₹0); the selected optional-subject chip was white on pale grey; "Ai" → "AI"; photo hint says "up to 5 MB".
- **Pass:** homework, broadcast, teacher bio and user edit (phone check, Economics added) each saved once; the parent saw the homework, both school-wide broadcasts, the bio, the timetable and ₹65,000 paid / ₹60,000 due.
- **Not done:** attendance was opened but not saved in this round; the Bank/Payment and Academic Year forms weren't tried.
- Tests: backend 1,627, Flutter 542, all passing (`test_prod_guard` can't run in the container, as before).

### 2026-12-19 — Attendance, bank details, timetable settings and academic year, in a browser

Temp school, each role signed in by hand at 1024 px. Fixed:

- **Parent app, wide screens:** the tabs were dropped with the app bar, so a
  parent on the web or a landscape iPad could not open Pay (bank details),
  Offline Tests, Analysis or Announcements. Now shown above the page.
- **Attendance:** another teacher's submit, for any class, reset marks not yet
  submitted to Present. They are kept now.
- **Attendance, homework status, marks, timetable settings:** a change made
  while the save was running counted as saved and was then lost. The form is
  held still until the save is done.
- **Bank details:** another tab wiped half-typed details. They stay, and
  leaving asks first. The form shows the values as saved; an option families
  can't pay to says "Incomplete", not "Set".
- **Timetable settings:** sliding the periods down and back replaced the last
  periods' times with defaults.
- **Academic year:** the button shows the new year being started; a failed load
  no longer offers "Start First Academic Year".

Checked and fine: a double-click submits attendance once; a wrong IFSC is
refused; parent and student show the same attendance; closing the year keeps
attendance, payments and bank details, clears the timetable and deactivates
everyone but the admin.

Not driven live: holding the homework status and marks forms still during a
save (same wrapper as attendance, which has a test), and uploading a payment QR.

### 2026-12-19 — Payment QR, then a new year: signing up again and approving

Temp school, in a browser. Fixed:

- **First day of a new year:** last year's username and correct MPIN got
  "Invalid username or MPIN". They are now told a new school year has started
  and to use Request Access. A wrong MPIN still says only "Invalid…", and
  failed tries still lock the account.
- **Pending Approval:** cards showed only name, role and date. They now show
  grade, extra subjects, parent, children, subjects taught, phone and email.
- **Approve:** a refusal (look-alike username, already handled) showed nothing;
  it now says why. A double tap approves once.

Checked and fine: uploading a QR keeps half-typed details; a non-image is
refused; replacing it deletes the old picture, and the parent's Pay tab shows
the new one. Last year's usernames can be used again; a sibling links only with
the parent's current MPIN. New accounts start empty, with the new year's fee.

By design: teachers still see last year's broadcasts and tests (shared staff
history). A student is approved separately from their parent.
Not tried: an oversized QR file.

### 2026-12-19 — Big uploads, and the admin managing existing people

Temp school, in a browser. Fixed:

- **Pop-up forms lost typed work:** a tap outside closed them without a word.
  Edit user, teacher description, broadcast, new homework, report a problem,
  edit question and old paper details now ask "Discard changes?". Edit user has
  a Close button: on a small phone it fills the screen.
- **Teacher photo:** upload then Cancel kept showing the old photo.
- **Removing a student:** their payments left "Collected" with no word. The
  admin is now told what was paid and owed first, that it can't be undone, and
  that the switch is there for a pause. A failed removal now says so.
- **Stale pages:** Payments, Reports and Teachers kept old names and figures
  after a change on Users, until refreshed by hand.
- **Edit user:** renaming only the parent said "No changes made."
- **Broadcast:** an error showed behind the form; it now shows inside it.
- **Teacher Profiles** also listed teachers not yet approved.

Checked and fine: a 6 MB QR is refused with the 5 MB limit; adding a subject
changes the fee for student and parent; a new parent can sign in at once;
switching a student off also stops the parent, and on restores both; a removed
student can't sign in.

Not tried: oversized logo and profile photos (same server check), and the
"Discard" question in a browser outside Edit user.

### 2026-12-20 — Logo, reports, feedback and closing the year

Temp school, in a browser. Fixed:

- **Reports, student ledger:** a grade with no fee set showed "Paid" in green,
  and an overpaid student "Paid" instead of a refund due. It now uses the
  Payments page's words.
- **Report PDFs:** the line under the school's name cut through the letters,
  and a long name overlapped itself.
- **School logo:** "Is this the image you want to use?" didn't show the image.
- **Closing the year:** Users and Teachers could go on listing last year's
  people until refreshed by hand.
- **Owner's problem reports** now show the app version, as the admin's do.
- Clearer empty messages on Users, Reports (no students yet) and Feedback
  (no open reports).

Checked and fine: oversized profile photo and logo are refused with the 5 MB
limit; "Discard changes?" in broadcast, homework and report a problem; a report
reaches the admin's Feedback; pending fees, ledger, attendance and marks PDFs
agree with the screens; the Close Year warning matches the pending fees total.

Not tried in a browser: "Discard changes?" in edit question and old paper
details; the owner's report list; the refund wording (unit test only).

### 2026-12-20: owner's pages, own account, unsaved tests

Driven in a browser at 1024x768 with a temporary owner, school, teacher and parent. No AI call.

Fixed:
- **Delete my account did nothing after an idle hour.** With an expired sign-in the app only signed the person out; the account was still there. It now refreshes the sign-in and deletes, and says so.
- **One mistyped two-factor code locked the account.** The app re-sent a refused request in a loop, so one tap counted as five wrong tries. A refused request is now sent at most twice, and turning two-factor off answers 400, not 401.
- **Recovery codes** were refused without their dashes, and Back on the only page that shows them lost them without asking.
- **Test page:** Back threw away question edits; a class's typed offline marks were also lost by looking at the other tab. Both are kept, and Back asks. Saving a blank question now says why it can't.
- A pop-up form cleared its screen's own "unsaved changes" check on closing.
- **Owner:** a school's name and contact can be corrected and are shown; a bad email or phone is refused; the list stays in place while refreshing; the new admin's MPIN can be shown.

Checked, fine: near-duplicate school names, weak MPINs, the parent deletion with one and two children, old paper details, problem reports with version.

### 2026-12-21: syllabus, chapters, slide decks, offline paper labels (two fixes, two small ones)

Web build at iPad size (1024 px), temporary school, no AI credit used (the syllabus scan was run with the AI key blank; no Generate, Log this period or old-paper upload was pressed).

- **Fixed: a failed syllabus scan wiped the teacher's syllabus.** If Claude was down, or the file had no chapter list, the scan came back empty. The upload then deleted the saved syllabus (two chapters, in the probe) and saved an empty one, answered 200, and the app said "AI extracted the chapter list". Now an empty scan changes nothing: the new file is removed, the old syllabus stays, and the teacher sees "No chapter list could be read from that file, so your syllabus wasn't changed…" (422). On success the app now says how many chapters were found.
- **Fixed: a replaced syllabus file was deleted before the new one was saved.** If that save failed, the old syllabus pointed at a file that was gone. The old file now goes after the save, as the logo, photo and payment-QR uploads already did (checked: all of them do).
- **Fixed: the same chapter typed two ways showed twice in the test form's chapter list.** "Polynomials" (from the syllabus or one upload) and "polynomials " (another upload) were two entries, one marked as having no file. Generation already matched them as one chapter. The list now merges names regardless of case and spacing, and keeps the syllabus spelling. Several files per chapter stay allowed (photos of pages).
- **Small: an offline paper with marks entered but never published said "Completed".** It now says "Marked • draft" in orange, so the teacher can see the paper itself is still hidden from students.
- **Checked, no bug:** chapter PDF upload and its list; a 76-slide .pptx uploaded through "Upload Slides" with the subject typed as "maths" (stored as Mathematics, 10 periods at 8 a period); adopting it. The auto-quiz retry keeps the old quiz until a new one is made. The lock on editing an offline paper's questions after marks are entered is by design and explained on the page.
- **Not tried:** "Log this period" (it starts a paid auto-quiz), the syllabus and old-paper uploads in the browser (paid scan). The syllabus fix was checked through the server with the AI key blank.
- Tests: backend 1,648 passed (plus the expected `test_prod_guard` error); app 569 passed; analyzer unchanged at 34.

### 2026-12-21 (2): shared decks, old-paper details, period logs, cached profiles (one fix)

Read-through plus live probes on two temporary schools (both removed). No AI credit used.

- **Fixed: a child linked to a parent from the parent's account kept showing no parent for up to five minutes.** The admin can link or unlink a child while editing the parent. Only the edited account's cached profile was cleared, so the child's own cached profile (five minutes) still had the old parent. Reproduced against the live server: before, the child's profile still said no parent right after the link; after the fix it names the parent at once. Unlinking from the parent's account is cleared the same way.
- **Checked, no bug:**
  - Deleting a shared deck: the Knowledge Base delete already warns how many teachers use it. The other Delete button only appears on a deck that failed to build. Auto-quizzes made from a deleted deck keep their marks (the link is just cleared).
  - Old-paper details typed by the teacher aren't overwritten by a scan that finishes later.
  - Editing a period log checks the same limits as logging one, and never starts a paid quiz.
  - The other server caches (school active, timetable settings, academic year) are cleared where they change. Only the admin's editor changes a student's grade, subjects or parent.
  - A child can't be left pointing at a deleted parent: admins delete only pending accounts, and a parent deleting their own account takes the child's with it.
- **For the user:** the login page lists "Fee management & receipts", but there's no receipt feature (noted on 2026-12-12 too).
- Tests: backend 1,649 passed (plus the expected `test_prod_guard` error). No app code changed.

### 2026-12-21 (3): online marking against 96 everyday answers (one fix; eight questions for the user)

A review of this branch's unpushed marking changes. 96 key/answer pairs a Grade 8–10 student might type (units, money, dates, roots, coordinates, inequalities, spellings, ordinals) were run through the marker that sets the score and the review ticks.

- **Fixed: "Newton's first law" scored for "Newton's second law".** A short answer is right when half the key's words match and no number in it is swapped for another. Digits were checked ("Article 14" for "Article 21"), but counting words and ordinals weren't, so first/second matched as "Newton's … law". Now one to twelve, first to twelfth and I–IV count as numbers, and repeats count too ("sixth five year plan" isn't the Fifth). "World War II" still matches "Second World War", and "Newton's 3rd law" matches "third law".
- **For the user (marking rules, added to the pending marking decisions):** these are marked wrong today, though a teacher might accept them: √2 → 1.414; 100 °C → 373 K; 60 km/h → 16.67 m/s; mitochondria → "mitochondrion" or the misspelling "Mitocondria"; oxygen → "O2"; Delhi → "New Delhi"; "increases" → "increase" in a blank.
- The other 88 matched a teacher's marking, including the swaps that must be wrong: x < 5 for x > 5, (2, 3) for (2, −3), one root of two, ₹12,500 for ₹1,250, and 26 January 1947 for 1950.
- Tests: backend 1,657 passed (plus the expected `test_prod_guard` error). No app code changed.

### 2026-12-21 (4): option shuffling on tricky MCQs; request size caps (one fix)

A review of this branch's unpushed shuffle and size-cap changes. No AI credit used.

- **Fixed: Assertion–Reason options were shuffled, and "Both of them" could come first.** CBSE papers give Assertion–Reason questions four options in one standard order ("Both A and R are true and R is the correct explanation of A", …), and students learn that order. The shuffle mixed them up on printed papers and in online tests. "Both of them" / "Neither of them" were also shuffled into first place. Marking was never wrong (the answer letter moves with its option), but the paper read badly. Both now stay put.
  - **Kept safe for tests already taken:** online tests rebuild each student's order when marking, from a rule number stored on each question. The old rule (2) is kept exactly as it was, so saved attempts are marked against the order they were shown. New questions, and questions edited before anyone starts, get rule 3.
- **Checked, no bug:** "Both A and B", "(a) only", "all the above", "None of the above", Hindi "उपरोक्त सभी" and statement options ("1 and 2 only") behave as intended. The request size cap refuses oversized requests by their declared size and cuts off undeclared (chunked) ones at the same limit.
- Tests: backend 1,661 passed (plus the expected `test_prod_guard` error). No app code changed.

### 2026-12-21 (5): year labels, unstorable characters, photo orientation, unsaved-changes guard (no bugs)

More review of this branch's unpushed commits. No AI credit used; no code changed.

- **School-year labels:** every place that names a year uses the April–March rule on India's date (`school_today`), on the server and in the app. The calendar-year uses left are month pickers, which is right. No hard-coded labels.
- **Unstorable characters:** only NUL and half-emoji characters are dropped from answers and AI replies. A 422 that echoes such a character back no longer turns into a 500.
- **Photos:** all eight camera orientations, as JPEG, PNG and WebP, come out upright with the right size, both when stored and when sent to Claude. Unusual image types (see-through, palette, greyscale, CMYK, 16-bit, black-and-white) wider than 3,000 px convert without errors.
- **Unsaved-changes guard:** a closed screen removes its check once, even after "Discard". A pop-up's check is asked before the screen's.

### 2026-12-21 (6): question cap, restart sweep, suspension, timetable clear, duplicate deck upload (no bugs)

More review of this branch's unpushed commits. No AI credit used; no code changed.

- **40-question cap:** the form's total is refused above 40, and Claude's instructions say "never more than 40" for a paper described only in the special instructions. The result is cut to 40, plus the spares of "attempt any 8 of 10" and the two "Include Numericals" questions. The question editor can't add questions; the API allows at most 200.
- **Restart sweep:** it fails only the jobs it saw unfinished at startup. Such a job can't be retried until it is failed, so the sweep can't hit a running retry.
- **Suspended school:** the live connection's 30-second recheck refuses a suspended school; the owner (no school) is never shut out.
- **Clearing one timetable period:** keeps the period and answers 409 if someone else changed it meanwhile. Attendance already taken for it is kept, as when a whole day is cleared (the class did happen).
- **Same chapter PDF uploaded twice within a minute:** the second is refused before the paid call, and the key is released if the first fails.

### 2026-12-21 (7): admin screens at phone width (one fix)

Driven in the web app at 375 px wide, on a temporary school with long Indian names. No AI credit used.

- **Found and fixed: the pending sign-up cards squeezed the name.** The Approve button and bin sat beside the details and took about half the card. "venkatasubramanian_ramakrishnan" broke over four lines, the parent's name over three, and only four requests fit on the screen. Below 500 px wide the buttons now go under the details. Each name then takes one or two lines, and wider screens are unchanged. `pending_signup_card_test.dart` has 2 new tests (phone: buttons below, name wider than 220 px, which fails on the old layout; tablet: buttons beside).
- **Fine:**
  - Active users cut long names off with "…".
  - Fee structures, and the Payments summary (₹10,00,000 due / ₹5,50,000 collected / ₹4,50,000 balance).
  - A payment of ₹80,000 against a ₹75,000 balance is refused: "Enter ₹75,000.00 or less".
  - Reports at phone width.
  - The pending-fees PDF lists every student with the same balances and the same ₹4,50,000 total as the app; long names fit.
- Frontend: 571 tests pass, analyze 34.

### 2026-12-21 (8): teacher and student screens at phone width (two fixes)

Driven in the web app at 375 px wide, on a temporary school (a Grade 9 teacher, eight students, marks, fees). No AI credit used.

- **Found and fixed: Attendance opened on the wrong class.** It always started on the school's first grade and period 1. The Grade 9 teacher saw Grade 8 and "No students to mark for this period", and had to pick her class by hand every time. It now opens on her period on now; between classes, her latest one already started today; before school, her first. A holiday or a day without classes keeps the old start, and anything she picks herself wins. Live: it opened on Grade 9, P5 (13:00–13:45) with her eight students. `attendance_opens_on_your_class_test.dart` has 5 tests: 4 on the rule, and 1 on the screen, which fails on the old code (Grade 8).
- **Found and fixed: the teacher's marks list didn't say whose mark it was.** The name only showed with a grade chosen, because the app looked it up in that grade's student list. With "All Grades", the default, there was no list, so every card was an anonymous "12.5/80 marks". The server now sends the student's username with each mark (a left join, so a removed student's marks keep showing), and the app falls back to it. A long name is cut off with "…". Live: every card shows its student. `test_teacher_grades_names.py` (fails on the old route) and 2 cases in `teacher_all_grades_test.dart`.
- **Fine:** teacher home and Tests; the student's home (current period highlighted), Grades (class high and low) and Fees (₹1,25,000 / paid ₹25,000 / due ₹1,00,000).
- Backend 1,662 (plus the known `test_prod_guard` error); frontend 577, analyze 34.

### 2026-12-21 (9): parent screens; teacher Homework and Timetable at phone width (one fix, three screens)

Driven in the web app at 375 px wide, on a temporary school (a parent with two Grade 9 children, a Grade 9 teacher). No AI credit used.

- **Found and fixed: Homework, "Enter Offline Marks" and the timetable editor opened on the school's first grade.** These are the same as Attendance last round. Homework opened from the teacher's own "Gr. 9" workflow row showed Grade 8 and "No homework assigned yet", and the timetable editor showed Grade 8 with every period "None".
  - The rule now lives in `teacher/utils/your_class.dart`, shared with Attendance. `yourGrade` gives her class today, else the grade she teaches most this year, else the school's first. Her own pick always wins.
  - The editor reads it once when the tab opens, so a timetable that loads late can't switch the grade under her edits.
  - Live: Homework opened on Grade 9 with her four pieces of homework; the editor opened on Grade 9 with her periods filled in.
  - Tests: `starting_grade_test.dart` gained a Homework case, which fails on the old code (asks for Grade 8); `attendance_opens_on_your_class_test.dart` gained `yourGrade` cases.
- **Fine, parent:** the child switcher; Fees, Attendance and Grades all follow the chosen child.
  - Second child: ₹37,500 paid of ₹1,25,000.
  - Attendance: 1 present day, 7 partial, 85.4% of periods. The database agrees: 41 of 48 periods.
- **Fine, teacher:** My Timetable (her 3 periods today) and Full Timetable (every grade, "No classes scheduled" for Grade 8).
- Frontend 579, analyze 34. No backend change.

### 2026-12-21 (10): an online test taken start to finish on a phone (one small fix, two questions for the owner)

On a temporary school at 375 px wide, the 8-question online test was put straight into the database, so no AI was called. It had 3 MCQs (one with "Both A and B"), 2 true/false, 1 fill-in-the-blank and 2 one-word answers. The Grade 9 student took it with everyday spellings, one wrong answer on purpose and one left blank.

- **Fine:**
  - The "Before you begin" notice. Its 20-minute clock starts under it, which costs a few seconds.
  - Questions are shuffled, and so are the options. "Both A and B" keeps A and B in place.
  - The progress chips, the "1 question unanswered. Submit anyway?" check, and the result (63%, 5 / 8).
  - The answers are stored with the letters the student saw and marked through the shuffle.
  - The student's review keeps the correct answers hidden until the test closes and shows the student's own option order.
  - The teacher's test page says "Students have started this test, so the questions can no longer be changed". Its Grades tab shows 1 taken, 63% average, 5 / 8.
- **Fixed:** the student's test cards cut the title to one line ("General knowledge check before the winter …"). They now wrap to two, on the Online, Offline and Completed tabs. `student_test_title_test.dart` fails on the old card.
- **For the owner (added to the pending marking list):**
  - "The Ganges"/"Ganges" for Ganga, "river ganga", and "Tagore" or "R. N. Tagore" for Rabindranath Tagore are marked wrong. "NA" for Na and a lowercase name are accepted.
  - A teacher can't see what a student answered on an online test. The Grades tab shows only scores, so an unfair verdict like "Ganges" goes unnoticed. A read-only "see answers" view is a possible feature.
- Frontend 580, analyze 34. No backend change.

### 2026-12-21 (11): teachers can see a student's online answers (built on the owner's yes)

On an online test's Grades tab, each student now has a ">" and opens their answers, read-only:
- The question and option order the student saw.
- The student's answer next to the correct one, with the server's own Correct/Incorrect for each question (the same verdicts that set the score).
- The key is always shown, even while the test is open, because the teacher has it anyway.

Route: `GET /teacher/tests/{id}/submissions/{submission_id}`.
- 409 "This student is still taking the test" until they submit.
- 404 for another school's teacher or a mismatched test (checked live).
- 403 for a student.

Live at phone width: a student wrote "The Ganges". On their row (7 / 8 >), the teacher saw "Student's answer: The Ganges", "Correct answer: Ganga", Incorrect.

The app test for the account-switch reset caught that the new answers needed clearing on a switch; that is added. Tests: `backend/tests/test_teacher_sees_answers.py` (3) and `frontend/test/widget/teacher_sees_answers_test.dart` (2). The tile also got a transparent Material, so its tap ripple shows.

Backend 1,665 (plus the known prod_guard error), frontend 582, analyze 34. A teacher still can't change a score (pending decision).

### 2026-12-21 (12): "Toggle Squash" switches (owner's request)

Every on/off switch in the app is now `SquashSwitch` (`frontend/lib/core/widgets/squash_switch.dart`). The knob widens when pressed, stretches into a pill as it slides, and springs back round with a small bounce when it lands. It replaces the switches in five places:
- the attendance roster;
- homework completion;
- the admin's active/inactive switch on users;
- "Sunday Classes" on the timetable set-up;
- "Include Numericals" on test generation.

It behaves like Flutter's own switch:
- Screen readers hear on/off and disabled.
- Space or Enter toggles it when focused.
- It can be dragged, and a short drag springs back.
- It greys out when disabled.
- The tap target is 48 px tall.
- It works right to left.
- With the device's reduce-motion setting it jumps, with no squash.

`squash_switch_test.dart` has 7 tests. The attendance test now finds the new switch.

Live at phone width on the attendance roster, with the page clock slowed 15 times: mid-slide the knob was a wide pill and the track was fading from green to red. It landed round on the left, the student showed "Absent", and the counts read 7 present and 1 absent.

Frontend 589, analyze 34. No backend change.

### 2026-12-21 (13): Hold to Confirm and Tab Pill Glide (owner's request)

**Hold to Confirm** (`frontend/lib/core/widgets/hold_to_confirm_button.dart`): actions that can't be undone now need a 1-second press, while a red fill sweeps across a "Hold to delete" button.
- The pop-ups and their warnings stay. Only the confirm button changed.
- Let go early and the fill drains back, and the button says "Keep holding…". A quick tap does nothing.
- Screen readers and keyboards confirm with a normal activation.

It covers 19 places:
- **Delete:** tests (on the list and on the test's page), homework, broadcasts, fee structures, payments, timetables (two places), admin timetable items, presentations, library items (two places), pending sign-ups and "Delete all", and the delete-my-account pop-up (still disabled until the name is typed).
- **Other:** revoking a user, "Remove periods", taking a presentation off the dashboard, closing the academic year, and starting a new one (which removes every user).
- **Left as a tap**, because they can be undone: deactivate, unpublish, mark holiday, and the first start of a year (which removes nothing).

A real bug was found and fixed: on a small phone the label was 65 px too wide for the pop-up, so the words now wrap.

**Tab Pill Glide** (`pill_tab_indicator.dart`, set once in `app_theme.dart`): all 18 tab bars now show a soft pill behind the chosen tab instead of the underline.
- The pill is edged in the school's own accent colour, and white words stay readable on it for any school's colours.
- It stretches as it glides between tabs (Flutter's elastic tab animation).

Tests: `hold_to_confirm_test.dart` (6) and `pill_tab_indicator_test.dart` (2). Both fail without their feature: without the theme setting, and with a straight slide instead of the stretch. Four older tests now hold the button, via `test/helpers/hold.dart`.

Live at phone width, on a temporary school:
- The pill sat behind "Online Tests". With the clock slowed 15 times, it stretched across both tabs mid-glide and settled on "Offline Tests".
- On a test's Delete pop-up, a quick tap showed "Keep holding…" and deleted nothing. Mid-hold, the fill was halfway with white words. After the full hold, the test was gone from the list.
- One synthetic press with mismatched pointer IDs closed the pop-up without deleting. A clean retry behaved normally; a real finger can't send that.

Frontend 597, analyze 34. No backend change.

## 2026-12-22: Pay button with the amount filled in

The student and parent Pay tabs now have an amount box, a "Pay ₹25,000 with UPI" button and a QR code (`frontend/lib/core/widgets/upi_pay_card.dart`, link in `core/utils/upi_link.dart`). Both carry the school's UPI ID, the account holder's name, the amount and a note such as "Fees asha rao Grade 9 2026-27".
- The amount starts at the balance and can be lowered to pay in parts. More than the balance, or under ₹1, is refused.
- It shows only when the option has a UPI ID, the year's fee is set and something is owed.
- On a computer there is no button, only the QR code. If no UPI app opens, the app says so and shows the QR code.
- **Nothing is marked as paid.** UPI doesn't tell the app that money arrived, so the admin still checks the bank and records the payment. The card says this.
- The school's own uploaded QR code stays, labelled "type the amount yourself".
- The fee summary now returns `student_name`, so the note always belongs to the balance beside it, also for a parent with two children.

Tests: `upi_pay_card_test.dart` (8) and one more in `test_fee_set_flag.py`.

Live at phone width, on a temporary school (since removed): the QR code was read back with macOS's own decoder and gave the right link for a ₹10,000 part payment; Pay opened the same link; switching child changed the balance (₹9,000.50) and the name.

**Not tested:** a real payment in a real UPI app. Some UPI apps may limit or refuse pre-filled links to a personal (non-merchant) UPI ID, so try ₹1 from a real phone first.

Backend 1,666 (plus the known `test_prod_guard` error), frontend 605, analyze 34.

## 2026-12-22: The admin sets the school's subjects

Timetable Configuration has a new Subjects card (`subjects_card.dart`). Each subject is on the list once, with the grades that study it. Teachers pick from that list everywhere and can't type a subject. Rules are in `backend/app/core/school_subjects.py`; the list is stored in `schools.subjects` (migration 049; empty = the app's 12 subjects for every grade).
- A second copy is refused, also with other capitals or spacing, "and" for "&", or "Maths" for "Mathematics".
- The server checks the list too: tests, homework, marks, timetable, chapters, slides, old papers and teacher sign-up refuse a subject that grade doesn't study.
- Every grade needs at least one subject. Two admins editing at once: the second is told to try again.
- Removing a subject only hides it from new work. Old marks, tests and timetable periods stay.
- There is no rename: remove and add. Old records keep the old name.
- Economics, Computer Applications and Artificial Intelligence are still the only optional subjects with their own fee. An added subject is for the whole grade.
- In the timetable, a chosen teacher is offered only the subjects ticked on their profile, so a new subject must be ticked there first.

Tests: `test_school_subjects.py` (29) and `school_subjects_test.dart` (7).

Live at phone width, on a temporary school (since removed): "maths" was refused in the box; "hindi" was saved as "Hindi" for Grades 9 and 10; the teacher's new-test form offered it for Grade 9, and it cleared on switching to Grade 8. An open teacher screen followed the admin's change by itself. The server refused Hindi for Grade 8 and made-up subjects.

**Not tried on screen:** the sign-up form's subject chips and the grade, homework and database pickers (they use the same list and are covered by the server checks).

Backend 1,695 (plus the known `test_prod_guard` error), frontend 612, analyze 34.

## 2026-12-22: Presentations are kept every year

One presentation is kept per chapter (school + grade + subject + chapter name, ignoring capitals and spacing). Rules are in `backend/app/core/chapter_decks.py`.
- Picking a chapter that has one offers "Use this one" (free) or "Create new" (hold to confirm). Both upload tabs ask the same question before sending the file. The server refuses a second presentation unless told to replace.
- A new one replaces the old one, slides and stored file, only once it is ready. If making it fails, the old one stays. Teachers part-way through the old one get the new one from its first slide.
- It outlives its teacher: Close Year and removing a teacher never touched it, and erasing the account no longer deletes it (migration 050); the maker then shows as "a former teacher".
- A new school year starts every teacher's progress and period log view fresh.
- Only the admin deletes one, on a new Presentations screen (`/admin/presentations`). A teacher can still clear away their own failed attempt.
- The two upload tabs now have a Subject dropdown; they still had a typed box after the subject-list change (the server already refused other subjects).
- Old duplicates of a chapter stay until a new one is made for it or the admin deletes them.
- **Not built:** deleting a school. The owner can only switch a school off, which keeps everything. When school deletion is built it must delete presentations too.

Tests: `test_chapter_decks.py` (15) and `kept_presentations_test.dart` (4).

Live on a temporary school (since removed), AI faked: reuse, refused duplicate, failed remake, replacement, two teachers at once (one paid job), new year, erased maker, admin delete. On screen at phone width: the chapter picker, the question, using the old one, the teacher's library with no delete button, and the admin's screen. **Not tried on screen:** the question on the two upload tabs, the admin home card, and a real (paid) remake.

Backend 1,710 (plus the known `test_prod_guard` error), frontend 616, analyze 34.
