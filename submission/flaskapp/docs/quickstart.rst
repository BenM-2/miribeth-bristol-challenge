Quick start
===========

Install
-------

.. code-block:: bash

   pip install -r requirements.txt

Configure
---------

Settings come from environment variables (or a ``.env`` file next to the app):

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Variable
     - Meaning
   * - ``GOOGLE_MAPS_API_KEY``
     - Google Maps JavaScript API key.  Without it the ranked list still works
       but the map is replaced by a notice.
   * - ``HEATMAP_DATA_CSV``
     - Full path to the dataset.  Optional: ``Bristol_Focused_Data.csv`` is
       searched for in the app folder and every parent folder.
   * - ``HEATMAP_TOP_N``
     - How many areas to list and number on the map (default 10).

Run
---

.. code-block:: bash

   # from the folder that CONTAINS flaskapp/
   python -m flaskapp
   # or
   flask --app flaskapp run --debug

Test
----

.. code-block:: bash

   python -m unittest discover -s tests -t .

Run the tests after **every** change to ``metrics.py`` or ``scoring.py``.  See
:doc:`extending` for what they catch.

Build these docs
----------------

.. code-block:: bash

   pip install sphinx
   cd flaskapp/docs && make html
