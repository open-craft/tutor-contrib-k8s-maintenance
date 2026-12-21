const actor = process.env.GITHUB_ACTOR || "";

function isBotActor() {
  return ["dependabot[bot]", "renovate[bot]"].includes(actor);
}

function isDependencyUpdateCommit(message) {
  return typeof message === "string" && message.startsWith("chore(deps):");
}

function shouldIgnoreCommit(message) {
  return isBotActor() || isDependencyUpdateCommit(message);
}

export default {
  extends: ["@commitlint/config-conventional"],
  defaultIgnores: true,

  ignores: [(message) => shouldIgnoreCommit(message)],

  rules: {
    "type-enum": [
      2,
      "always",
      [
        "build",
        "chore",
        "ci",
        "docs",
        "feat",
        "fix",
        "perf",
        "refactor",
        "revert",
        "style",
        "test",
      ],
    ],
    "header-max-length": [2, "always", 72],
    "body-max-line-length": [2, "always", 100],
    "subject-full-stop": [2, "never", "."],
  },
};
