'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

const root = path.resolve(__dirname, '..');

for (const relativePath of ['electron/main.js', 'electron/preload.js']) {
  test(`JavaScript syntax is valid: ${relativePath}`, () => {
    const result = spawnSync(process.execPath, ['--check', path.join(root, relativePath)], {
      encoding: 'utf8',
    });

    assert.equal(
      result.status,
      0,
      [result.stdout, result.stderr].filter(Boolean).join('\n') ||
        `node --check failed for ${relativePath}`,
    );
  });
}
