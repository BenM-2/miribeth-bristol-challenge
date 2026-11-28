Bristol property heatmap
=======================

A web page that colours a map of Bristol areas by a **weighted score** and
ranks the best ones.  The person using it can drag weight sliders and watch the
map and ranking change live, which is what the judges asked for:
*"show your weightings and let us change them."*

The code is organised so that the things people want to change often - which
metrics count, how they are scaled, what is filtered out - are each **one small,
validated edit in one place**, with tests that fail loudly if an edit is wrong.

.. toctree::
   :maxdepth: 2
   :caption: Contents

   quickstart
   architecture
   extending
   frontend
   modelling_notes
   api
