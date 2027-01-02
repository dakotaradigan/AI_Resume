// A link to one part of this page (#security) opens the row it is folded in.
const openPart = () => {
  const part = document.getElementById(location.hash.slice(1));
  if (part?.tagName !== "DETAILS") return;
  part.open = true;
  part.scrollIntoView();
};
addEventListener("hashchange", openPart);
openPart();
