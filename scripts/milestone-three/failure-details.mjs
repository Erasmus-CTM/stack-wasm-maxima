// SPDX-License-Identifier: AGPL-3.0-or-later
// The lines a job log shows when an authored question test fails, so that a failure names the test and what the question answered.
export function authoredTestFailureLines(id, result, width = 3000) {
  const failing = (result?.results || []).filter(row => row.passed !== true);
  return failing.map(row => `AUTHORED-TEST-FAILED|${id}|` + JSON.stringify({
    testcase: row.testcase, inputs: row.inputs, actual: row.actual, checks: (row.checks || []).filter(check => check.passed !== true)
  }).slice(0, width));
}
