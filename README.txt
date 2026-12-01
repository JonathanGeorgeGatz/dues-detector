THE DUES DETECTOR — free giveaway from "Build It With AI" (Episode 47)

Your roster says who should be paying. Your door log says who is showing up. This tool reads
both against your billing export and names every month of dues that went missing in between —
before anyone calls a billing problem "churn".

WHAT'S IN THIS FOLDER
- tool.html (also the "Open the tool" button) ... the Dues Detector. One file. Works offline,
                       on a phone, in light and dark. Nothing you load leaves your machine.
- sample/ironvale-members.csv ....... the episode's fictional gym roster (Ironvale Barbell Club)
- sample/ironvale-payments.csv ...... its billing export
- sample/ironvale-checkins.csv ...... its door log
- sample/ironvale-payments-wrecked.csv ... the deliberately ruined export (watch it refuse)
- PROMPTS.txt ....................... the exact three prompts from the episode, word for word
- SPEC.md ........................... the frozen specification both implementations follow
- checker.py ........................ the independent second implementation (Python):
                                      python3 checker.py members.csv payments.csv checkins.csv
- v1.html ........................... the first build, kept runnable, bugs annotated (the optimist)
- v2.html ........................... the second build, kept runnable (the prosecutor)

HOW TO USE IT ON YOUR OWN GYM / STUDIO / CLUB
1. Open tool.html. Press "Try the sample business" to see a full report on made-up data.
2. Export three files from your management software: the member list, the payments/billing
   report, and the check-in or attendance log.
3. Retitle the columns to match the headers shown on each drop zone, and map your statuses
   onto Active / Frozen / Cancelled / Comp. Billing day is the day of the month you charge.
4. Drop all three in, set the dials to your own policy, and read the locker wall.

HONEST LIMITS
- It counts months and names them. Whether a member pays, re-joins or walks is a human
  conversation — most of the people on this list have a dead card, not a guilty conscience.
- It assumes monthly dues on a billing day between the 1st and the 28th. Annual, punch-card
  and class-pack billing need different arithmetic — hand SPEC.md and your export to an AI
  and make it say so out loud.
- The sample business is fictional. Any resemblance is coincidence.

Found a bug? Ask the AI to fix it — and make it prove the fix on the numbers, the way the
episode does, not with reassurance.
