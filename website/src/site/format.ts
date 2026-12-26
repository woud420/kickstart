import type { CommandExample } from "./content";

export function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}


interface TreeNode {
  name: string;
  isDir: boolean;
  children: Array<TreeNode>;
}

function buildTree(paths: Array<string>): Array<TreeNode> {
  const root: TreeNode = { name: "", isDir: true, children: [] };
  for (const path of paths) {
    const parts = path.replace(/\/$/, "").split("/");
    let node = root;
    parts.forEach((part, index) => {
      const isLast = index === parts.length - 1;
      let child = node.children.find((candidate) => candidate.name === part);
      if (!child) {
        child = { name: part, isDir: !isLast || path.endsWith("/"), children: [] };
        node.children.push(child);
      }
      node = child;
    });
  }
  return root.children;
}

function collapses(node: TreeNode): node is TreeNode & { children: [TreeNode] } {
  return node.isDir && node.children.length === 1;
}

function label(node: TreeNode): string {
  if (collapses(node)) {
    return `${node.name}/${label(node.children[0])}`;
  }
  return node.isDir ? `${node.name}/` : node.name;
}

function visibleChildren(node: TreeNode): Array<TreeNode> {
  return collapses(node) ? visibleChildren(node.children[0]) : node.children;
}

function leaves(node: TreeNode): Array<TreeNode> {
  return node.children.length === 0 ? [node] : node.children.flatMap(leaves);
}

function summary(node: TreeNode): string {
  const contents = leaves(node);
  const noun = contents.every((leaf) => !leaf.isDir) ? "files" : "paths";
  return ` (${contents.length} ${noun})`;
}

function renderLines(nodes: Array<TreeNode>, prefix: string, depthLeft: number): Array<string> {
  return nodes.flatMap((node, index) => {
    const isLast = index === nodes.length - 1;
    const children = visibleChildren(node);
    const line = `${prefix}${isLast ? "└── " : "├── "}${label(node)}`;
    if (children.length > 0 && depthLeft <= 1) {
      return [`${line}${summary(node)}`];
    }
    return [line, ...renderLines(children, `${prefix}${isLast ? "    " : "│   "}`, depthLeft - 1)];
  });
}

export function projectNameFromCommand(command: string): string {
  return command.split(/\s+/)[3] ?? "project";
}

export function renderOutputTree(projectName: string, paths: Array<string>, maxDepth = Infinity): string {
  return [`${projectName}/`, ...renderLines(buildTree(paths), "", maxDepth)].join("\n");
}

export function formatCommand(command: string): string {
  const [head = "", ...flags] = command.split(/\s+(?=--)/);
  return [head, ...flags.map((flag) => `    ${flag}`)].join(" \\\n");
}

export function exampleTree(example: CommandExample): string {
  return renderOutputTree(projectNameFromCommand(example.command), example.output, 1);
}

const AGENT_PATH = /^(AGENTS\.md|CLAUDE\.md|\.agents\/|\.kickstart\/)/;

export function renderOutputTreeHtml(tree: string): string {
  return tree
    .split("\n")
    .map((line) => {
      const [, prefix = "", label = "", count = ""] = /^([│├└─ ]*)(.*?)( \(\d+ (?:files|paths)\))?$/.exec(line) ?? [];
      const safeLabel = AGENT_PATH.test(label) ? `<span class="agent-path">${escapeHtml(label)}</span>` : escapeHtml(label);
      return count ? `${prefix}${safeLabel} <span class="tree-count">${count.trim()}</span>` : `${prefix}${safeLabel}`;
    })
    .join("\n");
}
