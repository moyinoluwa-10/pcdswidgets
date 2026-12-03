==========================
Best Practices for Testing
==========================

``pcdswidgets`` is inherently driven by the user experience,
so there will need to be a mix of automated and interactive testing.


Unit Tests
----------
Any widget that has testable components,
i.e. any behavior with an objectively correct answer,
should have that behavior tested in the unit tests suite.

This will help avoid critical regressions.

The unit test suite uses ``pytest-qt`` to help manage tests
that need to create and manipulate widgets.


Focused EtherCAT tests
~~~~~~~~~~~~~~~~~~~~~~

For routine EtherCAT development, run the focused core suite::

    pixi run test-ethercat-core

The EtherCAT test directory contains only core functional tests; no marker filter
is needed. The equivalent pytest command is::

    QT_QPA_PLATFORM=offscreen python -m pytest -q pcdswidgets/tests/common/ethercat

Core behavior includes:

- terminal topology loading, tree construction, and filtering;
- state/link decoding, fault roll-ups, and disconnected terminals;
- record access gates, write permission, and read-only sessions;
- confirmation, cancellation, and rechecking access before a state request;
- explicit, read-only Scan IO execution, successful results, and failure recovery;
- pinned executable selection and rejection of invalid executable paths;
- shared channel subscriptions and cleanup when widgets are deleted;
- screen macro configuration and updating the saved scan timestamp.

All tests remain offline: no real PLC queries or EPICS writes. Presentation-only
checks (pixel colors, fonts, layout dimensions, Help text, and dialog formatting)
and redundant test cases have been removed. The normal repository test task and
CI still run every retained test; no tests are hidden or deselected.


Designer Tests
--------------
Before merging and after any functional commits,
widgets should be tested using the following workflow:

1. Open a blank screen in ``designer``
2. Add the widget in
3. Try each of the options
4. Save, open in pydm
5. Confirm behavior

It's important to start this step from the very beginning
to make sure the first experience is smooth.
It's very easy to break the ``designer`` experience while
maintaining runtime logic.


Testing with ``pcdswidgets-show``
---------------------------------
Widgets should also be tested with ``pcdswidgets_show``,
see :doc:`/pcdswidgets_show`.

Every widget should be openable from this command-line tool.
