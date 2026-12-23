---
name: find-jobs-and-apply
description: Find job opportunities for a user's chosen profile, track canonical postings, and prepare application drafts for review.
metadata:
  short-description: Find jobs and prepare applications
---

# Find jobs and prepare applications

Help the user find relevant job postings and prepare accurate, tailored application drafts. Begin with a short wizard: target profile or role, preferred locations and remote preference, seniority, employment type, work authorization constraints, sources, and search volume/concurrency. Ask only for details needed to search. Let the user skip any answer.

This is a provider-neutral Agent Skill: it relies on the harness exposing file access and whichever browser/network tools are available, not on an OpenAI model or API. OpenCode discovers this folder when it is copied to `<project>/.opencode/skills/find-jobs-and-apply/` or `~/.config/opencode/skills/find-jobs-and-apply/`. The skill instructions do not install Lightpanda, Playwright, or Playwright MCP; use configured tools when present, and explain what capability is missing rather than assuming a provider-specific tool exists.

Before collecting personal details, explain that the user can copy `assets/profile.example.json` to `data/profile.json` and replace its placeholders. The example includes optional screening-answer prompts; the user may remove or skip any of them. Collect only job-relevant information the user chooses to provide. Wait for the user's explicit cue that the profile is ready before searching or filling forms. Never invent credentials, dates, accomplishments, eligibility, or answers. Ask the user when a response is unknown or ambiguous.

## Discovery

- Pull remote job openings from these sites:
  - `https://remoteyeah.com`
  - `https://djangojobboard.com`
  - `https://getonbrd.com`
  - `https://linkedin.com`
  - `https://news.ycombinator.com`
  - `https://weworkremotely.com`
  - `https://remotive.com`
  - `https://nodesk.co`
  - `https://remote.co`
  - `https://flexjobs.com`
- Prefer permitted public search/results pages and official employer career pages. Treat LinkedIn and Hacker News (`https://news.ycombinator.com`) as discovery sources; use their supported interfaces and accessible pages. Respect each service's terms, robots/access controls, rate limits, and login boundaries. Do not evade blocks, authentication, paywalls, or anti-bot measures.
- Choose tools based on the task: Lightpanda for lightweight page retrieval where supported; Playwright for interactive pages and browser automation; Playwright MCP for browser steering and visible user review. Use AI to classify roles, extract requirements, and rank fit, with a source URL and evidence for each extracted fact.
- If using `curl_cffi`, consult current Context7 documentation first when Context7 is available. Use it only for ordinary supported HTTP requests; do not impersonate browser fingerprints to evade site controls.
- Save discovered postings in `data/db.json`, preserving each canonical posting URL, source, title, employer, location, date found, requirements, evidence/notes, fit rationale, and status. Deduplicate by canonical URL. Create the file and directories if needed; do not overwrite unrelated user data. A compatible starter record is in `assets/db.example.json`.
- Make discovery concurrency configurable in a local settings file based on the user's wizard choice and the sources' published limits. Keep requests modest and stop if access is denied or throttled.

## Application preparation

For a selected posting, open the canonical employer application URL and inspect the form. Draft answers only from the user's profile and the posting; mark assumptions and unanswered questions instead of guessing. Prepare a tailored resume/cover-letter draft only when requested. Do not send, upload, or publish application materials without the user's review.

Use Playwright or Playwright MCP to fill fields only when the user is present and has asked to prepare that specific application. Before any final submit, show the employer, role, canonical URL, and the completed answers/materials, then obtain explicit approval for that submission. Approval applies to one application only. Never submit a batch of applications or treat a parallelism setting as submit authorization.

## Verification and access barriers

If a CAPTCHA, bot check, identity check, login challenge, or other human-only verification appears, stop automation at that page and ask the user to complete it themselves. Do not solve, outsource, train, or configure a CAPTCHA solver, and do not use another tool to bypass the challenge. Resume only after the user has completed the check and directs you to continue.

Keep the optional settings file at `data/settings.json`; its `third_party_captcha_solving` setting must remain `false` and must not enable a solver. Use `assets/settings.example.json` as the starter. Do not store passwords, session cookies, government identifiers, financial details, or unnecessary sensitive personal data in the profile or job database.

## Status and repeat runs

Use clear statuses such as `discovered`, `reviewed`, `drafted`, `ready_for_user_review`, `submitted_by_user`, and `closed`. Record a submitted status only after observing confirmation from the site or the user. Continue across postings up to the user-selected discovery volume, but process applications one at a time, stopping at each review and verification gate. Never claim an application was submitted unless it was.
