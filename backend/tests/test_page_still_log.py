"""The chat log holds still while an answer is written (frontend/still-log.js)."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

STILL_LOG_JS = Path(__file__).resolve().parents[2] / "frontend" / "still-log.js"

# Just enough of a page: messages stacked in a log 400px tall, which clamps its
# scroll position as a browser does, and frames cranked by hand.
FAKE_PAGE = """
const heard = {}, frames = [];
let now = 0, top = 0;
const listen = (type, fn) => { (heard[type] ||= []).push(fn); };
const fire = (type) => (heard[type] || []).forEach((fn) => fn({}));
const run = () => { for (let i = 0; i < 90; i += 1) { now += 16; frames.splice(0).forEach((fn) => fn(now)); } };
const requestAnimationFrame = (fn) => frames.push(fn);
const getComputedStyle = () => ({ paddingBottom: "0px" });
const window = { matchMedia: () => ({ matches: false }) };
const document = { activeElement: null, addEventListener: listen };
class MutationObserver { observe() {} }
class ResizeObserver { observe() {} }
const messages = [];
const log = {
  style: {}, clientHeight: 400, addEventListener: listen, focus() {},
  get scrollHeight() { return Math.max(400, messages.reduce((sum, m) => sum + m.offsetHeight, 0)); },
  get scrollTop() { return Math.min(top, log.scrollHeight - 400); },
  set scrollTop(value) { top = Math.max(0, Math.min(value, log.scrollHeight - 400)); },
};
const say = (height) => {
  const message = {
    height, style: {}, offsetParent: log,
    get offsetHeight() { return Math.max(message.height, parseFloat(message.style.minHeight) || 0); },
    get offsetTop() {
      return messages.slice(0, messages.indexOf(message)).reduce((sum, m) => sum + m.offsetHeight, 0);
    },
  };
  messages.push(message);
  return message;
};
const button = { addEventListener: (type, fn) => { button.press = fn; } };
const edge = { hidden: true, querySelector: () => button, contains: () => false };
"""

SCENARIO = """
const still = window.stillLog(log, edge);
const seen = {};
say(900);
const question = say(40), answer = say(30);
still.startTurn(question, answer);
run();
seen.rests = log.scrollTop - question.offsetTop;
seen.edgeOnAShortAnswer = !edge.hidden;
answer.height = 1200;
fire("scroll"); run();
seen.afterItGrew = log.scrollTop - question.offsetTop;
seen.edgeOnALongAnswer = !edge.hidden;
log.scrollTop = 0; fire("scroll");
seen.afterItWasPutBack = log.scrollTop - question.offsetTop;
button.press(); run();
seen.buttonGoesOn = log.scrollTop - question.offsetTop;
fire("wheel"); log.scrollTop = 0; fire("scroll"); run();
seen.afterTheReaderMovedIt = log.scrollTop;
console.log(JSON.stringify(seen));
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class TestStillLog(unittest.TestCase):
    def test_only_a_new_question_or_the_reader_moves_the_log(self) -> None:
        script = FAKE_PAGE + STILL_LOG_JS.read_text(encoding="utf-8") + SCENARIO
        result = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, check=True, timeout=30
        )
        self.assertEqual(
            json.loads(result.stdout),
            {
                "rests": -12,
                "edgeOnAShortAnswer": False,
                "afterItGrew": -12,
                "edgeOnALongAnswer": True,
                # An iPhone can put a scrolling log back to its top by itself.
                "afterItWasPutBack": -12,
                "buttonGoesOn": 340,
                "afterTheReaderMovedIt": 0,
            },
        )
