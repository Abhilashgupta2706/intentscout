# IntentScout: the plain guide

You do not need to be technical to use this. Read this page once and you can do everything yourself.

## 1. What is IntentScout?
IntentScout is a free add-on for Claude. You tell it, in your own words, what you want. It searches a few free public websites and gives you a short list of matching posts, newest first.

It is **read-only**. It only reads public pages. It never posts, comments, messages anyone, signs in anywhere or contacts anyone. It never opens LinkedIn, X (Twitter), Indeed, Glassdoor, Upwork or Fiverr.

## 2. The four things you can ask for
| You want to... | Type something like | How good is it today |
|---|---|---|
| **Find public tenders** (UK only; for companies that sell to governments) | `find government tenders for my web design studio` | Real buyers, but formal bids with deadlines. Typing "find clients" runs the same search and is experimental: it mostly returns job seekers and chatter. General client finding is not offered in 1.0; it comes back when a free source with real buyers exists. |
| **Find jobs** | `find jobs python remote` | The best one. Mostly remote and tech jobs. |
| **Hire people** | `I need to hire a React developer` | Experimental. Shows only people who posted that they are available for work. |
| **Find software** | `is there invoice software` | Experimental. |

### Places: worldwide unless you say otherwise
Nothing is limited to a country unless your message names one. Say `find jobs in India` and posts that mention India come first; say `find clients outside India` and posts that mention India are left out. It shows what it understood on the "Reading this as" line, for example `Find jobs, location: India`. It also understands "except in India", "non-India", "US based", "only Indian clients", "india me clients chahiye", "remote EU", and "I live in Pune but want jobs abroad" (which leaves India out). Only real places count: "jobs in Python" or "clients from LinkedIn" limit nothing. If a wrong guess would flip the result ("abroad" without saying from where, "Georgia", "tier 2 cities") it asks one question first. Places it knows are listed in `skills/intentscout/data/places.json`; add yours there. Free sources have no location field, so it looks for the place name in the post; a post that never names its place may still be local. If a place has no free source for something, it says so instead of padding the list (for example, public tenders exist only for the UK).

You do not have to use these exact words. "lookin 4 ppl to buy my art" or "need a plumber" also work. If it cannot tell what you mean, it shows you the four options. Type `help` at any time.

## 3. What you get back
Each result shows:
- **How old it is** (for example "3 days ago"). Newest results come first.
- **Exact** or **Might be it.** *Exact* means the post clearly says what you asked for. *Might be it* means it is related, so check it yourself.
- **A short brief:** one or two sentences built only from what the post itself says. Nothing is looked up about the person anywhere else.
- **A quote** copied word for word from the post. IntentScout checks that the quote really is in the post, so it cannot invent one.
- **More links** you can click if you want to read more: the post itself, the poster's profile page on the same website, and any links the poster wrote in their own post (for example their portfolio).

### About resume and file links
Some people link to their resume or CV (often a PDF, a Google Drive file or a personal page). IntentScout shows these because the person published them in their own public post so others could see them. IntentScout never opens or reads them, and it shows a short reminder whenever one appears.
If you open one, please be responsible:
- Use any contact details only to talk about that opportunity.
- Do not copy them into lists, spreadsheets or databases, and do not share or sell them.
- Follow the privacy and anti-spam laws where you live and where the person lives (for example GDPR in Europe). If someone asks you to delete their details, do it.
- This guide is a reminder of good practice. It is not legal advice, and IntentScout does not make your use of the results legally compliant. You are responsible for how you use them.

Links are only for you to click. IntentScout never opens them and never contacts anyone. If you want to contact someone, do it yourself and be polite. Follow each website's rules and the law where you live.

### About public tenders (Find clients)
For the UK, "Find clients" also reads **Contracts Finder**, the government's list of public tenders. A tender is a formal bid: the buyer is an organisation (a council, a company with a public contract), there is paperwork and a closing date, and many are large. Each result shows who is buying, the value in pounds, whether small businesses can bid, and when it closes. A real example from 15 December 2026: *Survey Data Processing*, buyer Ferrovial BAM Rail Systems, about £25,000, open to small businesses, closing 23 December 2026 (https://www.contractsfinder.service.gov.uk/Notice/1e88c012-cb34-4bad-8f1c-bb3b49c4d10b). Tenders are not casual leads. Read the notice and check you can meet its rules before you spend time on it. It never shows or looks up the buyer's contact person.

### Your own feeds
If there is a forum or blog you want searched, give IntentScout its RSS or Atom address. Either say it in your request, or put one address per line in a text file called `feeds.txt` inside the `.intentscout` folder in your home folder. Only `https` addresses work, the website's robots.txt is obeyed, and nothing is logged in to.

## 4. Install it (once)
You need **Claude Code** (Anthropic's app for working with Claude on your computer) and **Python 3.8 or newer** installed. On Windows, open PowerShell. Then run one of these:

```
npx skills add Abhilashgupta2706/intentscout
```
or inside Claude Code:
```
/plugin marketplace add Abhilashgupta2706/intentscout
/plugin install intentscout
```

Then start Claude Code and type, for example: `/intentscout:find need a react dev` or just `find jobs python remote`.

### Using it in Claude.ai chat (the normal Claude website and app)
It can run there, but only if you let Claude's code reach the websites IntentScout reads. By default the chat only allows software-download sites, so a search finds nothing and IntentScout tells you so in plain words ("No website could be reached from here") instead of pretending there were no results. This has not been confirmed by a live test in a signed-in claude.ai account; the steps below follow Anthropic's documentation, and the menu names may differ a little on your plan.

1. Get the file `intentscout-skill.zip`. Either download it from the Releases page, or build it yourself: with Python installed, run `python tools/build_skill_zip.py` in the downloaded project folder.
2. In claude.ai open **Settings > Capabilities**. Turn on **Code execution and file creation** (on some screens it is called **Create and edit files**).
3. In the same Settings page find the **Skills** section and upload the zip (**Upload skill**). Switch the skill on.
4. Allow the websites. In the same Capabilities page turn on internet access for code (**Allow network egress** or **Use the internet while making files**). Then, where it offers **Allowed websites** (or **Additional allowed domains**), add these, one at a time, or pick **Any website**: `hn.algolia.com`, `api.github.com`, `weworkremotely.com`, `remotive.com`, `www.arbeitnow.com`, `boards-api.greenhouse.io`, `api.lever.co`, `api.ashbyhq.com`, `www.contractsfinder.service.gov.uk`, `api.stackexchange.com`, `mastodon.social`, `www.reddit.com`. The Free plan may not offer **Allowed websites** at all.
5. Team and Enterprise plans: only an organisation owner can change this, in **Organization settings > Capabilities** (**Domain allowlist**). Ask them to add the same websites.
6. Start a new chat and type, for example: `find jobs python remote`.

If you cannot change these settings, use Claude Code on your own computer, which has no such limit. Everything else (the rules, what is never done) is the same in chat.


## 5. Step-by-step first run
1. Open a terminal (PowerShell on Windows) in any folder.
2. Type `claude` and press Enter.
3. Type `help`. You will see the four options.
4. Type one request, for example `find jobs python remote`.
5. If it asks one question, answer it in plain words (or type `go`).
6. Read the results. Click the links you like.

On the first reply of a session it also mentions **Lean Token**, a free tool by the same author that makes Claude use fewer tokens (less of your usage allowance). IntentScout works without it.

## 5a. The first question: "Use skill intentscout:intentscout?"
The very first time you use IntentScout in a folder, Claude Code asks whether you want to use the skill "intentscout:intentscout". This is Claude Code's normal check before it loads any add-on. It appears before IntentScout can say anything, so IntentScout cannot explain it in advance.
- **Press 2 (Yes, and don't ask again for intentscout:intentscout in this folder).** This is safe: it trusts only this one add-on, in this one folder, and nothing else.
- Press 1 to allow it just this once. Press 3 (No) or Esc to cancel.

## 5b. The "Do you want to proceed?" question
The first time you use IntentScout, Claude Code may stop and ask "Do you want to proceed?" before running one of IntentScout's small helper programs (for example `route_intent.py`). That is Claude Code's normal safety check, not an error.
- The helper programs only read public websites and print text. They send nothing about you anywhere.
- Press **1 (Yes)** to allow it once. Press **2 (Yes, and don't ask again)** to stop being asked. Option 2 allows *all* `python` commands in that project, so choose it only if you are comfortable with that. If you want to be careful, keep pressing 1.
- Press **No** (or Esc) any time. Nothing runs, and nothing is lost.
- IntentScout pre-approves its own four helper programs (`route_intent.py`, `run_search.py`, `verify_quotes.py`, `doctor.py`), and passes its search request without writing files, so a normal run should ask nothing. Some versions of Claude Code ignore pre-approvals from add-ons. If you still see the question, it is for one of those four helper programs, and pressing 1 (Yes) is safe each time.
- If Claude Code ever asks to **create a file** (for example `search_spec.json`), that is an older IntentScout version. Update it, or press 1 (Yes) once; the file only holds your search words.

## 6. Things to know (honest limits)
- **Free sources are thin.** Some searches find nothing. It then says so and tells you what it searched.
- **Mostly remote and tech work.** Local trades (plumber, welder, electrician) rarely appear. For those, a local directory is faster.
- **General client finding is not a 1.0 feature.** It is dropped from the headline; tenders stay. Reddit, where buyers post, blocks this kind of access, so you get Hacker News and, for the UK only, public tenders. It will not pretend otherwise: if nothing clear turns up, it says so.
- **Places are matched by word.** See "Places" above.
- **Not a monitor.** No alerts, no schedules. You run it when you want.
- **English works best.** Common shorthand and some Hindi-English words are understood.
- Emails and phone numbers are removed from what it shows, but this is pattern-based, so a rare one may slip through. Names and handles are not removed.

## 7. Privacy and safety in simple words
- It reads public posts only and keeps no account or login.
- It saves a small list of links you have already seen in a folder called `.intentscout` in your home folder, only if you ask for "new only". Delete that folder any time, or run with `--forget`.
- It also leaves one working file named `candidates-NNNN.json` (a different number each search) in your current folder. It is safe to delete.
- Contact links (WhatsApp, Telegram, Discord and similar) are never shown as reference links.
- Details for developers: `SECURITY.md` and `skills/intentscout/references/safety.md`.

## 8. If something goes wrong
| What you see | What to do |
|---|---|
| A source seems broken or a result list is always empty | Ask Claude to run the health check (`doctor.py`). It prints OK, EMPTY, SCHEMA-CHANGED (the website changed, please open an issue) or BLOCKED. |
| "Nothing fresh found" | Use broader words, or ask again later. This is normal for some topics. |
| "Reddit blocked us" or "all sources blocked" | Try again later or from a home internet connection (not a work or cloud network). |
| `python` not found | Install Python 3.8+. On Windows try `py` instead of `python`. |
| It does not understand you | Type `help` and use one of the four starter phrases. |
| You want to see old results again | Ask Claude to clear your search history (it runs `--forget`), or delete the `.intentscout` folder. |

## 9. Words explained
- **Read-only:** it only looks; it never writes or sends anything anywhere.
- **Source:** a public website it reads, such as Hacker News, GitHub, Reddit, remote job feeds, company job boards, UK public tenders, Stack Exchange and Mastodon hashtags.
- **Tender:** a public organisation's formal request for bids on a job or purchase.
- **Experimental:** works, but has not been measured for quality yet.
- **Brief:** the short summary under each result.
- **Token:** the unit Claude counts when it reads and writes. Fewer tokens means less of your allowance used.

## 10. Report a problem
Open an issue at https://github.com/Abhilashgupta2706/intentscout/issues . Do not paste anyone's private details. For a security problem, read `SECURITY.md` first.


## For script users: running Claude without prompts
In a plain `claude -p "..."` run there is nobody to answer permission prompts, so the skill is denied. Allow it up front, for example:

`claude -p "find remote react jobs outside India" --allowedTools "Skill(intentscout)" "Bash(python:*)" "Read"`

In a normal interactive session you do not need this; Claude Code asks, and the section on permission questions above says what to press.
