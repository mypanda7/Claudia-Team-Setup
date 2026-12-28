// (card 947) Signs and encrypts one ping for hub.py with the project's own `web-push`, whose folder is the one argument. It sends nothing.
// One JSON on stdin, one on stdout: {} makes the signing pair, anything else the headers and the body (base64) of one request.
const push = require(process.argv[2]);
const { subscription, text, vapidDetails } = JSON.parse(require('fs').readFileSync(0, 'utf8'));
let out;
if (subscription) {
  const { headers, body } = push.generateRequestDetails(subscription, text, { vapidDetails, TTL: 3600, contentEncoding: 'aes128gcm' });
  out = { headers, body: body.toString('base64') };
} else out = push.generateVAPIDKeys();
process.stdout.write(JSON.stringify(out));
