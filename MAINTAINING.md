# Maintaining the data

How the data is kept current. A Claude agent runs this procedure every week, usually Friday~Saturday and
publishes the result without manual review, so every rule below matters. Anyone doing a bulk update by hand
should follow it too. Field definitions are in [CONTRIBUTING.md](CONTRIBUTING.md).

## Scope

- Academic conferences and workshops only: `type` is `conference` or `workshop` (co-located academic workshop).
  Do not add industry, hacker or practitioner conferences, recurring society meetings (IEICE/IPSJ kenkyukai),
  network operators' group meetings (JANOG, SANOG, ...), trade shows, or chapter paper meetings.
- Focus: security, AI, networking, communications and general EECS venues anywhere in the world, from the
  major venues to the smaller ones students can realistically attend.
- Skip venues with no edition since 2023 (discontinued or dormant).

## Rules for every change

- Source every date from the official site or CFP page and list that page under `sources`. WikiCFP and
  aggregator sites are hints only. Never guess a date; leave it out and, if useful, write what is missing
  under `unverified`.
- Dates `YYYY-MM-DD`. Add `time` (quoted, `"23:59"`) and `tz` only when the page states them. For domestic
  Japanese/Korean/Chinese/Taiwanese events that state a time without a zone, use the local zone (JST, KST,
  UTC+8). When no zone is given the site already assumes local time for domestic events and AoE otherwise.
- Keep old editions that are needed for estimates (at least the latest one that took place); add the next
  edition as soon as anything is announced. Mark announced-as-tentative editions `status: tentative`.
- Set `last_verified` to the date you checked.
- When an official source shows that the expected next edition is not coming (a workshop missing from the host
  conference's published workshop list, an organizer's notice), add `paused` with the reason and the date checked,
  so the site stops showing estimated dates. Remove `paused` when a new edition is announced. Use
  `frequency: irregular` for venues that skip years without a pattern; they get no estimates either.
- Ranks: `rank.core` from the CORE portal, ICORE2026 edition
  (<https://portal.core.edu.au/conf-ranks/?search=ACRONYM&by=all&source=ICORE2026>), using the exact label
  shown there (`A*`, `A`, `B`, `C`, `National: Japan`, `Australasian B`, `Multiconference`, `Unranked`, ...).
  `rank.ccf` from the CCF 2026 recommended list (<https://www.ccf.org.cn/Academic_Evaluation/By_category/>);
  leave it out when the venue is not listed. Match on the full name, not only the acronym (the CCF "WISA" is a
  Chinese web conference, not the Korean WISA; the CCF "SAC" is Selected Areas in Cryptography, not ACM SAC).
- `organizer_country`: the country of the society or institution that runs the venue, not where it is held
  (ICAIIC is held in Japan but run by the Korean KICS -> `[korea]`). Global society flagships with a worldwide
  steering committee -> `[international]`. Several values for joint organizers.
- `region`: where the venue is usually held, from the last six editions: a country or region that hosts at least
  five of them, else `asia-pacific` (rotates within Asia/Oceania) or `worldwide`. One edition abroad does not change it.
- `tier`: `top` flagship of its field (usually CORE A*), `major` established and competitive (CORE A/B or
  CCF A/B), `minor` smaller or regional (CORE C, national rank or unranked), `domestic` national conference in
  a local language.
- `proceedings`: where papers are published (`IEEE Xplore`, `Springer LNCS`, `J-STAGE`, `ANLP website`, ...).
  Use `None` only when nothing is published, `None (participants only)` when only attendees get it. Set
  Post-proceedings count: when the (revised) papers appear in a formal series or digital library after the event
  (Springer LNCS/LNAI/CCIS/IFIP AICT, PMLR, IEEE Xplore, ACM DL, ...), even as "revised selected papers", name
  that series first and set `archival: true` (JSAI-isAI -> Springer LNAI, WISA -> Springer LNCS). Set
  `archival: false` only when papers stay in participant-only or informal proceedings, when there is no peer
  review (most domestic conferences), or when only journal special issues pick up selected papers; the site
  then shows "non-archival".
- Notes: short factual bullets like a lab seminar slide (organizer, proceedings, where it is held,
  reputation, acceptance rate, cost, anything unusual). Plain English. Never use em dashes or en dashes;
  write arrows as `->`. Quote a note that contains `: ` or ` #`.
- No internal information about any lab, project or budget.
- Do not reformat files you did not otherwise change.
- `python3 scripts/build.py --check` must report 0 errors before you open a pull request.

## Weekly update procedure

1. `pip install pyyaml` and run `python3 scripts/stale.py --all` for the work queue: venues whose next
   call for papers is due or overdue but not recorded, venues with a deadline in the next 30 days, venues whose
   next edition still lacks its place or dates (`incomplete`), and venues not verified for a long time. When the
   official site does not give the place or dates yet, say so in `unverified` and set `last_verified`; the venue
   comes back after 20 days.
2. Work through the whole queue (most urgent first): open the official site, add the new edition and its
   deadlines, fix anything that changed, update `sources` and `last_verified`. There is no cap on how many
   venues one run handles; split the queue across parallel agents when it is long, each editing only its own
   files, and have a second agent re-check every changed date against the official page before committing.
3. Handle open GitHub issues labeled `update` (reports from the site): apply what the official source
   confirms, then close the issue with a short comment. Review open pull requests from the issue bot
   (branches `add/issue-*`): check the file against the official site, fix it on that branch if needed, run
   the validator, then merge it (`gh pr merge N --squash --delete-branch`). Close submissions that are out of
   scope or cannot be verified, with a comment saying why.
4. Add every missing venue that fits the scope; there is no cap. Search from several angles (by country or
   region, by area, by organizing society, by proceedings series) and repeat until a search round finds
   nothing new. Check each candidate against the existing files (id and full name) before writing it, so a
   venue is never added twice. Each new file needs every field you can source: tier, areas, region,
   organizer, organizer_country, proceedings, rank, typical months, notes, editions, sources. Drop a
   candidate whose dates or proceedings cannot be sourced from an official page.
5. Run `python3 scripts/build.py --check` until it reports 0 errors.
6. Commit to `main` and push; the site redeploys by itself. Use one commit titled `Weekly update YYYY-MM-DD`
   whose message lists venues updated (what changed), venues added, issues and pull requests handled, and
   anything you could not verify. A long run may push the queue updates first and the new venues in a second
   commit titled `Weekly update YYYY-MM-DD: new venues`, so finished work is not lost. If pushing to `main` is not allowed, push the branch `update/YYYY-MM-DD` and
   open a pull request with the same title and text instead: the "Auto-merge data updates" workflow merges it
   once the data validates and redeploys the site.
