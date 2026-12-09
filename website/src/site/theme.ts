export const lightPalette = {
  ink: "#292c2e",
  paper: "#f5f7f9",
  muted: "#67696c",
  rule: "#dde0e2",
  faint: "#eef0f3",
  grid: "#e4e6e9",
  code: "#ebedf0",
  accent: "#676944",
  "accent-tint": "#e9ebdd",
} as const;

export const darkPalette = {
  ink: "#e3e5e7",
  paper: "#161719",
  muted: "#a3a5a7",
  rule: "#313335",
  faint: "#1a1c1d",
  grid: "#242527",
  code: "#1d1e20",
  accent: "#93966f",
  "accent-tint": "#292a1c",
} as const satisfies Record<keyof typeof lightPalette, string>;

export const fontStylesheetUrl = "https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&family=Geist+Mono:wght@400;600&display=swap";
