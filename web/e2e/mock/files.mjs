// The files of the mocked provider: the two demo books and the sounds of the landing page. In a
// bundle this module is not at its own place any more, so it also looks in other folders.
import { readFileSync } from "node:fs";
import path from "node:path";

const here = import.meta.dirname; // Not defined in some bundles.
const roots = [
  process.env.MOCK_FILES, // A folder with demo-books/ and web/public/voices/ or public/voices/.
  here && path.resolve(here, "../../.."),
  process.cwd(),
  path.resolve(process.cwd(), ".."),
].filter(Boolean);

/** Reads a file by its path from the top of the repository. */
export function readFile(name) {
  for (const root of roots)
    for (const place of [name, name.replace(/^web\//, "")])
      try {
        return readFileSync(path.join(root, place));
      } catch (error) {
        if (error.code !== "ENOENT" && error.code !== "ENOTDIR") throw error;
      }
  throw new Error(`The mocked provider needs ${name}. Looked in ${roots.join(", ")}`);
}
