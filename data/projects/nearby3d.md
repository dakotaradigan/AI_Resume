# Nearby3D: Clay-Style 3D Models of Real Places

## Overview

Nearby3D is a side project Dakota builds in his free time. It is an open-source JavaScript package (MIT license) that turns mapped buildings, parks, and water into small clay-style 3D models. People can spin the models in the browser and download them as GLB files.

The pieces work together or on their own. Example uses: make nearby places collectible in a game, add a spinnable landmark to a social check-in, or build a gallery of travel keepsakes.

## Status

The code is public at https://github.com/dakotaradigan/Nearby3D (version 0.3.0). It installs from GitHub and is not yet published on the npm registry. It ships with an example app and a small demo. Do not claim users, downloads, or a public launch.

## What It Does

- **Build a model from a map outline**: takes a place with a name, a kind (building, park, or water), and a GeoJSON outline, and returns a Three.js model with clay-style materials
- **Export**: saves a model as a GLB file for sharing or for a game engine
- **Viewer**: mounts a rotatable 3D viewer in any page; drag or use arrow keys to rotate
- **Location**: wraps the browser Geolocation API. Creating the tracker never prompts. The browser asks only when the user clicks, tracking pauses when the page is hidden, and a fallback position is clearly marked
- **Place search**: a Node server module looks up places and nearby map outlines from public OpenStreetMap services (Photon for geocoding, Overpass for outlines). It allows one lookup at a time, at least two seconds apart, and caches public map responses in memory for up to five minutes
- **Optional AI studio**: a separate Python (FastAPI) studio does Google place lookup and AI-generated 3D models through Meshy. TypeSafe Jev can rank the Google place candidates

## Tech Stack

JavaScript, Three.js, GeoJSON, OpenStreetMap (Photon + Overpass), Browser Geolocation API, Node.js, TypeScript types for every entry point, Python, FastAPI, Google Maps API, Meshy, TypeSafe Jev.

## Engineering Notes

- No runtime dependencies: Three.js is bundled
- JavaScript and Python test suites, plus a live check that runs four public-location queries through lookup, model building, and GLB parsing
- Map data attribution (OpenStreetMap contributors, ODbL) is kept with displayed and exported models
