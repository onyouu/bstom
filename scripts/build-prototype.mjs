import { build } from "esbuild";
await build({
  entryPoints: ["src/prototype/main.tsx"],
  external: ["/static/*"],
  jsx: "automatic",
  bundle: true,
  format: "esm",
  minify: true,
  sourcemap: false,
  outfile: "static/prototype/app.js",
  define: { "process.env.NODE_ENV": '"production"' },
  loader: { ".woff2": "file" },
});
console.log("BSTOM prototype built in static/prototype.");
