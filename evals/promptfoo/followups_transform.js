// Show the followups judge the answer AND the chips under it. The provider
// returns the reply as the output and the chips in its metadata.
module.exports = (output, context) => {
  const chips = (context && context.metadata && context.metadata.followups) || [];
  const list = chips.length ? chips.map((q) => `- ${q}`).join('\n') : '(none)';
  return `ANSWER:\n${output}\n\nFOLLOW-UPS:\n${list}`;
};
