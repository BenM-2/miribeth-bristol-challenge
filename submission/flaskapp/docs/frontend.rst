Front end
=========

The page is a Jinja2 template plus three small scripts.  None of them contains a
metric name.

Templates
---------

``templates/base.html``
   Page skeleton with ``title``, ``head``, ``content`` and ``scripts`` blocks.

``templates/_macros.html``
   Three macros: ``view_radio``, ``weight_slider`` and ``filter_checkbox``.
   These emit the ``data-*`` attributes the JavaScript looks for:

   ======================================  ====================================
   Attribute                               Used for
   ======================================  ====================================
   ``input[name="view"]``                  Which metric colours the map
   ``input[data-weight-for="<key>"]``      Weight slider for one metric
   ``output[data-weight-value="<key>"]``   The number shown beside a slider
   ``input[data-filter="<key>"]``          Filter checkbox
   ======================================  ====================================

``templates/index.html``
   Loops over ``metrics`` and ``filters`` to build the sidebar, and embeds the
   browser configuration in ``<script id="app-config" type="application/json">``.

Data contract: ``GET /api/rows``
--------------------------------

.. code-block:: json

   {
     "rows": [
       {
         "id": 0,
         "label": "Bristol 025E - Central",
         "lat": 51.4593, "lng": -2.59048,
         "scores":  {"yield": 0.5852, "price": 0.9488},
         "display": {"yield": "6.9%",  "price": "£265k"},
         "passes":  {"no_students": false, "enough_sales": true}
       }
     ]
   }

``scores``
   0 to 1, where 1 is best for every metric.
``display``
   Ready-to-show text, formatted on the server.
``passes``
   Whether the area survives each filter.

Scripts
-------

``static/js/scoring.js``
   Pure functions (``weightedMean``, ``scoreRow``, ``applyFilters``,
   ``rankAreas``).  No DOM access, so it runs in Node for testing.

``static/js/heat_overlay.js``
   The smoothed colour layer.  Its tunables (grid size, blur radius, colour
   ramp) are the ``HEAT`` constant at the top of the file.  If you change
   ``HEAT.RAMP`` also change the ``.legend`` gradient in ``heatmap.css``.

``static/js/heatmap.js``
   Reads the controls, calls ``Scoring.rankAreas``, and draws the map and the
   table.  Text from the data is inserted with ``textContent``, never as HTML.

Styling
-------

``static/css/heatmap.css`` defines every colour once as a CSS variable under
``:root``.  The dark theme only redefines those variables.

Browser testing
---------------

The Python tests render the page and check the controls and embedded JSON, and
``test_scoring_parity.py`` runs ``scoring.js`` under Node.  Drawing on a real
Google map (heat layer, pins, click-to-zoom) needs a browser and a Maps key, so
check that by eye after changes to ``heat_overlay.js`` or ``heatmap.js``.
