// SPDX-License-Identifier: AGPL-3.0-or-later
// Evaluate a list of expressions on one runtime and print one tab-separated line each.
// usage: RT=... STK=... node probe.mjs expressions.json
import {readFileSync} from 'node:fs';
import {openSession, attempt} from './session.mjs';
const expressions = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const {session, identity, startMs} = await openSession();
console.log(['READY', identity.maximaVersion, startMs + 'ms'].join('\t'));
for (const expression of expressions) {
  const result = await attempt(session, expression);
  console.log([expression, result.ok ? result.value : 'ERR ' + result.error].join('\t'));
}
await session.stop(); process.exit(0);
