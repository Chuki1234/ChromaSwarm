# Detailed Clone sketches

The B2 sketch is a drawing of measured geometry, reviewed independently from the source screenshot.
It does not infer layout from character counts or a fixed last-line fraction.

- `clone/components.py` measures each text node's Range fragments, joins fragments on the same visual
  line, and stores per-line `{x,y,w,h}` offsets plus computed alignment. This preserves centred short
  last lines and inline spans without exporting source strings.
- Text-only testimonial containers and short framed FAQ rows qualify as cards. Direct text on a
  framed element gets both a card frame and a text piece. Frames draw before their contents, with
  measured radius, border, neutral fill and nested spacing.
- Small visible SVGs (including `aria-hidden` icons) are recorded. Only allowlisted vector primitives,
  numeric geometry, neutral fill/stroke and local transforms survive; source SVG markup/URLs/scripts
  are never inserted into the sketch. Raster logos and oversized display lettering are traced to
  neutral geometry from the captured screenshot. Ordinary pictures remain crossed placeholders.
- CSS round badges/avatars are kept, including concentric rings. Ancestor overflow intersections
  clip pieces to their visible bounds. Empty absolute linear-gradient layers with a positive z-index
  retain the fades at the ends of moving card columns.
- The sketch pass freezes CSS/Web Animations before fresh measurement and screenshot capture. Gap
  recovery reuses the detailed component reader and does not restart the frozen animations.
- Each measured section exports its own two full-width files, even when taller than 900px. Navbar
  overlays retain their own measured band. The UI offers separately openable screenshot/sketch figures.

The component kinds remain the same for the builder/matcher; extra line/vector/clip metadata survives
`Comp` serialization. `graph.b2_sketch` updates measured boxes/components before the Clone plan is
prepared. This shared measurement change is relevant to Clone build/acceptance; Creative composition
and attachment flows are unchanged. Coverage remains a coarse 24px occupancy diagnostic, not a claim
of visual equivalence or logo recognition accuracy. Canvas/video content and unsupported SVG paint
still use geometric placeholders when they cannot be read.

Validation:

```sh
cd backend
.venv/bin/python -m pytest -q tests/test_clone_sketch.py tests/test_factory.py tests/test_clone.py tests/test_clone_verdict.py
# Studio must be running on localhost:3000; API and WS are intercepted, no model/cloud calls:
CHROMASWARM_E2E=1 .venv/bin/python -m pytest -q tests/test_clone_sketch_e2e.py
```
