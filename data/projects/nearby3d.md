# Nearby3D: Clay-Style 3D Models of Real Places

## Overview

Nearby3D is a personal experiment Dakota builds in his free time. It is an open-source JavaScript package (MIT license) that turns almost any building on the map into a small clay-style 3D model. A ball of clay turns into the building on the page. People can spin it, press the clay, share a picture of it, or save it as a 3D file for a game.

Example uses: drop a landmark into a social post, make nearby places collectible in a game, or build a shelf of travel keepsakes.

## Status

Anyone can try it at https://dakotaradigan.github.io/Nearby3D/, a demo page on GitHub Pages. The code is public at https://github.com/dakotaradigan/Nearby3D. It installs from GitHub and is not published on the npm registry. It comes with seven ready-made places in Seattle and Helsinki, such as the Space Needle and Helsinki Cathedral. It is an experiment, not a product: do not claim users, downloads, or a business.

## What It Does

- **Mold any building**: give it a position and the closest building becomes clay, with its streets, trees, and neighbors. The shape comes from Overture Maps, an open map of the world
- **Find a building on a world map**: people zoom from the globe down to one street, or search for a school, a shop, an address, or a town, and tap a building. The map also shows the shops inside it
- **Shop names in clay**: a shop, school, or theater gets its name in clay letters on the building. Homes never get a sign, only their house number on the base
- **Make it match**: the map rarely knows windows, doors, and colors, so the package guesses them. People can pick the closest of eight house fronts and tap a photo to copy its colors. The photo stays on the device
- **Show what is real**: each model lists what came from the map and what is a guess
- **Export**: a picture to share, or a GLB 3D model for a game engine
- **Location**: the browser asks for the visitor's location only after a tap on a button

## How It Works

1. The browser reads map tiles straight from Overture's public storage. There is no API key, no server to run, and no cost per model.
2. The package builds the shape, guesses the missing details, and sculpts the clay in a background worker, so the page stays responsive.
3. Three.js draws the clay and lets people spin it.

Reading windows and doors from a photo is planned and is not built yet.

## Tech Stack

JavaScript, Three.js, Web Workers, Overture Maps, OpenStreetMap, GeoJSON, Browser Geolocation API, Node.js, TypeScript types for every entry point.

An older, optional studio in the same repo uses Python, FastAPI, the Google Maps API, and Meshy for AI-generated models. TypeSafe Jev can rank the place candidates there.

## Engineering Notes

- Few parts to add: one function puts a place on a page, one puts the world map on a page, and one makes the 3D file without a page. Three.js is the only peer dependency
- Privacy: the exact position and the photo stay on the device. The map host sees only which map tiles were read, and a typed search goes to Photon, a free public search service
- JavaScript and Python test suites
- Map credit (OpenStreetMap contributors and Overture Maps, under the ODbL) stays with each model that is shown or saved
