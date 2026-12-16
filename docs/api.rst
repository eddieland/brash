API
===

What a project's own codemod is written against, and tested with. The command line and ``[tool.brash]`` are described
in :doc:`the README <index>`.

``brash.command``
-----------------

.. autoclass:: brash.command.Command
   :members:
   :show-inheritance:

``brash.run``
-------------

.. autofunction:: brash.run.rewrite

.. autofunction:: brash.run.rewrite_named

.. autoexception:: brash.run.CodemodError

``brash.testing``
-----------------

.. autoclass:: brash.testing.Case
   :members:

.. autofunction:: brash.testing.cases

.. autofunction:: brash.testing.check
