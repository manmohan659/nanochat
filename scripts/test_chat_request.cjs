const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { buildSendMessageBody } = require(process.argv[2]);

test('the message body leaves the reply length to chat-api', () => {
  assert.deepEqual(buildSendMessageBody({ content: 'hi', temperature: 0.8, topK: 50, thinking: true }), {
    content: 'hi', temperature: 0.8, top_k: 50, thinking_mode: true, force_web_search: false,
  });
});

test('the chat window has no reply length of its own', () => {
  const source = readFileSync(join(__dirname, '../services/frontend/components/chat/ChatWindow.tsx'), 'utf8');
  assert.match(source, /buildSendMessageBody\(/);
  assert.doesNotMatch(source, /max_tokens/);
});
