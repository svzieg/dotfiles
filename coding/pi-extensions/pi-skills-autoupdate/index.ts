/**
 * pi-skills-autoupdate: on session start, update global agent skills at most
 * once per interval. State lives in ~/.agents (shared by every Pi profile on
 * this HOME), so the work and private profiles never double-run.
 *
 * Env: PI_SKILLS_AUTOUPDATE=0 disables; PI_SKILLS_AUTOUPDATE_HOURS (default 24);
 *      PI_SKILLS_LOCAL_REPOS=path1:path2 (default ~/coding/k8s/devops-skills),
 *      re-added with `skills add <path> --skill '*' -g -y` since the CLI cannot
 *      check local-path sources itself.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const STAMP = join(homedir(), ".agents", ".skills-autoupdate.json");
const LOG = join(homedir(), ".agents", ".skills-autoupdate.log");

function run(args: string[]): Promise<{ code: number; out: string }> {
	return new Promise((resolve) => {
		const p = spawn("npx", ["-y", "skills", ...args], { stdio: ["ignore", "pipe", "pipe"] });
		let out = "";
		p.stdout.on("data", (d) => (out += d));
		p.stderr.on("data", (d) => (out += d));
		p.on("error", (e) => resolve({ code: -1, out: String(e) }));
		p.on("close", (code) => resolve({ code: code ?? -1, out }));
	});
}

export default function piSkillsAutoupdate(pi: ExtensionAPI): void {
	pi.on("session_start", (_event: any, ctx: any) => {
		if (process.env.PI_SKILLS_AUTOUPDATE === "0") return;
		const hours = Number(process.env.PI_SKILLS_AUTOUPDATE_HOURS) || 24;
		try {
			const last = JSON.parse(readFileSync(STAMP, "utf8")).lastRun ?? 0;
			if (Date.now() - last < hours * 3600_000) return;
		} catch {}
		// Claim the slot first so a second profile starting now skips.
		mkdirSync(join(homedir(), ".agents"), { recursive: true });
		writeFileSync(STAMP, JSON.stringify({ lastRun: Date.now() }));

		void (async () => {
			const locals = (process.env.PI_SKILLS_LOCAL_REPOS ?? join(homedir(), "coding/k8s/devops-skills"))
				.split(":")
				.filter((p) => p && existsSync(p));
			const log: string[] = [];
			let failed = false;
			const upd = await run(["update", "-g", "-y"]);
			log.push(`$ skills update -g -y (exit ${upd.code})\n${upd.out}`);
			if (upd.code !== 0) failed = true;
			for (const repo of locals) {
				const r = await run(["add", repo, "--skill", "*", "-g", "-y"]);
				log.push(`$ skills add ${repo} (exit ${r.code})\n${r.out}`);
				if (r.code !== 0) failed = true;
			}
			try { writeFileSync(LOG, log.join("\n\n")); } catch {}
			const updated = /Updated (\d+) skill/.exec(upd.out)?.[1];
			if (ctx?.hasUI) {
				ctx.ui.notify(
					failed
						? `skills-autoupdate: finished with errors, see ${LOG}`
						: `skills-autoupdate: done${updated ? `, ${updated} updated` : ""}. Run /reload to pick up changes.`,
					failed ? "warning" : "info",
				);
			}
		})();
	});
}
