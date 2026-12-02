import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const webRoot = join(root, "apps", "web");
const mode = process.argv[2] === "dev" ? "dev" : "start";
const pythonCandidate = join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const python = existsSync(pythonCandidate) ? pythonCandidate : (process.env.PYTHON || "python");
const apiPort = process.env.API_PORT || "8000";
const webPort = process.env.PORT || "3000";
const children = [];
let stopping = false;

function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  for (const child of children) child.kill();
  process.exitCode = code;
}

function launch(executable, args, cwd, env = process.env) {
  const child = spawn(executable, args, { cwd, env, stdio: "inherit", windowsHide: true });
  children.push(child);
  child.once("error", () => {
    process.stderr.write("An app process could not start. Check the Python and Node dependencies.\n");
    stop(1);
  });
  child.once("exit", (code) => stop(code || 0));
}

launch(python, ["-m", "uvicorn", "services.api.main:app", "--host", "127.0.0.1", "--port", apiPort], root);
launch(process.execPath, [join(webRoot, "node_modules/next/dist/bin/next"), mode, "--hostname", "127.0.0.1", "--port", webPort], webRoot, {
  ...process.env,
  API_INTERNAL_URL: `http://127.0.0.1:${apiPort}`,
});
process.once("SIGINT", () => stop());
process.once("SIGTERM", () => stop());
