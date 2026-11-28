/**
 * heat_overlay.js - a smoothed colour layer drawn over the Google map.
 *
 * Google's own HeatmapLayer was removed in May 2026, so this draws one on a
 * canvas.  It does not plot "how many points are here"; it plots "what is the
 * *average score* of the nearby points", which is what a quality heatmap needs.
 *
 * How it works (per redraw):
 *   1. Lay a coarse grid (CELL pixels per square) over the visible map.
 *   2. Every point adds its score to nearby squares, weighted by a Gaussian
 *      so that close squares count more:  num += w * score;  den += w.
 *   3. Square colour = num / den (weighted average score), looked up on RAMP.
 *      Square opacity = den, so empty areas fade to transparent.
 *   4. Scale the tiny grid image up to the canvas; the browser's image
 *      smoothing blurs the squares into a soft surface.
 *
 * The file defines one factory, `createHeatOverlay()`, because the class
 * extends `google.maps.OverlayView`, which only exists after Google's script
 * has loaded.
 */

/* ---- Tunables ---------------------------------------------------------- */
const HEAT = {
  CELL: 8,              // grid square size in screen pixels (bigger = faster, blockier)
  PADDING: 0.3,         // draw this fraction beyond each map edge so panning is seamless
  BASE_ZOOM: 11,        // zoom level at which the blur radius is MIN_RADIUS
  MIN_RADIUS: 12,       // blur radius in pixels at BASE_ZOOM
  MAX_RADIUS: 60,       // blur radius never exceeds this
  RADIUS_PER_ZOOM: 4,   // radius grows by this many pixels per zoom level
  MIN_DENSITY: 0.02,    // squares with less total weight than this stay transparent
  MAX_ALPHA: 190,       // opacity (0-255) of fully covered squares
  // Colour stops from worst (blue) to best (red).  Keep in step with .legend in heatmap.css.
  RAMP: [[43, 108, 176], [56, 178, 172], [236, 201, 75], [229, 62, 62]],
};

/**
 * Linear blend between the colour stops of HEAT.RAMP.
 *
 * @param {number} score  0 (worst) .. 1 (best)
 * @returns {number[]} [r, g, b]
 */
function rampColour(score) {
  const stops = HEAT.RAMP.length - 1;
  const position = Math.max(0, Math.min(0.999, score)) * stops;
  const index = Math.floor(position);
  const fraction = position - index;
  const from = HEAT.RAMP[index];
  const to = HEAT.RAMP[index + 1];
  return from.map((channel, i) => channel + (to[i] - channel) * fraction);
}

/**
 * Build the overlay object.  Call once, after Google Maps has loaded.
 *
 * @returns {google.maps.OverlayView} an overlay with a `setPoints(points)` method
 *   where each point is `{lat, lng, s}` and `s` is a score in 0..1.
 */
function createHeatOverlay() {
  class HeatOverlay extends google.maps.OverlayView {
    constructor() {
      super();
      this.points = [];
      this.canvas = document.createElement("canvas");
      Object.assign(this.canvas.style, { position: "absolute", pointerEvents: "none" });
    }

    onAdd() { this.getPanes().overlayLayer.appendChild(this.canvas); }

    onRemove() { this.canvas.remove(); }

    /** Replace the data and redraw. */
    setPoints(points) {
      this.points = points.map((p) => ({ position: new google.maps.LatLng(p.lat, p.lng), s: p.s }));
      this.draw();
    }

    /** Called by Google on pan/zoom, and by us when the data changes. */
    draw() {
      const frame = this.measureFrame();
      if (!frame) return;
      const grid = this.accumulate(frame);
      this.paint(frame, grid);
    }

    /**
     * Work out where the canvas goes and how big the grid is.
     * Returns null while the map is not ready yet.
     */
    measureFrame() {
      const projection = this.getProjection();
      const map = this.getMap();
      const bounds = map && map.getBounds();
      if (!projection || !bounds) return null;

      const sw = projection.fromLatLngToDivPixel(bounds.getSouthWest());
      const ne = projection.fromLatLngToDivPixel(bounds.getNorthEast());
      const padX = HEAT.PADDING * (ne.x - sw.x);
      const padY = HEAT.PADDING * (sw.y - ne.y);

      const left = sw.x - padX;
      const top = ne.y - padY;
      const width = Math.round(ne.x - sw.x + 2 * padX);
      const height = Math.round(sw.y - ne.y + 2 * padY);

      const radiusPx = Math.max(HEAT.MIN_RADIUS, Math.min(HEAT.MAX_RADIUS,
        HEAT.MIN_RADIUS + (map.getZoom() - HEAT.BASE_ZOOM) * HEAT.RADIUS_PER_ZOOM));
      const radius = Math.ceil(radiusPx / HEAT.CELL); // in grid squares

      return {
        projection, left, top, width, height, radius,
        cols: Math.ceil(width / HEAT.CELL) + 1,
        rows: Math.ceil(height / HEAT.CELL) + 1,
      };
    }

    /** Steps 1-2: spread every point's score onto the grid. */
    accumulate(frame) {
      const { projection, left, top, cols, rows, radius } = frame;
      const sigma = radius / 2;
      const weightedScore = new Float32Array(cols * rows); // sum of weight * score
      const weight = new Float32Array(cols * rows);        // sum of weight

      for (const point of this.points) {
        const pixel = projection.fromLatLngToDivPixel(point.position);
        const fx = (pixel.x - left) / HEAT.CELL;
        const fy = (pixel.y - top) / HEAT.CELL;
        const cx = Math.round(fx);
        const cy = Math.round(fy);

        for (let dy = -radius; dy <= radius; dy++) {
          const gy = cy + dy;
          if (gy < 0 || gy >= rows) continue;
          for (let dx = -radius; dx <= radius; dx++) {
            const gx = cx + dx;
            if (gx < 0 || gx >= cols) continue;
            const distSq = (gx - fx) ** 2 + (gy - fy) ** 2;
            if (distSq > radius * radius) continue;
            const w = Math.exp(-distSq / (2 * sigma * sigma));
            const cell = gy * cols + gx;
            weightedScore[cell] += w * point.s;
            weight[cell] += w;
          }
        }
      }
      return { weightedScore, weight };
    }

    /** Steps 3-4: colour the grid and stretch it over the canvas. */
    paint(frame, grid) {
      const { left, top, width, height, cols, rows } = frame;
      const canvas = this.canvas;
      canvas.style.left = left + "px";
      canvas.style.top = top + "px";
      canvas.width = width;
      canvas.height = height;

      const small = document.createElement("canvas");
      small.width = cols;
      small.height = rows;
      const smallCtx = small.getContext("2d");
      const image = smallCtx.createImageData(cols, rows);

      for (let i = 0; i < cols * rows; i++) {
        if (grid.weight[i] < HEAT.MIN_DENSITY) continue;
        const [r, g, b] = rampColour(grid.weightedScore[i] / grid.weight[i]);
        const alpha = Math.min(1, grid.weight[i]) * HEAT.MAX_ALPHA;
        image.data.set([r, g, b, alpha], i * 4);
      }
      smallCtx.putImageData(image, 0, 0);

      const ctx = canvas.getContext("2d");
      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(small, 0, 0, cols * HEAT.CELL, rows * HEAT.CELL);
    }
  }
  return new HeatOverlay();
}
