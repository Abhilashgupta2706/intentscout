# Changelog

## 1.0.0
First public release. Four presets (Find clients, Find jobs, Hire people, Find software; Find jobs is the most useful, none are benchmarked; Find clients, Hire people and Find software are marked experimental). Plain-text intake with phrase detection and `help`. Read-only allowlisted sources with a hard deny-list. Newest-first results with age, quote verification, local "show only new" history with `--forget`, plain-English source status. No quality benchmark has been run yet.
After testing with real Claude sessions: matching reads the whole post, job sources take turns in the results, Lever and Ashby jobs show their location, more email and phone forms are removed, common phrases such as "hire react dev" and "need a waiter" are understood, and the skill no longer changes folders or falls back to other web searches.

Every result now has a short brief built only from the post, plus reference links (the post, the poster's profile on the same site, links they wrote in the post). Links are https only, with no query strings, no raw IP addresses and no deny-listed sites (including lnkd.in and t.co). Hire people lists only people who posted that they are available. Typed links to blocked and contact sites are removed from post text, and cut-off, image, tracking and job-board footer links are no longer shown.

Added `docs/GUIDE.md`, a step-by-step guide written for non-technical readers.

The skill pre-approves only its own three helper scripts (`allowed-tools`), and the guide explains the permission question.
