module.exports = {
  forbidden: [
    {
      name: "worker-no-deploy",
      severity: "error",
      from: { path: "^src/index[.]ts$" },
      to: { reachable: true, path: "(^|/)(alchemy[.]run[.][cm]?[jt]s$|alchemy(/|$)|infra/)" },
    },
  ],
  options: {
    doNotFollow: { path: "node_modules" },
    tsConfig: { fileName: "tsconfig.json" },
  },
};
