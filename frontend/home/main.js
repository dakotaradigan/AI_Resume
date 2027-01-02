// Starts the pages of the site. Plain ES modules, no build step. The chat,
// the job-fit tools and the resume drawer are in ../app.js, which runs first.
import { startBlocks } from "./blocks.js";
import { startCareer } from "./career.js";
import { startFit } from "./fit.js";
import { startLanding } from "./landing.js";
import { startPages } from "./pages.js";
import { startTour } from "./tour.js";
import { startWork } from "./work.js";

startLanding();
startBlocks();
startCareer();
startWork();
startFit();
startTour();
startPages();
