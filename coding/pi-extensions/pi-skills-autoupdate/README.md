# pi-skills-autoupdate
Runs `npx skills update -g -y` plus a re-add of local skill repos (default `~/coding/k8s/devops-skills`) on session start, at most once per 24h. Shared stamp `~/.agents/.skills-autoupdate.json`, log `~/.agents/.skills-autoupdate.log`.
Env: `PI_SKILLS_AUTOUPDATE=0` off, `PI_SKILLS_AUTOUPDATE_HOURS`, `PI_SKILLS_LOCAL_REPOS=a:b`.
Install: add `../../coding/pi-extensions/pi-skills-autoupdate` to `packages` in each profile's settings.json.
