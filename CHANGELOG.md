# Changelog

## 1.0.0
First public release. Four presets (Find clients, Find jobs, Hire people, Find software; Find jobs is the most useful, none are benchmarked; Find clients, Hire people and Find software are marked experimental). Plain-text intake with phrase detection and `help`. Read-only allowlisted sources with a hard deny-list. Newest-first results with age, quote verification, local "show only new" history with `--forget`, plain-English source status. No quality benchmark has been run yet.
After testing with real Claude sessions: matching reads the whole post, job sources take turns in the results, Lever and Ashby jobs show their location, more email and phone forms are removed, common phrases such as "hire react dev" and "need a waiter" are understood, and the skill no longer changes folders or falls back to other web searches.
