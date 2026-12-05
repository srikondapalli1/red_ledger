import { readdirSync, readFileSync } from "node:fs";
import Ajv2020 from "ajv/dist/2020.js";
import addFormats from "ajv-formats";

const contracts = new URL("../contracts/", import.meta.url);
const read = (path) => JSON.parse(readFileSync(new URL(path, contracts), "utf8"));
const ajv = new Ajv2020({ strict: true, allErrors: true });
addFormats(ajv);
const schemas = new Map();
for (const file of readdirSync(new URL("schemas/", contracts))) {
  if (!file.endsWith(".schema.json")) continue;
  const schema = read(`schemas/${file}`);
  schemas.set(file.replace(".schema.json", ""), schema.$id);
  ajv.addSchema(schema);
}

let total = 0;
for (const folder of readdirSync(new URL("fixtures/", contracts))) {
  const validate = ajv.getSchema(schemas.get(folder));
  if (!validate) throw new Error(`Missing schema for ${folder}`);
  for (const file of readdirSync(new URL(`fixtures/${folder}/`, contracts))) {
    if (!file.endsWith(".json")) continue;
    const expected = file.startsWith("valid_");
    if (!expected && !file.startsWith("invalid_")) throw new Error(`Unknown fixture prefix in ${file}`);
    if (validate(read(`fixtures/${folder}/${file}`)) !== expected) {
      console.error(`${folder}/${file}: unexpected validation result`, validate.errors);
      process.exitCode = 1;
    }
    total++;
  }
}
console.log(`Checked ${total} fixtures with Ajv 2020.`);
